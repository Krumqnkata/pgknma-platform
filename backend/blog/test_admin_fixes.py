"""Errors in the admin found by the audit of December 2026."""

from datetime import timedelta

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from unittest.mock import patch

from .models import (
    GENERAL_CATEGORY_SLUG, AIContentCheck, Category, Comments, PollOption, PollQuestion, PostImage, Posts,
)
from .test_gallery import GalleryTestMixin


def staff(name, *permissions):
    user = User.objects.create_user(name, password='x', is_staff=True)
    user.user_permissions.add(*Permission.objects.filter(content_type__app_label='blog', codename__in=permissions))
    return user


class PostSavingTests(GalleryTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.general = Category.objects.get_or_create(short_name=GENERAL_CATEGORY_SLUG, defaults={'full_name': 'Общи'})[0]
        self.admin = User.objects.create_superuser('fix-admin', 'fix@example.com', 'x', first_name='Мария', last_name='Иванова')
        self.client.force_login(self.admin)
        self.url = reverse('admin:blog_posts_change', args=(self.post.pk,))

    def send(self, url=None, images=(), **extra):
        return self.client.post(url or self.url, {
            'title': self.post.title, 'hook': self.post.hook, 'content': self.post.content, 'categories': [self.category.pk],
            'published': 'on', 'allowed': 'on', 'published_at_0': '', 'published_at_1': '', 'ai_summary': '', 'post_videos': '',
            'gallery_images': list(images), 'images-TOTAL_FORMS': 0, 'images-INITIAL_FORMS': 0, 'images-MIN_NUM_FORMS': 0,
            'images-MAX_NUM_FORMS': 1000, '_continue': '1', **extra,
        })

    def shown(self, page, name):
        return page.content.decode().split(f'name="{name}" value="')[1].split('"')[0]

    def test_three_other_categories_are_refused_with_words(self):
        others = [Category.objects.create(full_name=name, short_name=name) for name in ('b', 'c')]
        page = self.send(categories=[self.category.pk, *(c.pk for c in others)])
        self.assertContains(page, 'затова изберете най-много 2 други категории')
        self.assertEqual(self.send(categories=[self.category.pk, others[0].pk]).status_code, 302)
        self.assertEqual(self.post.categories.count(), 3)

    def test_a_huge_picture_is_named(self):
        with patch('blog.post_images.MAX_SOURCE_PIXELS', 10):
            page = self.send(images=[self.image_upload('огромна.png', 'red')])
        self.assertContains(page, 'Снимката „огромна.png“ е 4×4 точки')
        self.assertEqual(self.post.images.count(), 0)

    def test_replacing_a_picture_on_its_own_page(self):
        first = PostImage.objects.create(post=self.post, image=self.image_upload('a.png', 'red'))
        PostImage.objects.create(post=self.post, image=self.image_upload('b.png', 'blue'))
        url = reverse('admin:blog_postimage_change', args=(first.pk,))
        data = {'title': '', 'alt_text': '', 'focus_x': 50, 'focus_y': 50, 'position': 0}
        page = self.client.post(url, {**data, 'image': self.image_upload('same.png', 'blue')})
        self.assertContains(page, 'Тази снимка вече присъства в галерията.')
        with patch('blog.post_images.MAX_SOURCE_PIXELS', 10):
            self.assertContains(self.client.post(url, {**data, 'image': self.image_upload('big.png', 'green')}), '4×4 точки')
        self.assertEqual(self.client.post(url, {**data, 'image': self.image_upload('new.png', 'green')}).status_code, 302)

    def test_second_of_two_people_is_told_and_may_still_save(self):
        opened = self.shown(self.client.get(self.url), 'post_version')
        self.assertEqual(self.send(title='На Мария', post_version=opened).status_code, 302)

        self.client.force_login(User.objects.create_superuser('second', 'second@example.com', 'x'))
        page = self.send(title='На Георги', post_version=opened)
        self.assertContains(page, 'Мария Иванова (')
        self.assertContains(page, 'записа промени в тази публикация, докато я редактирахте')
        self.assertContains(page, 'На Георги')  # nothing typed is lost
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'На Мария')

        self.assertEqual(self.send(title='На Георги', post_version=self.shown(page, 'post_version')).status_code, 302)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'На Георги')

    def test_saving_again_or_a_change_of_categories_counts_too(self):
        opened = self.shown(self.client.get(self.url), 'post_version')
        self.assertEqual(self.send(post_version=opened, title='Първи запис').status_code, 302)
        again = self.shown(self.client.get(self.url), 'post_version')
        self.assertNotEqual(opened, again)
        self.assertEqual(self.send(post_version=again, title='Втори запис').status_code, 302)
        before = self.shown(self.client.get(self.url), 'post_version')
        self.post.categories.add(Category.objects.create(full_name='Нова', short_name='nova'))
        self.assertEqual(self.send(post_version=before).status_code, 200)

    def test_newer_ai_summary_is_not_replaced_by_the_old_one(self):
        Posts.objects.filter(pk=self.post.pk).update(ai_summary='Старо')
        opened = self.client.get(self.url)
        self.assertContains(opened, 'name="initial-ai_summary"')
        Posts.objects.filter(pk=self.post.pk).update(ai_summary='Ново от ИИ')
        sent = {'post_version': self.shown(opened, 'post_version'), 'initial-ai_summary': 'Старо', 'ai_summary': 'Старо'}
        self.assertEqual(self.send(**sent).status_code, 302)
        self.post.refresh_from_db()
        self.assertEqual((self.post.ai_summary, self.post.ai_summary_manual), ('Ново от ИИ', False))

        self.send(**{**sent, 'ai_summary': 'Мое'})
        self.post.refresh_from_db()
        self.assertEqual((self.post.ai_summary, self.post.ai_summary_manual), ('Мое', True))


class PollAnswersTests(TestCase):
    def setUp(self):
        self.client.force_login(staff('poll-moderator', 'add_pollquestion', 'change_pollquestion', 'view_pollquestion'))
        self.now = timezone.localtime()

    def send(self, answers, start=None, end=None, title='Въпрос'):
        start, end = start or self.now, end or self.now + timedelta(days=7)
        data = {
            'title': title, 'subtitle': '', 'task_description': '',
            'start_date_0': f'{start:%d.%m.%Y}', 'start_date_1': f'{start:%H:%M}',
            'end_date_0': f'{end:%d.%m.%Y}', 'end_date_1': f'{end:%H:%M}',
            'options-TOTAL_FORMS': len(answers), 'options-INITIAL_FORMS': 0, 'options-MIN_NUM_FORMS': 0, 'options-MAX_NUM_FORMS': 4,
        }
        for index, (text, correct) in enumerate(answers):
            data[f'options-{index}-text'] = text
            if correct:
                data[f'options-{index}-is_correct'] = 'on'
        return self.client.post(reverse('admin:blog_pollquestion_add'), data, follow=True)

    def test_moderator_without_separate_rights_sees_and_saves_the_answers(self):
        self.assertContains(self.client.get(reverse('admin:blog_pollquestion_add')), 'name="options-0-text"')
        self.send([('Да', True), ('Не', False)])
        self.assertEqual(list(PollOption.objects.values_list('key', 'text', 'is_correct')), [('a', 'Да', True), ('b', 'Не', False)])

    def test_unfinished_poll_is_refused(self):
        self.assertContains(self.send([]), 'Въведете поне два отговора')
        self.assertContains(self.send([('Да', True)]), 'Въведете поне два отговора')
        self.assertContains(self.send([('Да', False), ('Не', False)]), 'Отбележете кой отговор е верният')
        self.assertFalse(PollQuestion.objects.exists())

    def test_warns_when_two_polls_run_together(self):
        answers = [('Да', True), ('Не', False)]
        self.assertNotContains(self.send(answers, title='Първа'), 'По същото време върви')
        page = self.send(answers, title='Втора', start=self.now + timedelta(days=2), end=self.now + timedelta(days=9))
        self.assertContains(page, 'По същото време върви и анкетата „Първа“')
        self.assertContains(page, 'само по-късно започналата: „Втора“')
        self.assertNotContains(
            self.send(answers, title='Трета', start=self.now + timedelta(days=20), end=self.now + timedelta(days=27)),
            'По същото време върви',
        )


class FlaggedCommentTests(TestCase):
    def setUp(self):
        self.post = Posts.objects.create(title='t', hook='h', content='c')
        self.flagged = self.comment('Грубо', AIContentCheck.VERDICT_FLAGGED)
        self.fine = self.comment('Хубаво', AIContentCheck.VERDICT_OK)
        self.client.force_login(staff('comment-moderator', 'change_comments', 'view_comments'))
        self.list = reverse('admin:blog_comments_changelist')

    def comment(self, text, verdict):
        comment = Comments.objects.create(content=text, post=self.post)
        comment.ai_checks.all().delete()
        comment.ai_checks.create(verdict=verdict, category='insult', reason='Обида')
        return comment

    def test_one_click_removes_the_mark_and_keeps_the_comment(self):
        url = reverse('admin:blog_comments_reviewed', args=(self.flagged.pk,))
        self.assertContains(self.client.get(self.list), url)
        self.assertNotContains(self.client.get(self.list), reverse('admin:blog_comments_reviewed', args=(self.fine.pk,)))
        self.assertEqual(self.client.get(url).status_code, 405)

        page = self.client.post(url, follow=True)
        self.assertContains(page, 'Коментарът е отбелязан като наред.')
        check = self.flagged.ai_checks.get()
        self.assertEqual((check.verdict, check.reason), (AIContentCheck.VERDICT_OK, 'Прегледан от comment-moderator'))
        self.assertFalse(Comments.objects.filter(ai_checks__verdict=AIContentCheck.VERDICT_FLAGGED).exists())
        self.assertTrue(LogEntry.objects.filter(object_id=self.flagged.pk).exists())

    def test_several_at_once_and_only_with_rights(self):
        data = {'action': 'mark_reviewed', '_selected_action': [self.flagged.pk, self.fine.pk]}
        self.client.force_login(staff('only-looks', 'view_comments'))
        self.client.post(self.list, data)
        self.assertEqual(self.client.post(reverse('admin:blog_comments_reviewed', args=(self.flagged.pk,))).status_code, 403)
        self.assertEqual(self.flagged.ai_checks.get().verdict, AIContentCheck.VERDICT_FLAGGED)

        self.client.force_login(User.objects.get(username='comment-moderator'))
        self.assertContains(self.client.post(self.list, data, follow=True), 'Коментарът е отбелязан като наред.')
        self.assertEqual(self.flagged.ai_checks.get().verdict, AIContentCheck.VERDICT_OK)
        self.assertEqual(self.fine.ai_checks.get().reason, 'Обида')
