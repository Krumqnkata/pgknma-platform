"""The films in „Ръководство“."""

import json

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse

from .admin_roles import ADMIN_ROLE_BY_NAME
from .guide_videos import TOPICS
from .models import GuideVideo, Posts, PostVideo
from .site_pages import UsedMedia


def staff(name, *permissions):
    user = User.objects.create_user(name, password='x', is_staff=True)
    user.user_permissions.set(Permission.objects.filter(content_type__app_label='blog', codename__in=permissions))
    return user


class GuideVideoTests(TestCase):
    def setUp(self):
        self.manager = staff('manager', 'change_guidevideo', 'view_mediaitem')
        self.author = staff('author', 'view_mediaitem')
        self.video = PostVideo.objects.create(
            original_name='obikolka.mp4', status=PostVideo.Status.READY, video='library/obikolka.mp4', poster='library/obikolka.jpg', duration=75, in_library=True,
        )

    def choose(self, topic, video):
        return self.client.post(reverse('admin-help-video', args=(topic,)), json.dumps({'video': video}), content_type='application/json')

    def test_a_chosen_film_is_shown_to_everybody_in_the_team(self):
        self.client.force_login(self.manager)
        self.assertEqual(self.choose('tour', self.video.pk).status_code, 200)
        self.assertEqual(GuideVideo.objects.get().updated_by, self.manager)
        self.client.force_login(self.author)
        page = self.client.get(reverse('admin-help'))
        self.assertContains(page, self.video.video.url)
        self.assertContains(page, '1:15')
        self.assertNotContains(page, 'data-guide-choose')

    def test_only_who_manages_the_site_changes_the_films(self):
        self.client.force_login(self.author)
        self.assertEqual(self.choose('tour', self.video.pk).status_code, 403)
        self.assertFalse(GuideVideo.objects.exists())
        self.assertIn('blog.change_guidevideo', ADMIN_ROLE_BY_NAME['Управление на сайта'].permissions)

    def test_an_unknown_topic_or_a_film_of_a_post_is_refused(self):
        post = Posts.objects.create(title='Т', hook='h', content='c', author=self.author)
        of_post = PostVideo.objects.create(post=post, original_name='a.mp4', status=PostVideo.Status.READY, video='a.mp4')
        self.client.force_login(self.manager)
        self.assertEqual(self.choose('nyama-takava', self.video.pk).status_code, 404)
        for wrong in (of_post.pk, 999999, 'x', True, [1]):
            with self.subTest(wrong=wrong):
                self.assertEqual(self.choose('tour', wrong).status_code, 400)
        self.assertEqual(self.client.get(reverse('admin-help-video', args=('tour',))).status_code, 405)

    def test_a_film_is_replaced_and_taken_away(self):
        other = PostVideo.objects.create(original_name='nova.mp4', status=PostVideo.Status.PROCESSING, in_library=True)
        self.client.force_login(self.manager)
        self.choose('tour', self.video.pk)
        self.assertFalse(self.choose('tour', other.pk).json()['ready'])
        self.assertNotContains(self.client.get(reverse('admin-help')), 'obikolka.mp4')  # not ready: nothing broken is shown
        self.choose('tour', None)
        self.assertFalse(GuideVideo.objects.exists())

    def test_a_film_of_the_guide_is_not_free_for_a_post(self):
        self.assertEqual(UsedMedia().of(self.video), [])
        GuideVideo.objects.create(topic='tour', video=self.video)
        self.assertEqual(UsedMedia().of(self.video), ['в „Ръководство“'])
        self.assertIn(self.video.pk, UsedMedia().ids('video'))

    def test_every_topic_has_its_place_in_the_guide(self):
        self.client.force_login(User.objects.create_superuser('boss', password='x'))
        page = self.client.get(reverse('admin-help')).content.decode()
        for topic in TOPICS:
            with self.subTest(topic=topic):
                self.assertEqual(page.count(f'data-guide-video="{topic}"'), 1)
