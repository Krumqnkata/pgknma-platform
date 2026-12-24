"""All pictures of the posts as a gallery, with the description under each one."""

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse

from .models import PostImage
from .test_gallery import GalleryTestMixin


class PostImagesListTests(GalleryTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.described = PostImage.objects.create(post=self.post, image=self.image_upload('a.png', 'red'), alt_text='Отборът')
        self.bare = PostImage.objects.create(post=self.post, image=self.image_upload('b.png', 'blue'), position=1)
        self.client.force_login(User.objects.create_superuser('image-admin', 'image@example.com', 'x'))
        self.url = reverse('admin:blog_postimage_changelist')

    def save(self, texts):
        data = {'form-TOTAL_FORMS': len(texts), 'form-INITIAL_FORMS': len(texts), 'form-MIN_NUM_FORMS': 0, 'form-MAX_NUM_FORMS': 1000, '_save': 'Запис'}
        for index, (image, text) in enumerate(texts):
            data.update({f'form-{index}-id': image.pk, f'form-{index}-alt_text': text})
        return self.client.post(self.url, data)

    def test_cards_count_and_filter(self):
        page = self.client.get(self.url)
        self.assertContains(page, ' pl-cards"')
        self.assertContains(page, 'Без описание <b>1</b>')
        self.assertContains(page, 'aria-label="Описание на снимката"', count=2)
        only = self.client.get(self.url, {'alt': 'missing'}).context['cl'].result_list
        self.assertEqual([image.pk for image in only], [self.bare.pk])
        self.client.cookies['postimage_view'] = 'table'
        self.assertNotContains(self.client.get(self.url), ' pl-cards"')

    def test_descriptions_are_saved_together(self):
        before = self.bare.file_hash
        self.assertEqual(self.save([(self.described, 'Отборът'), (self.bare, 'Купата')]).status_code, 302)
        self.bare.refresh_from_db()
        self.assertEqual((self.bare.alt_text, self.bare.file_hash), ('Купата', before))
        self.assertNotContains(self.client.get(self.url), 'Без описание <b>')

    def test_who_may_only_look_gets_no_fields(self):
        viewer = User.objects.create_user('image-viewer', password='x', is_staff=True)
        viewer.user_permissions.add(*Permission.objects.filter(content_type__app_label='blog', codename__in=('view_postimage', 'can_view_all_pnp_posts')))
        self.client.force_login(viewer)
        self.assertNotContains(self.client.get(self.url), 'aria-label="Описание на снимката"')
        self.assertEqual(self.save([(self.described, 'x'), (self.bare, 'y')]).status_code, 403)
