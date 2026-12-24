"""The post form: details of the new pictures, the text kept in the browser and the check before publishing."""

import json

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission, User
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .forms import GalleryDetailsField
from .models import GENERAL_CATEGORY_SLUG, Category, PostImage, Posts
from .test_gallery import GalleryTestMixin


class GalleryDetailsFieldTests(SimpleTestCase):
    def test_broken_data_counts_as_no_details(self):
        field = GalleryDetailsField(required=False)
        for value in (None, '', '{', '5', 'null', '{"a": 1}'):
            self.assertEqual(field.clean(value), [], value)

    def test_values_are_limited_and_every_file_keeps_its_place(self):
        rows = GalleryDetailsField(required=False).clean(json.dumps([
            'text instead of details',
            {'position': -4, 'is_featured': 'yes', 'title': 't' * 200, 'alt_text': 'a' * 300, 'focus_x': 900, 'focus_y': '7'},
            {'position': True, 'is_featured': True, 'title': None, 'alt_text': '  Отборът  ', 'focus_x': 0, 'focus_y': 100},
        ]))
        self.assertEqual(rows[0], {
            'position': None, 'is_featured': False, 'title': '', 'alt_text': '', 'focus_x': 50, 'focus_y': 50,
        })
        self.assertEqual((rows[1]['position'], rows[1]['is_featured'], rows[1]['focus_x'], rows[1]['focus_y']), (0, False, 100, 50))
        self.assertEqual((len(rows[1]['title']), len(rows[1]['alt_text'])), (150, 255))
        self.assertEqual((rows[2]['position'], rows[2]['alt_text'], rows[2]['focus_x']), (None, 'Отборът', 0))


class PostFormTests(GalleryTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser('form-admin', 'form-admin@example.com', 'x')
        self.client.force_login(self.admin)

    def send(self, url, images=(), rows=(), details=None, **extra):
        data = {
            'title': 'Нова публикация', 'hook': 'Въведение', 'content': 'Текст', 'categories': [self.category.pk],
            'published_at_0': '', 'published_at_1': '', 'ai_summary': '', 'post_videos': '', 'gallery_images': list(images),
            'gallery_details': json.dumps(details) if details is not None else '',
            'images-TOTAL_FORMS': len(rows), 'images-INITIAL_FORMS': len(rows), 'images-MIN_NUM_FORMS': 0, 'images-MAX_NUM_FORMS': 1000,
            '_continue': '1', **extra,
        }
        for index, row in enumerate(rows):
            data.update({f'images-{index}-{name}': value for name, value in row.items()})
        return self.client.post(url, data)

    def test_new_pictures_keep_their_order_and_descriptions(self):
        response = self.send(
            reverse('admin:blog_posts_add'),
            images=[self.image_upload('a.png', 'red'), self.image_upload('b.png', 'blue')],
            details=[
                {'position': 1, 'is_featured': False, 'title': 'Под снимката', 'alt_text': 'Червено', 'focus_x': 10, 'focus_y': 20},
                {'position': 0, 'is_featured': True, 'alt_text': 'Синьо'},
            ],
        )
        self.assertEqual(response.status_code, 302, getattr(response, 'context', None) and response.context['errors'])
        first, second = Posts.objects.get(title='Нова публикация').images.order_by('position')
        self.assertEqual((first.alt_text, first.is_featured), ('Синьо', True))
        self.assertEqual(
            (second.alt_text, second.title, second.is_featured, second.focus_x, second.focus_y),
            ('Червено', 'Под снимката', False, 10, 20),
        )

    def test_a_new_picture_can_go_before_the_saved_ones(self):
        saved = PostImage.objects.create(post=self.post, image=self.image_upload('old.png', 'green'), is_featured=True, position=0)
        response = self.send(
            reverse('admin:blog_posts_change', args=(self.post.pk,)),
            images=[self.image_upload('new.png', 'red')],
            details=[{'position': 0, 'is_featured': True, 'alt_text': 'Нова'}],
            rows=[{'id': saved.pk, 'post': self.post.pk, 'title': '', 'alt_text': 'Стара', 'focus_x': 50, 'focus_y': 50, 'position': 1}],
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            list(self.post.images.order_by('position').values_list('alt_text', 'is_featured')),
            [('Нова', True), ('Стара', False)],
        )

    def test_without_the_script_pictures_are_added_at_the_end(self):
        PostImage.objects.create(post=self.post, image=self.image_upload('old.png', 'green'), is_featured=True, position=4)
        saved = self.post.images.get()
        self.send(
            reverse('admin:blog_posts_change', args=(self.post.pk,)),
            images=[self.image_upload('new.png', 'red')],
            rows=[{
                'id': saved.pk, 'post': self.post.pk, 'title': '', 'alt_text': '', 'is_featured': 'on',
                'focus_x': 50, 'focus_y': 50, 'position': 4,
            }],
        )
        self.assertEqual(list(self.post.images.order_by('position').values_list('position', 'is_featured')), [(4, True), (5, False)])

    def test_browser_is_told_only_about_a_real_save(self):
        url = reverse('admin:blog_posts_add')
        refused = self.send(url, title='', draft_token='abc-123')
        self.assertEqual(refused.status_code, 200)
        self.assertNotIn('saved_draft', refused.cookies)
        self.assertContains(refused, 'data-refused="1"')

        saved = self.send(url, draft_token='abc-123')
        self.assertEqual((saved.cookies['saved_draft'].value, saved.cookies['saved_draft']['path']), ('abc-123', '/admin/'))
        changed = self.send(reverse('admin:blog_posts_change', args=(self.post.pk,)), draft_token='def')
        self.assertEqual(changed.cookies['saved_draft'].value, 'def')
        for wrong in ('', 'a;b', 'х' * 5, 'a' * 65):
            answer = self.send(reverse('admin:blog_posts_change', args=(self.post.pk,)), draft_token=wrong)
            self.assertNotIn('saved_draft', answer.cookies, wrong)

    def test_page_tells_the_check_what_it_needs(self):
        general = Category.objects.get_or_create(short_name=GENERAL_CATEGORY_SLUG, defaults={'full_name': 'Общи'})[0]
        page = self.client.get(reverse('admin:blog_posts_change', args=(self.post.pk,)))
        self.assertContains(page, f'data-post="{self.post.pk}"')
        self.assertContains(page, f'data-user="{self.admin.pk}"')
        self.assertContains(page, 'data-published="1" data-allowed="1"')
        self.assertContains(page, f'data-general-category="{general.pk}"')
        self.assertContains(page, 'data-refused=""')
        self.assertContains(page, 'name="gallery_details"', count=1)
        self.assertNotIn('Други', [title for title, _ in page.context['adminform'].fieldsets])

    def test_the_helper_field_is_not_in_the_action_log(self):
        self.send(
            reverse('admin:blog_posts_change', args=(self.post.pk,)),
            images=[self.image_upload('new.png', 'red')], details=[{'alt_text': 'x'}],
            title=self.post.title, hook=self.post.hook, content=self.post.content, published='on', allowed='on',
        )
        self.assertNotIn('details', LogEntry.objects.latest('pk').change_message)

    def test_an_author_without_gallery_rights_can_open_the_form(self):
        writer = User.objects.create_user('form-writer', password='x', is_staff=True)
        writer.user_permissions.add(*Permission.objects.filter(
            content_type__app_label='blog', codename__in=('change_posts', 'view_posts', 'view_postimage', 'can_view_all_pnp_posts', 'can_edit_users_post'),
        ))
        PostImage.objects.create(post=self.post, image=self.image_upload('old.png', 'green'), alt_text='Стара')
        self.client.force_login(writer)
        page = self.client.get(reverse('admin:blog_posts_change', args=(self.post.pk,)))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="images-0-position"')
