from django.contrib import admin
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.test import RequestFactory, TestCase
from django.urls import reverse

from . import accounts
from .models import (
    Comments, Notification, NotificationReadState, PointTransaction, Posts, PushDelivery, PushSubscription, UserProfile,
)


def _hanging(model, seen=()):
    """The kinds that are deleted together with a record of this kind."""
    for rel in model._meta.get_fields(include_hidden=True):
        if rel.auto_created and not rel.concrete and (rel.one_to_many or rel.one_to_one) and rel.on_delete is models.CASCADE:
            yield rel.related_model
            if rel.related_model not in seen:
                yield from _hanging(rel.related_model, (*seen, rel.related_model, model))


class EveryKindTests(TestCase):
    def test_who_may_delete_something_is_not_refused_because_of_its_own_parts(self):
        """If this fails, add the kind to `goes_with` of the admin that is named, or give the role the right."""
        people = [User.objects.create_superuser('boss')]
        for group in Group.objects.all():
            people.append(User.objects.create_user(f'role{group.pk}', is_staff=True, first_name=group.name))
            people[-1].groups.add(group)
        self.assertGreater(len(people), 5)
        refused = set()
        for user in people:
            request = RequestFactory().get('/')
            request.user = User.objects.get(pk=user.pk)
            may = {model: model_admin.has_delete_permission(request) for model, model_admin in admin.site._registry.items()}
            for model, model_admin in admin.site._registry.items():
                if not may[model] or model is Posts:  # a post goes in the bin with everything that is its own
                    continue
                needs = {child for child in _hanging(model) if child in may and not may[child]} - set(getattr(model_admin, 'goes_with', ()))
                refused |= {f'{user.first_name or user.username}: {type(model_admin).__name__} ← {child.__name__}' for child in needs}
        self.assertEqual(refused, set())


class DeletingTests(TestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser('boss', first_name='Шеф')
        self.ani = User.objects.create_user('ani')
        self.client.force_login(self.boss)

    def role(self, name):
        user = User.objects.create_user(f'role-{name}', is_staff=True)
        user.groups.add(Group.objects.get(name=name))
        self.client.force_login(user)

    def sent(self):
        note = Notification.objects.create(text='Проба: стигна ли до телефона?', category='general')
        phone = PushSubscription.objects.create(user=self.ani, endpoint='https://fcm.googleapis.com/fcm/send/one', endpoint_hash='a' * 64, p256dh='p', auth='a')
        PushDelivery.objects.update_or_create(notification=note, subscription=phone, defaults={'status': PushDelivery.Status.SENT})
        NotificationReadState.objects.create(user=self.ani, notification=note)
        return note, phone

    def press(self, thing):
        """„Изтрий“, and then „Изтрий завинаги“."""
        url = reverse(f'admin:{thing._meta.app_label}_{thing._meta.model_name}_delete', args=(thing.pk,))
        page = self.client.get(url)
        return page, self.client.post(url, {'post': 'yes'})

    def test_a_notification_that_was_sent_and_read(self):
        for name in (None, 'Редактори'):
            with self.subTest(name=name):
                if name:
                    self.role(name)
                note, phone = self.sent()
                page, answer = self.press(note)
                self.assertContains(page, 'Да изтрия ли това завинаги?')
                self.assertEqual(answer.status_code, 302)
                self.assertFalse(Notification.objects.filter(pk=note.pk).exists() or NotificationReadState.objects.exists() or PushDelivery.objects.exists())
                phone.delete()

    def test_a_phone_that_has_already_got_something(self):
        self.role('Управление на сайта')
        note, phone = self.sent()
        self.assertEqual(self.press(phone)[1].status_code, 302)
        self.assertFalse(PushSubscription.objects.exists())
        self.assertTrue(Notification.objects.filter(pk=note.pk).exists())

    def test_a_person_goes_with_everything_and_the_words_stay_without_a_name(self):
        self.sent()
        post = Posts.objects.create(title='Мач', hook='h', content='c', published=True, allowed=True)
        Comments.objects.create(content='Коментар, за който после се отнемат точките.', post=post, user=self.ani).delete()
        Comments.objects.create(content='Коментар, който остава на сайта.', post=post, user=self.ani)
        self.assertTrue(PointTransaction.objects.filter(user=self.ani, reversal_of__isnull=False).exists())
        LogEntry.objects.create(user=self.boss, content_type=ContentType.objects.get_for_model(User), object_id=self.ani.pk, object_repr='ani', action_flag=CHANGE, change_message='')
        page, answer = self.press(self.ani)
        self.assertContains(page, 'Остават, но без име: коментари: 1.')
        self.assertEqual(answer.status_code, 302)
        self.assertFalse(User.objects.filter(username='ani').exists() or UserProfile.objects.filter(user_id=self.ani.pk).exists() or PointTransaction.objects.exists())
        self.assertIsNone(Comments.objects.get().user)
        self.assertFalse(LogEntry.objects.filter(object_repr='ani').exists())
        self.assertTrue(accounts.name_is_kept('ani'))

    def test_many_people_at_once_but_never_yourself(self):
        url, both = reverse('admin:auth_user_changelist'), {'action': 'delete_selected', '_selected_action': [self.ani.pk, self.boss.pk]}
        self.assertContains(self.client.post(url, both), 'твоят собствен профил')
        self.assertEqual(self.client.post(url, {**both, 'post': 'yes'}).status_code, 403)
        self.assertEqual(User.objects.count(), 2)
        self.client.post(url, {'action': 'delete_selected', '_selected_action': [self.ani.pk], 'post': 'yes'})
        self.assertEqual(list(User.objects.all()), [self.boss])
        self.assertEqual(self.client.get(reverse('admin:auth_user_delete', args=(self.boss.pk,))).status_code, 403)

    def test_only_full_access_deletes_people(self):
        for name in ('Редактори', 'Модератори', 'Управление на сайта'):
            with self.subTest(name=name):
                self.role(name)
                self.assertEqual(self.client.post(reverse('admin:auth_user_delete', args=(self.ani.pk,)), {'post': 'yes'}).status_code, 403)
        self.assertTrue(User.objects.filter(username='ani').exists())
