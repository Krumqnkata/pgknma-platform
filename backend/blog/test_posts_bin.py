"""„Изтрий“ moves a post to the bin; it can be put back for 30 days."""

from datetime import timedelta

from django.contrib.auth.models import Permission, User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Comments, PostImage, Posts
from .test_gallery import GalleryTestMixin


class PostsBinTests(GalleryTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser('bin-admin', 'bin@example.com', 'x', first_name='Мария')
        self.client.force_login(self.admin)
        self.image = PostImage.objects.create(post=self.post, image=self.image_upload('a.png', 'red'))
        self.comment = Comments.objects.create(content='Браво', post=self.post)
        self.list, self.bin = reverse('admin:blog_posts_changelist'), reverse('admin:blog_posts_bin')
        self.delete = reverse('admin:blog_posts_delete', args=(self.post.pk,))

    def site(self):
        """Is the post anywhere where visitors look?"""
        listed = str(self.client.get('/api/posts/').json()).count(self.post.title)
        opened = self.client.get(f'/api/posts/{self.post.pk}/').status_code == 200
        return bool(listed), opened, self.post.title in self.client.get('/sitemap/').content.decode() or f'/post/{self.post.pk}' in self.client.get('/sitemap/').content.decode()

    def test_deleted_post_leaves_the_site_and_comes_back_as_it_was(self):
        self.assertEqual(self.site(), (True, True, True))
        self.assertContains(self.client.get(self.delete), 'Да преместя ли публикацията в кошчето?')
        page = self.client.post(self.delete, {'post': 'yes'}, follow=True)
        self.assertContains(page, 'и може да се върне до 30 дни')

        self.assertEqual(self.site(), (False, False, False))
        self.assertFalse(Posts.objects.filter(pk=self.post.pk).exists())
        self.assertNotContains(self.client.get(self.list), self.post.title)
        self.assertNotContains(self.client.get(reverse('admin-content-calendar')), self.post.title)
        self.assertNotContains(self.client.get(reverse('admin:blog_postimage_changelist')), 'field-alt_text')
        self.assertTrue(PostImage.objects.filter(pk=self.image.pk).exists() and Comments.objects.filter(pk=self.comment.pk).exists())
        page = self.client.get(self.bin)
        self.assertContains(page, self.post.title)
        self.assertContains(page, 'Беше публикувана')
        self.assertContains(page, 'от Мария')
        self.assertContains(page, 'Остават 30 дни')

        page = self.client.post(reverse('admin:blog_posts_bin_restore', args=(self.post.pk,)), follow=True)
        self.assertContains(page, 'отново е на сайта')
        self.assertEqual(self.site(), (True, True, True))
        self.post.refresh_from_db()
        self.assertEqual((self.post.published, self.post.deleted_at, self.post.deleted_by), (True, None, None))
        self.assertIn(self.category, self.post.categories.all())

    def test_draft_comes_back_as_a_draft(self):
        draft = Posts.objects.create(title='Чернова', hook='h', content='c')
        draft.move_to_bin(self.admin)
        draft.restore_from_bin()
        self.assertFalse(Posts.objects.get(pk=draft.pk).published)

    def test_several_at_once(self):
        other = Posts.objects.create(title='Втора', hook='h', content='c')
        data = {'action': 'delete_selected', '_selected_action': [self.post.pk, other.pk]}
        self.assertContains(self.client.post(self.list, data), 'Да преместя ли 2 публикации в кошчето?')
        self.assertContains(self.client.post(self.list, {**data, 'post': 'yes'}, follow=True), 'могат да се върнат до 30 дни')
        self.assertEqual(Posts.with_deleted.filter(deleted_at__isnull=False, deleted_by=self.admin).count(), 2)

    def test_forever_only_by_a_superuser_and_only_from_the_bin(self):
        url = reverse('admin:blog_posts_bin_delete', args=(self.post.pk,))
        self.assertEqual(self.client.post(url).status_code, 404)
        self.post.move_to_bin(self.admin)
        editor = User.objects.create_user('bin-editor', password='x', is_staff=True)
        editor.user_permissions.add(*Permission.objects.filter(
            content_type__app_label='blog', codename__in=('delete_posts', 'view_posts', 'can_edit_users_post', 'can_view_all_pnp_posts'),
        ))
        self.client.force_login(editor)
        self.assertNotContains(self.client.get(self.bin), 'Изтрий завинаги')
        self.assertEqual(self.client.post(url).status_code, 403)

        self.client.force_login(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertContains(self.client.post(url, follow=True), 'е изтрита завинаги')
        self.assertFalse(Posts.with_deleted.filter(pk=self.post.pk).exists())
        self.assertFalse(self.image.image.storage.exists(self.image.image.name))

    def test_authors_see_only_their_own_and_others_nothing(self):
        self.post.move_to_bin(self.admin)
        own = Posts.objects.create(title='Моя', hook='h', content='c', author=User.objects.create_user('bin-writer', password='x', is_staff=True))
        own.move_to_bin(own.author)
        own.author.user_permissions.add(*Permission.objects.filter(content_type__app_label='blog', codename__in=('delete_posts', 'view_posts')))
        self.client.force_login(own.author)
        page = self.client.get(self.bin)
        self.assertContains(page, 'Моя')
        self.assertNotContains(page, self.post.title)
        self.assertEqual(self.client.post(reverse('admin:blog_posts_bin_restore', args=(self.post.pk,))).status_code, 404)

        self.client.force_login(User.objects.create_user('bin-nobody', password='x', is_staff=True))
        self.assertEqual(self.client.get(self.bin).status_code, 403)

    def test_daily_cleanup_empties_only_what_is_older_than_30_days(self):
        fresh = Posts.objects.create(title='Скорошна', hook='h', content='c')
        for post, days in ((self.post, 31), (fresh, 29)):
            post.move_to_bin(self.admin)
            Posts.with_deleted.filter(pk=post.pk).update(deleted_at=timezone.now() - timedelta(days=days))
        live = Posts.objects.create(title='На сайта', hook='h', content='c')
        call_command('cleanup_personal_data', '--dry-run', verbosity=0)
        self.assertEqual(Posts.with_deleted.count(), 3)
        call_command('cleanup_personal_data', verbosity=0)
        self.assertEqual(set(Posts.with_deleted.values_list('title', flat=True)), {fresh.title, live.title})
