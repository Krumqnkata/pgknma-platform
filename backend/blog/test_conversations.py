"""Comments that are deleted, corrected and told about; songs and memes that are refused with a reason, taken back or played."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .bell_songs import play
from .models import (
    AIContentCheck, BellSongSuggestion, Comments, LifetimeProfileActivity, MemeOfWeek, Notification, PointTransaction, Posts, SiteSettings, TeamChatMessage, UserProfile,
)


class TalkCase(TestCase):
    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.boss = User.objects.create_superuser('shef', 'shef@example.com', 'x')
        self.writer, self.ani, self.boris = (User.objects.create_user(name, f'{name}@example.com', 'x') for name in ('avtor', 'ani', 'boris'))
        self.post = Posts.objects.create(title='Новина', hook='Кратко', content='Текст', author=self.writer, published=True, allowed=True)

    def api(self, user=None):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def told(self, user):
        return list(Notification.objects.filter(user=user).exclude(category__startswith='gamification').order_by('pk').values_list('text', flat=True))


class CommentTests(TalkCase):
    def write(self, user, content='Здравейте', parent=None):
        with self.captureOnCommitCallbacks(execute=True):
            LifetimeProfileActivity.objects.filter(user=user).update(recorded_at=timezone.now() - timedelta(hours=1))
            answer = self.api(user).post(f'/api/posts/{self.post.pk}/comments/add/', {'content': content, 'parent': parent}, format='json')
        self.assertEqual(answer.status_code, 201, answer.data)
        return Comments.objects.get(pk=answer.data['id'])

    def seen(self):
        return [(row['content'], row['username'], row['is_deleted'], row['parent_id']) for row in self.api().get(f'/api/posts/{self.post.pk}/comments/').data]

    def remove(self, user, comment):
        return self.api(user).delete(f'/api/my-content/comments/{comment.pk}/delete/').status_code

    def test_the_answers_stay_under_an_empty_place(self):
        first = self.write(self.ani, 'Кога е?')
        answer = self.write(self.boris, 'В петък', first.pk)
        AIContentCheck.objects.create(content_type=ContentType.objects.get_for_model(Comments), object_id=first.pk, verdict='ok')
        points = PointTransaction.objects.filter(user=self.ani).count()
        self.assertEqual(self.remove(self.ani, first), 204)
        self.assertEqual(self.seen(), [('', None, True, None), ('В петък', 'boris', False, first.pk)])
        place = Comments.with_deleted.get(pk=first.pk)
        self.assertEqual((place.content, place.user), ('', None))
        self.assertFalse(AIContentCheck.objects.exists() or Comments.objects.filter(pk=first.pk).exists())
        if points:
            self.assertGreater(PointTransaction.objects.filter(user=self.ani).count(), points)  # taken back, as for every deleted comment
        # The place goes with the last answer.
        self.remove(self.boris, answer)
        self.assertEqual((self.seen(), Comments.with_deleted.count()), ([], 0))

    def test_an_answer_to_an_answer_keeps_its_place_too(self):
        first = self.write(self.ani, 'Едно')
        second = self.write(self.boris, 'Две', first.pk)
        self.write(self.writer, 'Три', second.pk)
        self.remove(self.boris, second)
        self.assertEqual([row[2] for row in self.seen()], [False, True, False])
        self.remove(self.ani, first)
        self.assertEqual([row[2] for row in self.seen()], [True, True, False])
        self.remove(self.writer, Comments.objects.get())
        self.assertEqual(Comments.with_deleted.count(), 0)

    def test_nobody_answers_what_is_deleted(self):
        first = self.write(self.ani)
        self.write(self.boris, 'Отговор', first.pk)
        self.remove(self.ani, first)
        answer = self.api(self.writer).post(f'/api/posts/{self.post.pk}/comments/add/', {'content': 'Късно', 'parent': first.pk}, format='json')
        self.assertEqual(answer.status_code, 400)
        self.assertIn('вече е изтрит', str(answer.data))

    def test_a_deletion_by_the_team_leaves_the_place_as_well(self):
        first = self.write(self.ani)
        self.write(self.boris, 'Отговор', first.pk)
        other = self.write(self.boris, 'Самостоятелен')
        self.client.force_login(self.boss)
        self.client.post(reverse('admin:blog_comments_delete', args=(first.pk,)), {'post': 'yes'})
        self.assertEqual([row[2] for row in self.seen()], [True, False, False])
        self.client.post(reverse('admin:blog_comments_changelist'), {'action': 'delete_selected', '_selected_action': [other.pk], 'post': 'yes'})
        self.assertEqual(len(self.seen()), 2)
        self.assertNotContains(self.client.get(reverse('admin:blog_comments_changelist')), f'/{first.pk}/change/')

    def test_an_own_comment_is_corrected_and_read_again_by_the_ai(self):
        comment = self.write(self.ani, 'Гршка')
        AIContentCheck.objects.create(content_type=ContentType.objects.get_for_model(Comments), object_id=comment.pk, verdict='ok')
        url = f'/api/my-content/comments/{comment.pk}/'
        self.assertEqual(self.api(self.boris).patch(url, {'content': 'Чуждо'}, format='json').status_code, 404)
        self.assertEqual(self.api().patch(url, {'content': 'Чуждо'}, format='json').status_code, 401)
        self.assertEqual(self.api(self.ani).patch(url, {'content': '  '}, format='json').status_code, 400)
        answer = self.api(self.ani).patch(url, {'content': 'Грешка'}, format='json')
        self.assertEqual((answer.status_code, answer.data['content']), (200, 'Грешка'))
        self.assertIsNotNone(answer.data['edited_at'])
        self.assertFalse(AIContentCheck.objects.exists())
        UserProfile.objects.filter(user=self.ani).update(writing_stopped_until=timezone.now() + timedelta(days=1))
        self.assertEqual(self.api(User.objects.get(pk=self.ani.pk)).patch(url, {'content': 'Пак'}, format='json').status_code, 403)

    def test_the_same_text_is_not_a_correction(self):
        comment = self.write(self.ani, 'Същото')
        self.assertIsNone(self.api(self.ani).patch(f'/api/my-content/comments/{comment.pk}/', {'content': 'Същото '}, format='json').data['edited_at'])

    def test_in_the_profile_each_comment_says_under_what_it_is(self):
        self.write(self.ani)
        self.assertEqual([row['post_title'] for row in self.api(self.ani).get('/api/my-content/comments/').data], ['Новина'])

    def test_the_author_of_the_post_and_the_team_learn_about_a_comment(self):
        comment = self.write(self.ani)
        self.assertEqual(self.told(self.writer), ['ani коментира публикацията Ви „Новина“.'])
        self.assertEqual(Notification.objects.get(user=self.writer).action_url, f'/post/{self.post.pk}#comment-{comment.pk}')
        self.assertEqual(TeamChatMessage.objects.get().text, '💬 Нов коментар под „Новина“.')
        self.write(self.writer, 'Благодаря', comment.pk)
        self.assertEqual((self.told(self.writer)[1:], self.told(self.ani)), ([], ['avtor отговори на Ваш коментар.']))

    def test_the_author_answered_under_the_own_post_gets_one_message(self):
        own = self.write(self.writer)
        self.write(self.ani, 'Да', own.pk)
        self.assertEqual(self.told(self.writer), ['ani отговори на Ваш коментар.'])

    def test_the_team_is_not_told_about_itself_and_may_switch_it_off(self):
        self.write(self.boss)
        SiteSettings.objects.update(team_chat_notify_comments=False)
        self.write(self.ani)
        self.assertFalse(TeamChatMessage.objects.exists())


class SongTests(TalkCase):
    def song(self, **values):
        return BellSongSuggestion.objects.create(**{'title': 'Песен', 'link': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ', 'user': self.ani, **values})

    def send(self, link='https://youtu.be/dQw4w9WgXcQ?si=abc', user=None):
        return self.api(user or self.boris).post('/api/bell-song-suggestions/submit/', {'title': 'Друго име', 'link': link, 'slot': 'morning'}, format='json')

    def decide(self, song, status, **data):
        self.client.force_login(self.boss)
        return self.client.post(reverse(f'admin:blog_{song._meta.model_name}_quick_status', args=(song.pk, status)), data, headers={'accept': 'application/json'})

    def test_the_same_song_is_taken_once_and_the_answer_says_why(self):
        song = self.song(link='https://m.youtube.com/watch?v=dQw4w9WgXcQ&list=x')
        self.assertIn('чака одобрение', str(self.send().data['link']))
        song.status = 'approved'
        song.save()
        self.assertIn('вече е одобрена: „Песен“', str(self.send().data['link']))
        song.status, song.refusal = 'rejected', 'Не става за звънец'
        song.save()
        self.assertIn('отказана: Не става за звънец', str(self.send().data['link']))
        self.assertEqual(self.send('https://youtu.be/dQw4w9WgXcR').status_code, 201)

    def test_a_refusal_goes_with_its_reason(self):
        song, meme = self.song(), MemeOfWeek.objects.create(title='Меме', user=self.ani)
        self.decide(song, 'rejected', reason='Линкът не се отваря')
        self.decide(meme, 'rejected')
        self.assertEqual(self.told(self.ani), [
            'Вашето предложение „Песен“ беше отхвърлено: Линкът не се отваря.', 'Вашето предложение „Меме“ беше отхвърлено.',
        ])
        self.assertEqual([row['refusal'] for row in self.api(self.ani).get('/api/my-content/songs/').data], ['Линкът не се отваря'])
        self.decide(song, 'approved')
        song.refresh_from_db()
        self.assertEqual(song.refusal, '')

    def test_several_are_refused_with_one_reason(self):
        songs = [self.song(), self.song(title='Втора')]
        self.client.force_login(self.boss)
        self.client.post(reverse('admin:blog_bellsongsuggestion_changelist'), {'action': 'reject_selected', '_selected_action': [song.pk for song in songs], 'reason': 'Не става'})
        self.assertEqual(list(BellSongSuggestion.objects.values_list('status', 'refusal')), [('rejected', 'Не става')] * 2)

    def test_the_ready_reasons_come_from_the_settings(self):
        SiteSettings.objects.update(song_refusals='Първа\n\n  Втора ')
        self.song()
        self.client.force_login(self.boss)
        for address in (reverse('admin-review'), reverse('admin:blog_bellsongsuggestion_changelist')):
            self.assertContains(self.client.get(address), '[&quot;Първа&quot;, &quot;Втора&quot;]')

    def test_one_song_plays_for_each_moment_and_its_person_learns_it(self):
        first, second = self.song(status='approved'), self.song(title='Втора', status='approved', user=self.boris)
        other = self.song(title='Обедна', status='approved', slot='beforeLunch')
        play(other)
        self.client.force_login(self.boss)
        for song in (first, second):
            self.client.post(reverse('admin:blog_bellsongsuggestion_playing', args=(song.pk, 'on')))
        self.assertEqual(set(BellSongSuggestion.objects.exclude(playing_since=None).values_list('title', flat=True)), {'Втора', 'Обедна'})
        self.assertEqual(self.told(self.boris), ['Вашето предложение „Втора“ беше одобрено.', 'Вашата песен „Втора“ вече звучи в училище!'])
        seen = {row['title']: row['playing_since'] for row in self.api().get('/api/approved-songs/').data}
        self.assertEqual(seen, {'Песен': None, 'Втора': timezone.localdate().isoformat(), 'Обедна': timezone.localdate().isoformat()})
        self.decide(second, 'rejected')
        second.refresh_from_db()
        self.assertIsNone(second.playing_since)
        self.client.post(reverse('admin:blog_bellsongsuggestion_playing', args=(other.pk, 'off')))
        self.assertFalse(BellSongSuggestion.objects.exclude(playing_since=None).exists())
        self.assertEqual(self.client.post(reverse('admin:blog_bellsongsuggestion_playing', args=(second.pk, 'on'))).status_code, 404)

    def test_people_delete_their_approved_songs_and_memes_with_what_they_have_brought(self):
        song, meme = self.song(), MemeOfWeek.objects.create(title='Меме', user=self.ani)
        for thing, activity in ((song, 'song_approved'), (meme, 'meme_approved')):
            thing.status = 'approved'
            thing.save()
            self.assertTrue(LifetimeProfileActivity.objects.filter(user=self.ani, activity=activity).exists())
        for thing, kind in ((song, 'songs'), (meme, 'memes')):
            address = f'/api/my-content/{kind}/{thing.pk}/delete/'
            self.assertEqual(self.api(self.boris).delete(address).status_code, 403)
            self.assertEqual(self.api(self.ani).delete(address).status_code, 204)
        self.assertFalse(BellSongSuggestion.objects.exists() or MemeOfWeek.objects.exists() or LifetimeProfileActivity.objects.filter(user=self.ani).exists())
        self.assertEqual(UserProfile.objects.get(user=self.ani).gamification_points, 0)

    def test_old_songs_cleared_by_the_team_take_nothing_away(self):
        song = self.song()
        song.status = 'approved'
        song.save()
        points = UserProfile.objects.get(user=self.ani).gamification_points
        song.delete()
        self.assertEqual(UserProfile.objects.get(user=self.ani).gamification_points, points)
