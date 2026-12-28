"""The admin beyond Unfold: the queue for reviewing, the page of a person, the journal as a feed, „Върни“ and the forms with a preview."""

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Group, Permission, User
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .admin_forms import own_key
from .admin_roles import sync_admin_roles
from .admin_titles import definite
from .game_icons import game_icons
from .models import (
    AIContentCheck,
    Badge,
    BellSongSuggestion,
    BlogLoginSession,
    Category,
    Changelog,
    Comments,
    ContactSubmission,
    DigitalReward,
    Event,
    MemeOfWeek,
    Notification,
    PersonalDataCleanupRun,
    PointTransaction,
    Posts,
    UserBadge,
    UserProfile,
)

SONG_LINK = 'https://www.youtube.com/watch?v=dQw4w9WgXcQ'


def staff(username, *permissions, role=None):
    user = User.objects.create_user(username, password='x', is_staff=True)
    user.user_permissions.set(Permission.objects.filter(codename__in=permissions))
    if role:
        sync_admin_roles()
        user.groups.add(Group.objects.get(name=role))
    return user


class WordsTests(SimpleTestCase):
    def test_names_get_their_article(self):
        for name, wanted in {
            'Страница': 'страницата', 'Публикация': 'публикацията', 'Коментар': 'коментара', 'Събитие': 'събитието', 'Меме на седмицата': 'мемето на седмицата',
            'Потребителски профил': 'потребителския профил', 'Настройки на сайта': 'настройките на сайта', 'потребител': 'потребителя', 'ИИ чернова за анкета': 'ИИ черновата за анкета',
            'Активност по мисия': 'активността по мисия', 'Отбелязван ден': 'отбелязвания ден', 'Неотговорен въпрос към асистента': 'неотговорния въпрос към асистента',
            'Текстове и менюта на сайта': 'текстовете и менютата на сайта', 'Push абонамент': 'Push абонамента',
        }.items():
            self.assertEqual(definite(name), wanted)

    def test_names_with_an_hour_show_ours(self):
        moment = datetime(2026, 12, 26, 9, 59, tzinfo=UTC)
        self.assertEqual(str(Changelog(updated_at=moment)), 'Промени от 26.12.2026 11:59')
        for record in (BlogLoginSession(user=User(username='ani'), created_at=moment), PersonalDataCleanupRun(started_at=moment)):
            self.assertTrue(str(record).endswith(' · 26.12.2026 11:59'), str(record))

    def test_the_site_can_draw_every_icon_of_the_admin(self):
        file = Path(settings.BASE_DIR).parent / 'frontend/src/lib/game-icons.ts'
        if not file.exists():
            self.skipTest('Without the frontend next to it.')
        icons = file.read_text(encoding='utf-8').partition('GAME_ICONS')[2]
        self.assertEqual(set(game_icons()), set(re.findall(r'"?([a-z][a-z0-9-]*)"?: [A-Z]\w+[,\s]', icons)))


class ReviewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.student = User.objects.create_user('student', first_name='Ани')
        self.post = Posts.objects.create(title='Клуб', hook='h', content='c')
        self.song = BellSongSuggestion.objects.create(user=self.student, title='Песен', link=SONG_LINK)
        self.meme = MemeOfWeek.objects.create(user=self.student, title='Меме')
        self.letter = ContactSubmission.objects.create(name='Иван', email='i@example.com', reason='Общо запитване', message='Кога е приемът?')
        self.comment = Comments.objects.create(user=self.student, post=self.post, content='Грубо')
        self.comment.ai_checks.all().delete()
        self.comment.ai_checks.create(verdict=AIContentCheck.VERDICT_FLAGGED, category='insult', reason='Обидна дума')
        self.url = reverse('admin-review')
        self.client.force_login(staff('moderator', role='Модератори'))

    def cards(self, **filters):
        return re.findall(r'data-id="(\w+)-\d+"', self.client.get(self.url, filters).content.decode())

    def test_all_that_waits_in_one_queue(self):
        BellSongSuggestion.objects.create(title='Стара', link=SONG_LINK, status='approved')
        self.assertEqual(self.cards(), ['comment', 'song', 'meme', 'letter'])  # the comment is on the site already
        self.assertEqual(self.cards(kind='meme'), ['meme'])
        page = self.client.get(self.url)
        for text in ('Обидна дума', 'Наред е', 'Одобри', 'Откажи', 'Отговори', 'mailto:i@example.com', f'/post/{self.post.pk}#comment-{self.comment.pk}'):
            self.assertContains(page, text)

    def test_only_what_the_person_may_decide(self):
        self.client.force_login(staff('songs-only', 'view_bellsongsuggestion', 'change_bellsongsuggestion', 'view_comments'))
        self.assertEqual(self.cards(), ['song'])
        self.assertEqual(set(self.client.get(reverse('admin-review-waiting')).json()), {'song'})
        self.client.force_login(staff('author', role='Автори'))
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertNotContains(self.client.get(reverse('admin:index')), self.url)

    def test_decisions_answer_a_script_without_a_message(self):
        ask = {'headers': {'accept': 'application/json'}}
        answer = self.client.post(reverse('admin:blog_bellsongsuggestion_quick_status', args=(self.song.pk, 'approved')), **ask)
        self.assertEqual(answer.json(), {'text': 'Одобрено: „Песен“.'})
        self.assertTrue(Notification.objects.filter(user=self.student, text__contains='одобрено').exists())
        self.assertEqual(self.client.post(reverse('admin:blog_comments_reviewed', args=(self.comment.pk,)), **ask).status_code, 200)
        self.assertEqual(self.client.post(reverse('admin:blog_contactsubmission_handled', args=(self.letter.pk,)), **ask).status_code, 200)
        self.letter.refresh_from_db()
        self.assertTrue(self.letter.handled)
        self.assertEqual(self.cards(), ['meme'])
        self.assertNotContains(self.client.get(self.url), 'Одобрено: „Песен“.')
        self.assertEqual(
            set(LogEntry.objects.values_list('change_message', flat=True)), {'Одобрено.', 'Отбелязан като наред след маркиране от ИИ.', 'Отбелязано като готово.'},
        )

    def test_letters_need_the_right_to_read_them(self):
        self.client.force_login(staff('no-letters', 'view_comments'))
        self.assertEqual(self.client.post(reverse('admin:blog_contactsubmission_handled', args=(self.letter.pk,))).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin:blog_contactsubmission_handled', args=(self.letter.pk,))).status_code, 405)

    def test_the_page_of_a_record_is_the_same_card(self):
        page = self.client.get(reverse('admin:blog_bellsongsuggestion_change', args=(self.song.pk,)))
        self.assertContains(page, 'rv-card')
        self.assertContains(page, 'youtube-nocookie.com/embed/dQw4w9WgXcQ')
        self.assertNotContains(page, 'name="_save"')
        self.client.post(page.request['PATH_INFO'], {'status': 'approved', 'title': 'Друго'})
        self.song.refresh_from_db()
        self.assertEqual((self.song.status, self.song.title), ('pending', 'Песен'))

    def test_what_people_write_stays_text(self):
        self.comment.content = '<img src=x onerror=alert(1)>'
        self.comment.save()
        self.song.title = '"><script>alert(1)</script>'
        self.song.save()
        page = self.client.get(self.url)
        self.assertNotContains(page, '<img src=x')
        self.assertNotContains(page, '<script>alert(1)')

    def test_several_at_once(self):
        page = self.client.get(reverse('admin:blog_memeofweek_changelist'))
        self.assertContains(page, 'name="action" value="approve_selected"')
        self.assertContains(page, 'data-done="Одобрени"')
        self.client.post(reverse('admin:blog_memeofweek_changelist'), {'action': 'approve_selected', 'index': '0', '_selected_action': [self.meme.pk]})
        self.meme.refresh_from_db()
        self.assertEqual(self.meme.status, 'approved')

    def test_the_list_knows_when_something_new_has_come(self):
        newest = f'data-newest="{self.song.pk}"'
        self.assertContains(self.client.get(reverse('admin:blog_bellsongsuggestion_changelist')), newest)
        later = BellSongSuggestion.objects.create(title='Нова', link=SONG_LINK)
        self.assertEqual(self.client.get(reverse('admin-review-waiting')).json()['song'], {'count': 2, 'newest': later.pk})


class PersonTests(TestCase):
    def setUp(self):
        cache.clear()
        self.person = User.objects.create_user('ani', 'ani@example.com', 'x', first_name='Ани', last_name='Петрова')
        UserProfile.objects.get_or_create(user=self.person)
        self.session = BlogLoginSession.objects.create(
            user=self.person, auth_method='password', device_label='Chrome · Windows', last_seen_at=timezone.now(), expires_at=timezone.now() + timedelta(days=3),
        )
        self.url = reverse('admin:auth_user_change', args=(self.person.pk,))
        self.boss = User.objects.create_superuser('boss', 'boss@example.com', 'x')
        self.client.force_login(self.boss)

    def test_everything_about_the_person_in_one_place(self):
        badge = Badge.objects.create(slug='first', title='Първа стъпка', description='…')
        UserBadge.objects.create(user=self.person, badge=badge)
        Comments.objects.create(user=self.person, post=Posts.objects.create(title='Клуб', hook='h', content='c'), content='Браво на всички')
        page = self.client.get(self.url)
        for text in ('Ани Петрова', 'ani@example.com', 'Първа стъпка', 'Браво на всички', '1 коментар', 'Chrome · Windows', '/users/ani', 'Профилът в сайта', 'Ролята решава'):
            self.assertContains(page, text)

    def test_whoever_manages_the_game_sees_no_email_and_no_sign_ins(self):
        self.client.force_login(staff('game', role='Мениджъри на геймификацията'))
        page = self.client.get(self.url)
        self.assertContains(page, 'Дай точки')
        for text in ('ani@example.com', 'Chrome · Windows', 'Активни входове', 'name="email"', 'userprofile-TOTAL_FORMS'):
            self.assertNotContains(page, text)
        self.assertEqual(self.client.post(reverse('admin:auth_user_sessions', args=(self.person.pk,))).status_code, 403)

    def test_points_and_badges(self):
        points, badges = (reverse(f'admin:auth_user_{name}', args=(self.person.pk,)) for name in ('points', 'badge'))
        self.assertContains(self.client.post(points, {'points-points': '15', 'points-reason': 'Помощ в клуба'}, follow=True), 'Точки: +15. Сега са 15.')
        self.assertEqual(PointTransaction.objects.get(user=self.person).created_by, self.boss)
        self.assertContains(self.client.post(points, {'points-points': '15'}, follow=True), 'напиши цяло число и причина')
        badge = Badge.objects.create(slug='help', title='Помощник', description='…')
        self.assertContains(self.client.post(badges, {'badge-badge': badge.pk}, follow=True), 'Дадена е значката „Помощник“.')
        self.assertContains(self.client.post(badges, {'badge-badge': badge.pk}, follow=True), 'вече има „Помощник“')
        self.assertEqual(self.client.get(points).status_code, 405)
        self.client.force_login(staff('looks', 'view_user'))
        self.assertEqual(self.client.post(points, {'points-points': '5', 'points-reason': 'x'}).status_code, 403)

    def test_sign_ins_can_be_stopped(self):
        self.client.post(reverse('admin:auth_user_sessions', args=(self.person.pk,)), {'session': str(self.session.pk)})
        self.session.refresh_from_db()
        self.assertEqual(self.session.revoked_reason, BlogLoginSession.REVOKED_ADMIN)

    def test_the_profile_and_the_names_in_the_lists_lead_there(self):
        self.assertRedirects(self.client.get(reverse('admin:blog_userprofile_change', args=(self.person.userprofile.pk,))), self.url)
        BellSongSuggestion.objects.create(user=self.person, title='Песен', link=SONG_LINK)
        songs = reverse('admin:blog_bellsongsuggestion_changelist')
        self.assertContains(self.client.get(songs), f'<a href="{self.url}" class="ux-to-person">')
        self.client.force_login(staff('songs-only', 'view_bellsongsuggestion'))
        self.assertNotContains(self.client.get(songs), self.url)


class JournalTests(TestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser('boss', 'boss@example.com', 'x', first_name='Крум')
        self.client.force_login(self.boss)
        self.list = reverse('admin:admin_logentry_changelist')

    def write(self, record, flag, message='', minutes=0, name=None):
        entry = LogEntry.objects.create(
            user=self.boss, content_type=ContentType.objects.get_for_model(record), object_id=record.pk, object_repr=name or str(record), action_flag=flag,
            change_message=json.dumps(message) if isinstance(message, list) else message,
        )
        LogEntry.objects.filter(pk=entry.pk).update(action_time=timezone.now() - timedelta(minutes=minutes))

    def rows(self, url=None):
        page = self.client.get(url or self.list).content.decode()
        return [' '.join(re.sub(r'<[^>]+>', ' ', row).split()) for row in re.findall(r'<li class="jo-row.*?</li>\s*(?=<li class="jo-row|</ol>)', page, re.S)]

    def test_it_reads_like_a_sentence(self):
        category = Category.objects.create(full_name='Спорт', short_name='sport')
        self.write(category, CHANGE, [{'changed': {'fields': ['Име']}}])
        self.assertIn('Крум промени категорията „Спорт“', self.rows()[0])
        self.write(category, DELETION)
        self.assertIn('Крум изтри категорията „Спорт“', self.rows()[0])
        self.assertContains(self.client.get(self.list), 'Днес')

    def test_the_same_work_is_one_row(self):
        for number in range(3):
            self.write(Category.objects.create(full_name=f'Нова {number}', short_name=f'n{number}'), ADDITION, minutes=number)
        self.assertEqual(len(self.rows()), 1)
        self.assertIn('Крум добави категории: 3', self.rows()[0])
        self.write(Category.objects.first(), CHANGE, minutes=5)
        self.assertEqual(len(self.rows()), 2)

    def test_the_history_of_one_record(self):
        category = Category.objects.create(full_name='Спорт', short_name='sport')
        history = reverse('admin:blog_category_history', args=(category.pk,))
        self.assertContains(self.client.get(history), 'Още никой не е променял този запис')
        self.write(category, ADDITION)
        self.write(category, CHANGE, 'Променени Име.')
        self.assertEqual(len(self.rows(history)), 2)

    def test_the_search_and_the_filters_stay(self):
        self.write(Category.objects.create(full_name='Спорт', short_name='sport'), ADDITION)
        self.write(Category.objects.create(full_name='Изкуство', short_name='art'), ADDITION, minutes=60)
        self.assertEqual(len(self.rows(f'{self.list}?q=Изкуство')), 1)
        self.assertEqual(len(self.rows(f'{self.list}?action_flag__exact=3')), 0)


class LoginPageTests(TestCase):
    def test_the_room_of_the_club(self):
        url = reverse('admin:login')
        page = self.client.get(url, {'next': '/admin/review/'})
        self.assertContains(page, 'class="lp">')
        self.assertContains(page, 'autocomplete="current-password"')
        self.assertContains(page, 'action="/admin/login/?next=%2Fadmin%2Freview%2F"')
        User.objects.create_superuser('boss', 'boss@example.com', 'Дълга-парола-91')
        refused = self.client.post(url, {'username': 'boss', 'password': 'грешна'})
        self.assertContains(refused, 'class="lp" data-failed>')
        self.assertContains(refused, 'role="alert"')
        self.assertContains(refused, 'value="boss"')
        self.assertNotContains(refused, 'грешна')
        self.assertRedirects(self.client.post(f'{url}?next=/admin/review/', {'username': 'boss', 'password': 'Дълга-парола-91'}), '/admin/review/')
        self.assertContains(self.client.post(reverse('admin:logout')), 'class="lp" data-ready>')

    def test_the_page_opened_by_itself_leads_to_the_admin(self):
        User.objects.create_superuser('boss', 'boss@example.com', 'Дълга-парола-91')
        for asked, goes_to in ((None, '/admin/'), ('/admin/review/', '/admin/review/'), ('https://example.com/', '/admin/')):
            with self.subTest(asked=asked):
                page = self.client.get(reverse('admin:login'), {'next': asked} if asked else {})
                field = re.search(r'name="next" value="([^"]*)"', page.content.decode()).group(1)
                answer = self.client.post(reverse('admin:login'), {'username': 'boss', 'password': 'Дълга-парола-91', 'next': field or '/admin/'})
                self.assertRedirects(answer, goes_to, fetch_redirect_response=False)
                self.client.logout()

    def test_a_name_cannot_bring_html(self):
        self.assertNotContains(self.client.post(reverse('admin:login'), {'username': '"><script>x</script>', 'password': 'x'}), '<script>x</script>')


class FormsAndListsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(User.objects.create_superuser('boss', 'boss@example.com', 'x'))
        self.now = timezone.now()

    def event(self, **values):
        return Event.objects.create(**{'title': 'Турнир', 'description': 'd', 'location': 'l', 'attendees_text': 'Всички', 'category': 'Sports', 'start_datetime': self.now, **values})

    def test_one_button_saves_and_the_site_is_next_to_it(self):
        event = self.event()
        page = self.client.get(reverse('admin:blog_event_change', args=(event.pk,)))
        for text in ('name="_save"', 'Запази и остани тук', 'data-delete', 'data-kind="event"', 'has-preview', 'Отвори на сайта'):
            self.assertContains(page, text)
        self.assertNotContains(self.client.get(reverse('admin:blog_event_add')), 'data-delete')

    def test_events_are_shown_and_hidden_from_the_list(self):
        events, url = [self.event(), self.event(title='Концерт')], reverse('admin:blog_event_changelist')
        self.client.post(url, {'action': 'hide_from_site', 'index': '0', '_selected_action': [event.pk for event in events]})
        self.assertFalse(Event.objects.filter(published=True, pk__in=[event.pk for event in events]).exists())
        self.client.post(url, {'action': 'show_on_site', 'index': '0', '_selected_action': [events[0].pk]})
        self.assertEqual(Event.objects.get(published=True, pk__in=[event.pk for event in events]), events[0])

    def test_the_rewards_and_a_badge_open_with_every_kind_of_reward(self):
        for kind in DigitalReward.Kind.values:
            DigitalReward.objects.create(key=kind, title=f'Награда {kind}', kind=kind)  # one without a config, too
        badge = Badge.objects.create(slug='help', title='Помощник', description='…')
        for page in (reverse('admin:blog_digitalreward_changelist'), reverse('admin:blog_badge_change', args=(badge.pk,))):
            response = self.client.get(page)
            self.assertEqual(response.status_code, 200, page)
            for kind in DigitalReward.Kind.values:
                self.assertContains(response, f'class="ga is-{kind} is-solid"')

    def test_a_badge_gets_its_key_by_itself(self):
        self.assertEqual(own_key(Badge, 'slug', 'Гласът на учениците'), 'glasat-na-uchenitsite')
        data = {
            'title': 'Помощник', 'description': 'Помага', 'icon': 'heart', 'rarity': 'common', 'condition_type': 'manual', 'condition_action': '', 'condition_target': '1',
            'points_reward': '0', 'active': 'on',
        }
        for key in ('pomoshtnik', 'pomoshtnik-2'):
            page = self.client.post(reverse('admin:blog_badge_add'), data)
            self.assertEqual(page.status_code, 302, page.context and page.context['errors'])
            self.assertTrue(Badge.objects.filter(slug=key, icon='heart').exists())

    def test_every_action_for_the_ticked_rows_has_a_short_name(self):
        from .templatetags.admin_screens import BULK

        request = self.client.get(reverse('admin:index')).wsgi_request
        missing = {
            name for model_admin in admin.site._registry.values() for name in model_admin.get_actions(request) if name not in BULK
        }
        self.assertEqual(missing, set())

    def test_the_words_after_saving_are_short(self):
        added = self.client.post(reverse('admin:blog_category_add'), {'full_name': 'Спорт', 'short_name': 'sport'}, follow=True)
        self.assertContains(added, 'Добавено: „')
        self.assertContains(added, 'ms-note is-success')
        category = Category.objects.get(short_name='sport')
        changed = self.client.post(reverse('admin:blog_category_change', args=(category.pk,)), {'full_name': 'Спорт и игри', 'short_name': 'sport'}, follow=True)
        self.assertContains(changed, 'Запазено: „')
        self.assertContains(self.client.post(reverse('admin:blog_category_delete', args=(category.pk,)), {'post': 'yes'}, follow=True), 'Изтрито: „Спорт и игри“.')

    def test_a_holiday_is_hidden_and_the_list_says_why(self):
        event = self.event(auto_key='holiday:2026-12-25')
        page = self.client.post(reverse('admin:blog_event_changelist'), {'action': 'delete_selected', 'index': '0', '_selected_action': [event.pk], 'post': 'yes'}, follow=True)
        self.assertContains(page, 'ms-note is-warning')  # admin_lists.js shows it after „Върни“ is over
        event.refresh_from_db()
        self.assertFalse(event.published)

    def test_the_admin_opens_in_a_frame_only_on_this_site(self):
        self.assertEqual(self.client.get(reverse('admin:blog_event_changelist'))['X-Frame-Options'], 'SAMEORIGIN')

    def test_pages_that_looked_like_something_else(self):
        self.assertContains(self.client.get(reverse('admin:blog_scheduleentry_import_csv')), 'Пусни CSV файла тук')
        self.assertContains(self.client.get(reverse('admin:password_change')), 'Въведи сегашната парола')
        person = User.objects.create_user('ani', password='x', first_name='Ани')
        page = self.client.get(reverse('admin:auth_user_password_change', args=(person.pk,)))
        self.assertContains(page, 'Нова парола за <b>Ани</b>')
        self.assertNotContains(page, 'Нов потребител</h1>')
        self.client.post(page.request['PATH_INFO'], {'password1': 'Дълга-парола-91', 'password2': 'Дълга-парола-91', 'usable_password': 'true', 'set-password': ''})
        person.refresh_from_db()
        self.assertTrue(person.check_password('Дълга-парола-91'))
