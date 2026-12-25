"""„Медийна библиотека“ and „Бърза промяна“ in the list of posts."""

import io
import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from . import videos
from .admin_videos import validate_field
from .forms import post_version
from .models import Category, MediaItem, PostDocument, PostImage, Posts, PostVideo

MEDIA = tempfile.mkdtemp()


def picture(name='снимка.jpg', color='red'):
    file = io.BytesIO()
    Image.new('RGB', (80, 60), color).save(file, 'JPEG')
    return SimpleUploadedFile(name, file.getvalue(), 'image/jpeg')


def staff(name, *permissions):
    user = User.objects.create_user(name, password='x', is_staff=True)
    user.user_permissions.set(Permission.objects.filter(content_type__app_label='blog', codename__in=permissions))
    return user


@override_settings(MEDIA_ROOT=MEDIA)
class LibraryTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.author = staff('author', 'view_mediaitem', 'add_mediaitem', 'view_posts', 'view_only_posts')
        self.editor = staff('editor', 'view_mediaitem', 'add_mediaitem', 'view_posts', 'can_view_all_pnp_posts', 'can_edit_users_post')
        self.mine = Posts.objects.create(title='Моята', hook='h', content='c', author=self.author)
        self.other = Posts.objects.create(title='Чуждата', hook='h', content='c', author=self.editor)

    def items(self, **params):
        return self.client.get(reverse('admin:blog_mediaitem_items'), params).json()['items']

    def upload(self, file):
        return self.client.post(reverse('admin:blog_mediaitem_upload'), {'file': file})

    def test_drafts_of_others_are_not_shown_to_an_author(self):
        for post in (self.mine, self.other):
            PostImage.objects.create(post=post, image=picture(color='blue'), title=f'Снимка {post.title}')
            PostDocument.objects.create(post=post, file=SimpleUploadedFile('a.pdf', b'%PDF'))
        foreign = PostImage.objects.get(post=self.other)
        self.client.force_login(self.author)
        self.assertEqual({item['post']['title'] for item in self.items()}, {'Моята'})
        self.assertEqual(self.items(keys=f'i{foreign.pk}'), [])
        self.client.force_login(self.editor)
        self.assertEqual({item['post']['title'] for item in self.items()}, {'Моята', 'Чуждата'})
        self.assertEqual([item['title'] for item in self.items(kind='image', q='Моята')], ['Снимка Моята'])
        self.assertEqual({item['kind'] for item in self.items(kind='file')}, {'file'})
        self.other.move_to_bin(self.editor)
        self.assertEqual({item['post']['title'] for item in self.items()}, {'Моята'})

    def test_a_dropped_picture_waits_and_goes_when_it_is_used(self):
        self.client.force_login(self.author)
        item = self.upload(picture()).json()['item']
        self.assertTrue(item['thumb'] and item['can_change'] and item['post'] is None)
        self.assertEqual(self.upload(picture()).json()['item']['key'], item['key'])  # the same file once
        self.assertEqual(len(self.items(kind='free')), 1)
        PostImage.objects.create(post=self.mine, image=picture())
        self.assertEqual(self.items(kind='free'), [])
        self.assertEqual([found['key'][0] for found in self.items()], ['i'])

    def test_what_is_refused(self):
        self.client.force_login(self.author)
        for file in (SimpleUploadedFile('a.html', b'<script>'), SimpleUploadedFile('a.svg', b'<svg/>'), SimpleUploadedFile('a.jpg', b'not a picture')):
            self.assertEqual(self.upload(file).status_code, 400, file.name)
        self.assertFalse(MediaItem.objects.exists())
        self.client.force_login(staff('nobody', 'view_posts'))
        self.assertEqual(self.upload(picture()).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin:blog_mediaitem_changelist')).status_code, 403)

    def test_name_and_removing_only_by_the_owner_or_an_editor(self):
        self.client.force_login(self.editor)
        key = self.upload(picture()).json()['item']['key']
        self.client.force_login(self.author)
        self.assertEqual(self.client.post(reverse('admin:blog_mediaitem_remove', args=(key,))).status_code, 403)
        self.client.force_login(self.editor)
        self.client.post(reverse('admin:blog_mediaitem_rename', args=(key,)), {'title': 'Патронен празник'})
        self.assertEqual([item['key'] for item in self.items(q='Патронен')], [key])
        self.assertEqual(self.client.post(reverse('admin:blog_mediaitem_remove', args=(key,))).status_code, 200)
        self.assertFalse(MediaItem.objects.exists())
        PostImage.objects.create(post=self.mine, image=picture())
        self.assertEqual(self.client.post(reverse('admin:blog_mediaitem_remove', args=(f'i{PostImage.objects.get().pk}',))).status_code, 403)

    def test_a_video_of_the_library_waits_for_anybody_and_is_not_deleted(self):
        ready = PostVideo.Status.READY
        kept = PostVideo.objects.create(uploaded_by=self.editor, in_library=True, status=ready, original_name='мач.mp4')
        lost = PostVideo.objects.create(uploaded_by=self.editor, status=ready)
        stopped = PostVideo.objects.create(uploaded_by=self.editor, in_library=True, status=PostVideo.Status.UPLOADING)
        self.client.force_login(self.author)
        self.assertEqual([item['id'] for item in self.items(kind='free-video')], [kept.pk])
        value = {'items': [{'id': kept.pk, 'title': ''}], 'removed': []}
        self.assertEqual(validate_field(value, post=self.mine, user=self.author), value)
        PostVideo.objects.update(created_at=timezone.now() - timedelta(days=5))
        videos.delete_unused()
        self.assertEqual(list(PostVideo.objects.all()), [kept])
        self.assertFalse({lost.pk, stopped.pk} & set(PostVideo.objects.values_list('pk', flat=True)))
        kept.post = self.other
        kept.save()
        self.assertEqual(self.items(), [])


class QuickChangeTests(TestCase):
    def setUp(self):
        self.editor = staff('editor', 'view_posts', 'change_posts', 'can_view_all_pnp_posts', 'can_edit_users_post')
        self.author = staff('author', 'view_posts', 'change_posts', 'can_view_all_pnp_posts')
        self.moment = timezone.now().replace(second=17, microsecond=5)
        self.post = Posts.objects.create(title='Стар', hook='h', content='текст', author=self.editor, published=True, published_at=self.moment)
        self.categories = [Category.objects.create(short_name=f'k{index}', full_name=f'К{index}') for index in range(4)]
        self.url = reverse('admin:blog_posts_quick', args=(self.post.pk,))
        self.client.force_login(self.editor)

    def send(self, **changes):
        return self.client.post(self.url, {
            'title': 'Нов', 'published_at': f'{timezone.localtime(self.moment):%Y-%m-%dT%H:%M}', 'categories': [self.categories[0].pk],
            'version': post_version(self.post.pk), **changes,
        })

    def test_only_these_fields_change(self):
        self.assertContains(self.client.get(self.url), 'Стар')
        self.assertEqual(self.send().status_code, 204)
        self.post.refresh_from_db()
        self.assertEqual((self.post.title, self.post.content, self.post.published), ('Нов', 'текст', True))
        self.assertEqual(self.post.published_at.replace(microsecond=0), self.moment.replace(microsecond=0))  # the seconds stay
        self.assertIn(self.categories[0], self.post.categories.all())

    def test_what_is_wrong_is_said(self):
        self.assertContains(self.send(title=''), 'pl-quick', status_code=400)
        self.assertContains(self.send(categories=[row.pk for row in self.categories]), 'най-много', status_code=400)
        self.assertContains(self.send(version='old'), 'междувременно', status_code=400)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Стар')

    def test_posts_of_others(self):
        page = self.client.get(reverse('admin:blog_posts_changelist'))
        self.assertContains(page, self.url)
        self.client.force_login(self.author)
        self.assertNotContains(self.client.get(reverse('admin:blog_posts_changelist')), self.url)
        self.assertEqual(self.send().status_code, 403)
