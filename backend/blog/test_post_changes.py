"""A change in an approved post by somebody who may not approve: the site keeps the approved text until an editor decides."""

import json
import re
from datetime import timedelta

from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from . import post_changes
from .data_retention import cleanup_personal_data
from .forms import post_version
from .models import Category, Notification, OldText, PostChange, PostImage, Posts, PostVideo
from .test_gallery import GalleryTestMixin

RIGHTS = ('view_posts', 'add_posts', 'change_posts', 'view_only_posts', *(f'{what}_{thing}' for what in ('view', 'add', 'change', 'delete') for thing in ('postimage', 'postdocument', 'postvideo')))


class ChangeCase(GalleryTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.editor = User.objects.create_superuser('redaktor', 'red@example.com', 'x', first_name='Мария', last_name='Иванова')
        self.author = User.objects.create_user('avtor', 'avtor@example.com', 'x', first_name='Иван', is_staff=True)
        self.author.user_permissions.set(Permission.objects.filter(content_type__app_label='blog', codename__in=RIGHTS))
        Posts.objects.filter(pk=self.post.pk).update(author=self.author, title='Старо', hook='Кратко', content='Едно две три', published=True, allowed=True)
        self.post.refresh_from_db()
        self.url = reverse('admin:blog_posts_change', args=(self.post.pk,))
        self.client.force_login(self.author)

    def save(self, rows=(), url=None, **values):
        """„Запази“ in the form with what is in it now, and the given changes."""
        form = self.client.get(url or self.url).context['adminform'].form
        data = {
            'title': form.initial['title'], 'hook': form.initial['hook'], 'content': form.initial['content'], 'ai_summary': form.initial['ai_summary'],
            'categories': [getattr(category, 'pk', category) for category in form.initial['categories']], 'published': 'on',
            'published_at_0': '', 'published_at_1': '', 'post_videos': form.get_initial_for_field(form.fields['post_videos'], 'post_videos'),
            'images-TOTAL_FORMS': len(rows), 'images-INITIAL_FORMS': len(rows), 'post_version': post_version(self.post.pk), **values,
        }
        for number, row in enumerate(rows):
            data |= {f'images-{number}-{name}': value for name, value in row.items()}
        answer = self.client.post(url or self.url, {name: value for name, value in data.items() if value is not None})
        self.assertEqual(answer.status_code, 302, getattr(answer, 'context', None) and answer.context['errors'])
        return answer

    def on_site(self):
        return APIClient().get(f'/api/posts/{self.post.pk}/').data

    def waiting(self):
        return PostChange.objects.get(post=self.post)

    def approve(self, answer='approve', **data):
        self.client.force_login(self.editor)
        address = reverse('admin-review-post', args=(self.post.pk, answer))
        return self.client.post(address, {'seen': post_version(self.post.pk), **data}, headers={'accept': 'application/json'})

    def told(self, user):
        return list(Notification.objects.filter(user=user).order_by('pk').values_list('text', 'action_url'))


class WaitingTests(ChangeCase):
    def test_the_site_keeps_the_approved_text_until_somebody_approves(self):
        answer = self.save(title='Ново', content='Едно пет три')
        self.assertEqual((self.on_site()['title'], self.on_site()['content']), ('Старо', 'Едно две три'))
        self.assertEqual(self.waiting().parts, {'title': 'Ново', 'content': 'Едно пет три'})
        self.assertContains(self.client.get(answer['Location']), 'чака одобрение')
        self.assertEqual(self.approve().json(), {'text': 'Одобрено: „Ново“.'})
        self.assertEqual((self.on_site()['title'], self.on_site()['content']), ('Ново', 'Едно пет три'))
        self.assertFalse(PostChange.objects.exists())
        self.assertEqual(self.told(self.author), [('Промяната Ви в „Ново“ е одобрена и вече е на сайта.', f'/post/{self.post.pk}')])
        kept = OldText.objects.get()
        self.assertEqual((kept.parts, kept.replaced_by), ({'title': 'Старо', 'content': 'Едно две три'}, self.author))

    def test_the_author_goes_on_from_what_waits(self):
        self.save(title='Ново')
        page = self.client.get(self.url)
        self.assertEqual(page.context['adminform'].form.initial['title'], 'Ново')
        self.assertEqual(page.context['preview_post']['title'], 'Ново')
        self.assertContains(page, 'Промяната ти чака одобрение')
        self.save(hook='Друго')
        self.assertEqual(self.waiting().parts, {'title': 'Ново', 'hook': 'Друго'})
        self.save(title='Старо', hook='Кратко')
        self.assertFalse(PostChange.objects.exists())

    def test_an_editor_sees_what_is_on_the_site_and_the_way_to_the_change(self):
        self.save(title='Ново')
        self.client.force_login(self.editor)
        page = self.client.get(self.url)
        self.assertEqual(page.context['adminform'].form.initial['title'], 'Старо')
        self.assertContains(page, 'Иван предлага промяна: заглавие')
        self.save(hook='От редактора', allowed='on')
        self.assertEqual((self.on_site()['hook'], self.on_site()['title']), ('От редактора', 'Старо'))
        self.approve()
        self.assertEqual((self.on_site()['hook'], self.on_site()['title']), ('От редактора', 'Ново'))

    def test_lines_that_differ_only_by_how_they_are_sent_are_not_a_change(self):
        Posts.objects.filter(pk=self.post.pk).update(content='Едно\nдве')
        self.save(content='Едно\r\nдве')
        self.assertFalse(PostChange.objects.exists())

    def test_date_categories_and_summary_wait_too(self):
        other = Category.objects.create(full_name='Спорт', short_name='sport')
        before = sorted(self.post.categories.values_list('pk', flat=True))
        self.save(categories=[other.pk], published_at_0='01.03.2031', published_at_1='10:00', ai_summary='Накратко')
        self.post.refresh_from_db()
        self.assertEqual((sorted(self.post.categories.values_list('pk', flat=True)), self.post.published_at, self.post.ai_summary), (before, None, ''))
        opened = self.client.get(self.url).context['adminform'].form.initial
        self.assertIn(other.pk, opened['categories'])
        self.assertEqual(timezone.localtime(opened['published_at']).year, 2031)
        self.approve()
        self.post.refresh_from_db()
        self.assertIn(other.pk, self.post.categories.values_list('pk', flat=True))
        self.assertEqual((timezone.localtime(self.post.published_at).year, self.post.ai_summary, self.post.ai_summary_manual), (2031, 'Накратко', True))
        self.assertIn('ще излезе на 1 март в 10:00', self.told(self.author)[-1][0])

    def test_quick_change_waits_as_well(self):
        address = reverse('admin:blog_posts_quick', args=(self.post.pk,))
        answer = self.client.post(address, {'title': 'Бързо', 'published_at': '', 'categories': [self.category.pk], 'version': post_version(self.post.pk)})
        self.assertEqual(answer.status_code, 204)
        self.assertEqual((self.on_site()['title'], self.waiting().parts['title']), ('Старо', 'Бързо'))
        self.assertContains(self.client.get(address), 'Бързо')

    def test_a_post_taken_down_by_its_author_waits_as_a_whole(self):
        self.save(title='Ново')
        self.save(published=None)
        self.post.refresh_from_db()
        self.assertEqual((self.post.title, self.post.published, self.post.allowed), ('Ново', False, False))
        self.assertFalse(PostChange.objects.exists())

    def test_the_author_may_give_it_up(self):
        self.save(title='Ново', gallery_images=[self.image_upload('a.png', 'red')])
        stranger = User.objects.create_user('drug', password='x', is_staff=True)
        stranger.user_permissions.set(self.author.user_permissions.all())
        address = reverse('admin:blog_posts_drop_change', args=(self.post.pk,))
        self.client.force_login(stranger)
        self.assertEqual(self.client.post(address).status_code, 404)
        self.client.force_login(self.author)
        self.assertRedirects(self.client.post(address), self.url)
        self.assertEqual((PostChange.objects.count(), PostImage.objects.filter(post=self.post).count()), (0, 0))

    def test_an_editor_changes_everything_at_once(self):
        self.client.force_login(self.editor)
        self.save(title='Ново', allowed='on')
        self.assertEqual((self.on_site()['title'], PostChange.objects.count()), ('Ново', 0))


class FileTests(ChangeCase):
    def photo(self, **values):
        return PostImage.objects.create(post=self.post, image=self.image_upload(f'{len(values)}.png', 'green'), **{'alt_text': 'Стара', **values})

    def row(self, photo, **values):
        return {'id': photo.pk, 'post': self.post.pk, 'title': photo.title, 'alt_text': photo.alt_text, 'focus_x': 50, 'focus_y': 50, 'position': photo.position, **values}

    def test_new_photos_and_files_wait_and_the_old_ones_stay(self):
        old = self.photo(is_featured=True)
        self.save(
            rows=[self.row(old, is_featured='on')], gallery_images=[self.image_upload('new.png', 'red')], gallery_details=json.dumps([{'is_featured': True, 'alt_text': 'Нова'}]),
            gallery_documents=[SimpleUploadedFile('plan.pdf', b'%PDF-1.4 x')],
        )
        seen = self.on_site()
        self.assertEqual((len(seen['images']), len(seen['gallery']), len(seen['documents'])), (1, 1, 0))
        old.refresh_from_db()
        self.assertTrue(old.is_featured)
        self.assertEqual(len(self.client.get(self.url).context['preview_post']['gallery']), 2)
        self.assertEqual(APIClient().get('/api/posts/?view=cards').json()[0]['photo_count'], 1)
        self.approve()
        seen = self.on_site()
        self.assertEqual((len(seen['images']), len(seen['documents'])), (2, 1))
        old.refresh_from_db()
        self.assertFalse(old.is_featured)

    def test_the_words_of_a_photo_wait_but_a_removed_one_goes_at_once(self):
        first, second = self.photo(), PostImage.objects.create(post=self.post, image=self.image_upload('b.png', 'blue'), position=1)
        self.save(rows=[self.row(first, alt_text='Нова', position=3), self.row(second, DELETE='on')])
        self.assertEqual([photo['alt_text'] for photo in self.on_site()['gallery']], ['Стара'])
        self.assertEqual(self.waiting().parts, {'photos': {str(first.pk): {'alt_text': 'Нова'}}})
        self.approve()
        self.assertEqual([photo['alt_text'] for photo in self.on_site()['gallery']], ['Нова'])

    def test_a_photo_with_another_file_takes_the_place_of_the_old_one_after_the_approval(self):
        old = self.photo()
        name = old.image.name
        self.save(rows=[self.row(old, image=self.image_upload('other.png', 'red'))])
        self.assertEqual([photo['image_url'].endswith(name) for photo in self.on_site()['gallery']], [True])
        self.approve()
        self.assertFalse(PostImage.objects.filter(pk=old.pk).exists())
        self.assertEqual([photo['alt_text'] for photo in self.on_site()['gallery']], ['Стара'])

    def test_a_new_banner_waits_and_its_file_is_there_after_the_approval(self):
        self.save(banner=self.image_upload('cover.png', 'red'))
        self.assertIsNone(self.on_site()['banner'])
        self.approve()
        self.post.refresh_from_db()
        self.assertTrue(self.post.banner and self.post.banner.storage.exists(self.post.banner.name))

    def test_videos_wait_and_one_of_the_library_goes_back_there(self):
        shown = PostVideo.objects.create(post=self.post, title='Старо', status='ready', video='a.mp4')
        new = PostVideo.objects.create(uploaded_by=self.author, status='ready', video='b.mp4', in_library=True)
        self.save(post_videos=json.dumps({'items': [{'id': shown.pk, 'title': 'Ново'}, {'id': new.pk, 'title': 'Второ'}], 'removed': []}))
        self.assertEqual([video['title'] for video in self.on_site()['videos']], ['Старо'])
        self.assertEqual(self.waiting().parts, {'videos': {str(shown.pk): 'Ново'}})
        post_changes.drop(self.post)
        new.refresh_from_db()
        self.assertEqual((new.post_id, new.waiting), (None, False))
        self.save(post_videos=json.dumps({'items': [{'id': shown.pk, 'title': 'Ново'}, {'id': new.pk, 'title': 'Второ'}], 'removed': []}))
        self.approve()
        self.assertEqual([video['title'] for video in self.on_site()['videos']], ['Ново', 'Второ'])

    def test_photos_and_videos_changed_in_their_own_lists_wait_as_well(self):
        photo = self.photo(title='Старо', alt_text='Старо')
        photos = reverse('admin:blog_postimage_changelist')
        row = {'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 1, 'form-0-id': photo.pk, 'form-0-alt_text': 'Ново описание', '_save': 'Запази'}
        self.assertContains(self.client.post(photos, row, follow=True), 'Промяната чака одобрение')
        self.assertEqual(self.waiting().parts, {'photos': {str(photo.pk): {'alt_text': 'Ново описание'}}})
        # The form of the same photo goes on from there, and the other words are added to it.
        address = reverse('admin:blog_postimage_change', args=(photo.pk,))
        self.assertEqual(self.client.get(address).context['adminform'].form.initial['alt_text'], 'Ново описание')
        fields = {'alt_text': 'Ново описание', 'focus_x': 50, 'focus_y': 50, 'position': 3}
        self.client.post(address, {'title': 'Ново', **fields})
        self.assertEqual(self.waiting().parts, {'photos': {str(photo.pk): {'title': 'Ново', 'alt_text': 'Ново описание'}}})
        self.client.post(photos, {**row, 'form-0-alt_text': 'Още по-ново'})
        self.assertEqual(self.waiting().parts, {'photos': {str(photo.pk): {'title': 'Ново', 'alt_text': 'Още по-ново'}}})
        photo.refresh_from_db()
        self.assertEqual((photo.title, photo.alt_text, photo.position), ('Старо', 'Старо', 3))

        video = PostVideo.objects.create(post=self.post, title='Старо', status='ready', video='a.mp4')
        self.client.post(reverse('admin:blog_postvideo_change', args=(video.pk,)), {'title': 'Ново видео', 'position': 0})
        self.assertEqual(self.waiting().parts['videos'], {str(video.pk): 'Ново видео'})
        self.assertEqual(PostVideo.objects.get().title, 'Старо')
        self.assertEqual(self.approve().status_code, 200)
        photo.refresh_from_db()
        self.assertEqual((photo.title, photo.alt_text, PostVideo.objects.get().title), ('Ново', 'Още по-ново', 'Ново видео'))
        # An editor writes straight on the site.
        self.client.post(photos, {**row, 'form-0-alt_text': 'От редактор'})
        self.assertEqual((PostImage.objects.get().alt_text, PostChange.objects.exists()), ('От редактор', False))


class DecidingTests(ChangeCase):
    def test_given_back_with_a_reason_and_sent_again(self):
        self.save(title='Ново')
        self.approve('give-back', reason='Провери датата')
        form = reverse('admin:blog_posts_change', args=(self.post.pk,))
        self.assertEqual(self.told(self.author), [('Промяната Ви в „Старо“ е върната за поправка: Провери датата', form)])
        self.assertEqual(post_changes.waiting_posts().count(), 0)
        self.client.force_login(self.author)
        page = self.client.get(self.url)
        self.assertContains(page, 'Върната за поправка от Мария Иванова: „Провери датата“')
        self.assertEqual(page.context['adminform'].form.initial['title'], 'Ново')
        self.save(title='Ново и вярно')
        self.assertEqual((self.waiting().note, post_changes.waiting_posts().count()), ('', 1))

    def test_a_new_post_that_is_given_back_is_a_draft_again(self):
        Posts.objects.filter(pk=self.post.pk).update(allowed=False)
        self.approve('give-back', reason='Липсва снимка')
        self.post.refresh_from_db()
        self.assertFalse(self.post.published)
        self.client.force_login(self.author)
        self.assertContains(self.client.get(self.url), 'Върната за поправка от Мария Иванова: „Липсва снимка“')
        self.save(published=None, hook='Още не')
        self.assertContains(self.client.get(self.url), 'Липсва снимка')
        self.save()
        self.assertEqual((PostChange.objects.count(), post_changes.waiting_posts().count()), (0, 1))

    def test_the_author_of_a_new_post_learns_that_it_is_approved(self):
        Posts.objects.filter(pk=self.post.pk).update(allowed=False)
        self.approve()
        self.post.refresh_from_db()
        self.assertTrue(self.post.allowed and self.post.published_at)
        self.assertEqual(self.told(self.author), [('Публикацията Ви „Старо“ е одобрена и вече е на сайта.', f'/post/{self.post.pk}')])

    def test_approving_in_the_form_tells_the_author_too_and_only_once(self):
        Posts.objects.filter(pk=self.post.pk).update(allowed=False)
        self.client.force_login(self.editor)
        self.save(allowed='on')
        self.save(allowed='on', hook='Още нещо')
        self.assertEqual(len(self.told(self.author)), 1)

    def test_a_change_that_nobody_has_read_is_not_approved(self):
        self.save(title='Първо')
        seen = post_version(self.post.pk)
        self.save(title='Второ')
        answer = self.approve(seen=seen)
        self.assertEqual((answer.status_code, answer.json()['changed'], self.on_site()['title']), (409, True, 'Старо'))

    def test_there_are_only_two_answers(self):
        self.save(title='Ново')
        self.assertEqual(self.approve('maybe').status_code, 404)
        self.assertEqual(self.waiting().note, '')

    def test_only_who_may_approve_decides(self):
        self.save(title='Ново')
        address = reverse('admin-review-post', args=(self.post.pk, 'approve'))
        self.assertEqual(self.client.post(address, {'seen': post_version(self.post.pk)}).status_code, 403)
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(address).status_code, 405)

    def test_the_queue_shows_new_posts_and_changes(self):
        self.save(title='Ново', gallery_images=[self.image_upload('a.png', 'red')])
        Posts.objects.create(title='Съвсем нова', hook='Въведение', content='Текст', author=self.author, published=True)
        self.client.force_login(self.editor)
        page = self.client.get(reverse('admin-review') + '?kind=post')
        change, new = page.context['cards']
        self.assertEqual((change['name'], change['changes'], len(change['pictures'])), ('Промяна в публикация', [{'what': 'Заглавие', 'places': [{'gone': 'Старо', 'came': 'Ново'}], 'more': 0}], 1))
        self.assertEqual((new['name'], new['title'], new['changes']), ('Нова публикация', 'Съвсем нова', []))
        self.assertContains(page, 'Провери фактите и датите')
        self.assertContains(self.client.get(reverse('admin:blog_posts_changelist') + '?post_state=pending'), 'Има промяна')
        self.client.force_login(self.author)
        self.assertEqual(self.client.get(reverse('admin-review')).status_code, 403)
        self.assertContains(self.client.get(reverse('admin:index')), 'Промяната чака')

    def test_a_change_is_read_with_the_words_around_it(self):
        def places(old, new):
            Posts.objects.filter(pk=self.post.pk).update(content=old)
            self.save(content=new)
            [row] = post_changes.differences(self.post, self.waiting())
            return row

        row = places('## Как мина\n\nВремето е 42 секунди.\n\nСтарото.', '## Как мина\r\n\r\nВремето е <b>39</b> секунди.\r\n\r\nСтарото.\r\n\r\nНов абзац.')
        self.assertEqual((row['what'], row['more']), ('Текст', 0))
        self.assertEqual(row['places'], [
            {'gone': 'Времето е <mark>42</mark> секунди.', 'came': 'Времето е <mark>&lt;b&gt;39&lt;/b&gt;</mark> секунди.'}, {'gone': '', 'came': 'Нов абзац.'},
        ])
        self.assertEqual(places('Едно две три', 'Съвсем друго изречение')['places'], [{'gone': 'Едно две три', 'came': 'Съвсем друго изречение'}])
        self.assertEqual(places('а\n\nб', 'а\n\n  б')['places'], [{'gone': '', 'came': 'Само интервали и празни редове.'}])
        row = places('\n'.join(f'Ред {number}' for number in range(40)), '\n'.join(f'Ред {number}{"!" * (number % 2)}' for number in range(40)))
        self.assertEqual((len(row['places']), row['more']), (8, 12))

    def test_the_secret_address_shows_the_change_and_approves_it(self):
        self.save(title='Ново')
        key = re.search(r'/preview/([\w-]+)', self.client.get(reverse('admin:blog_posts_see', args=(self.post.pk,)))['Location'])[1]
        client = APIClient()
        seen = client.get(f'/api/preview/{key}/').data
        self.assertEqual((seen['post']['title'], seen['change'], seen['approved'], seen['can_approve']), ('Ново', True, False, False))
        client.force_authenticate(self.editor)
        seen = client.get(f'/api/preview/{key}/').data
        self.assertTrue(seen['can_approve'])
        self.client.force_login(self.author)
        self.save(title='Още по-ново')
        self.assertEqual(client.post(f'/api/preview/{key}/', {'version': seen['version']}, format='json').status_code, 400)
        answer = client.post(f'/api/preview/{key}/', {'version': post_version(self.post.pk)}, format='json').data
        self.assertEqual((answer['post']['title'], answer['change'], answer['approved']), ('Още по-ново', False, True))

    def test_what_nobody_corrects_is_forgotten_after_ninety_days(self):
        self.save(title='Ново', gallery_images=[self.image_upload('a.png', 'red')])
        self.approve('give-back')
        cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=89))
        self.assertTrue(PostChange.objects.exists())
        cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=91))
        self.assertEqual((PostChange.objects.count(), PostImage.objects.count(), self.on_site()['title']), (0, 0, 'Старо'))


class PencilTests(ChangeCase):
    def setUp(self):
        super().setUp()
        self.site = APIClient()
        self.site.force_authenticate(self.author)

    def write(self, before, value, name='title'):
        return self.site.post('/api/pencil/', {'target': f'post:{self.post.pk}', 'path': [name], 'before': before, 'value': value}, format='json')

    def test_the_pencil_of_an_author_waits_and_does_not_lose_what_waits_already(self):
        answer = self.write('Старо', 'С молив')
        self.assertEqual((answer.status_code, answer.data['value'], answer.data['waiting']), (200, 'Старо', True))
        self.assertEqual((self.on_site()['title'], self.waiting().parts), ('Старо', {'title': 'С молив'}))
        again = self.write('Старо', 'Друго')
        self.assertEqual((again.status_code, again.data['value']), (409, 'С молив'))
        self.assertIn('чака одобрение', again.data['detail'])
        self.assertEqual(self.write('С молив', 'Друго').status_code, 200)
        self.assertEqual(self.waiting().parts, {'title': 'Друго'})

    def test_the_pencil_of_an_editor_is_on_the_site_at_once(self):
        self.site.force_authenticate(self.editor)
        answer = self.write('Старо', 'С молив')
        self.assertEqual((answer.data['value'], 'waiting' in answer.data, self.on_site()['title']), ('С молив', False, 'С молив'))
