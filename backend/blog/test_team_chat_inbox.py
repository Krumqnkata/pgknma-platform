"""The list of conversations next to the open chat, and the author's picture in a message."""

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import TeamChatAttachment, TeamChatDiscussion, TeamChatMessage, UserProfile
from .team_chat import create_discussion, create_message, mark_messages_read, serialize_message
from .team_chat_bot import BOT_NAME


class TeamChatInboxTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user('inbox-author', password='x', is_staff=True, first_name='Мария', last_name='Иванова')
        self.reader = User.objects.create_user('inbox-reader', password='x', is_staff=True)
        self.client.force_login(self.reader)

    def inbox(self, active='', user=None):
        if user:
            self.client.force_login(user)
        return self.client.get(reverse('team-chat-inbox'), {'active': active})

    def test_shows_only_the_conversations_this_person_may_open(self):
        shared = create_discussion(author=self.author, title='Обща тема')
        private = create_discussion(
            author=self.author, title='Скрита тема', visibility=TeamChatDiscussion.Visibility.PRIVATE,
            allowed_user_ids=[User.objects.create_user('chosen', is_staff=True).pk],
        )
        create_message(author=self.author, text='Видимо за всички', discussion=shared)
        create_message(author=self.author, text='Само за избрани', discussion=private)

        for url in (reverse('team-chat-inbox'), reverse('team-chat-index'), reverse('team-chat-discussions')):
            page = self.client.get(url)
            self.assertContains(page, 'Обща тема')
            self.assertContains(page, 'Мария: Видимо за всички')
            self.assertNotContains(page, 'Скрита тема')
            self.assertNotContains(page, 'Само за избрани')
        self.assertContains(self.inbox(user=self.author), 'Вие: Само за избрани')

    def test_unread_count_except_for_the_open_conversation(self):
        discussion = create_discussion(author=self.author, title='Тема')
        create_message(author=self.author, text='Едно', discussion=discussion)
        create_message(author=self.author, text='Две', discussion=discussion)

        inbox = self.inbox().context['inbox']
        self.assertEqual(inbox['rows'][0]['unread'], 2)
        opened = self.inbox(str(discussion.pk)).context['inbox']
        self.assertEqual((opened['rows'][0]['unread'], opened['rows'][0]['active']), (0, True))

    def test_general_chat_line(self):
        self.assertContains(self.inbox(), 'Още няма съобщения')
        create_message(author=self.author, text='Старо')
        photo = create_message(author=self.author, text='временно')
        TeamChatMessage.objects.filter(pk=photo.pk).update(text='')
        TeamChatAttachment.objects.create(message=photo, uploaded_by=self.author, byte_size=1, width=1, height=1)
        self.assertEqual(self.inbox().context['inbox']['general']['preview'], 'Мария: Снимка')
        self.assertEqual(self.inbox().context['inbox']['general']['unread'], 2)

        TeamChatMessage.objects.filter(pk=photo.pk).update(deleted_at=timezone.now())
        self.assertEqual(self.inbox().context['inbox']['general']['preview'], 'Мария: Старо')
        mark_messages_read(self.reader, photo.pk)
        self.assertEqual(self.inbox().context['inbox']['general']['unread'], 0)

    def test_closed_discussions_come_last_and_text_is_escaped(self):
        closed = create_discussion(author=self.author, title='Приключена тема')
        create_discussion(author=self.author, title='<script>alert(1)</script>')
        TeamChatDiscussion.objects.filter(pk=closed.pk).update(
            status=TeamChatDiscussion.Status.RESOLVED, updated_at=timezone.now(),
        )
        page = self.inbox()
        self.assertEqual([row['resolved'] for row in page.context['inbox']['rows']], [False, True])
        self.assertNotContains(page, '<script>')
        self.assertContains(page, '&lt;script&gt;')

    def test_not_for_people_outside_the_team(self):
        self.client.force_login(User.objects.create_user('pupil', password='x'))
        self.assertNotEqual(self.client.get(reverse('team-chat-inbox')).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('team-chat-inbox')).status_code, 302)

    def test_message_carries_the_picture_of_its_author(self):
        request = RequestFactory().get('/')
        request.user = self.reader
        message = create_message(author=self.author, text='Здравей')
        self.assertIsNone(serialize_message(message, request)['author_avatar'])

        UserProfile.objects.update_or_create(user=self.author, defaults={'avatar_source': 'preset', 'avatar_preset': 'robot'})
        message = TeamChatMessage.objects.get(pk=message.pk)
        self.assertIn('avatars/robot.svg', serialize_message(message, request)['author_avatar'])

        robot = TeamChatMessage.objects.create(author=None, author_name=BOT_NAME, text='Готово')
        self.assertIn('images/logo.png', serialize_message(robot, request)['author_avatar'])
        # A deleted profile keeps its name, but never the site's logo.
        gone = TeamChatMessage.objects.create(author=None, author_name='Стар колега', text='Здравей')
        self.assertIsNone(serialize_message(gone, request)['author_avatar'])
