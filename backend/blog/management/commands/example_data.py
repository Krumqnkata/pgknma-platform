"""python manage.py example_data: fills an empty local site with invented news, events, people and visits."""

import math
import random
import secrets
from datetime import datetime, time, timedelta
from io import BytesIO

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from blog import site_pages
from blog.models import (
    BellSongSuggestion, Category, Changelog, Comments, Event, MemeOfWeek, Notification, PageView, PollAnswer, PollOption, PollQuestion, PostImage, Posts, PrivacyPolicy, ScheduleEntry, SitePage,
    SiteSettings, TermsOfService, UserProfile, meme_week_start,
)

PEOPLE = {  # name: (first name, is it for the team)
    'primer_urednik': ('Примерен уредник', True), 'primer_maya': ('Майя', False), 'primer_boris': ('Борис', False), 'primer_viki': ('Вики', False), 'primer_ivo': ('Иво', False),
}
CATEGORIES = (('Новини', 'novini'), ('Състезания', 'sastezaniya'), ('Клубове', 'klubove'))
# (days ago, category, title, what is on the card, text, pictures)
POSTS = (
    (1, 1, 'Отборът ни е на финала по роботика', 'Три дни, един робот и много тиксо.', '## Как мина\n\nРоботът **тръгна от първия път**. От втория – също, но наобратно.\n\n- подреждане на кубчета\n- следене на линия\n- паркиране\n\n> „Най-трудно беше да не го пипаме.“\n\nФиналът е след две седмици.', 5),
    (3, 2, 'Клубът по астрономия гледа звезди от покрива', 'Облачно беше, но чаят беше топъл.', 'Следващата среща е в **петък в 19:00**. Вземи си яке.\n\n| Час | Какво |\n| --- | --- |\n| 19:00 | Луна |\n| 19:30 | Юпитер |', 3),
    (6, 0, 'Новите компютри в кабинет 204 работят', 'Двайсет машини и нито един забравен пароль.', 'Кабинетът е отворен всеки ден до 17:00. Правилата са три: без храна, без напитки, без `sudo rm`.', 2),
    (9, 1, 'Математика за двама: резултатите', 'Състезание, в което се разрешава подсказване.', 'Участваха **48 двойки**. Най-хубавото решение беше на гърба на касова бележка.', 1),
    (14, 0, 'Библиотеката има нов рафт с фантастика', 'Петдесет книги, дарени от випускници.', 'Книга се взима за три седмици. Ако ти хареса, остави бележка вътре за следващия.', 4),
    (21, 2, 'Радиото търси гласове', 'Не е нужно да пееш. Нужно е да дойдеш навреме.', 'Прослушването е в малкия салон. Носи си един любим текст, който се чете за минута.', 0),
    (35, 0, 'Есенният базар събра 1200 лева за дворовете', 'Мъфините свършиха за единайсет минути.', 'С парите ще купим пейки и дървета. Гласуването за мястото им е в анкетата.', 6),
)
# (days from today, hour, title, place, kind)
EVENTS = (
    (3, 14, 'Турнир по програмиране', 'Кабинет 204', 'Academic'), (8, 18, 'Вечер на настолните игри', 'Библиотеката', 'Community'), (16, 10, 'Ден на отворените врати', 'Фоайето', 'Community'),
    (27, 17, 'Концерт на училищната група', 'Големият салон', 'Arts'), (-6, 13, 'Приятелски мач по волейбол', 'Физкултурният салон', 'Sports'), (-20, 9, 'Изложба на проекти', 'Коридорът на втория етаж', 'Arts'),
)
SUBJECTS = ('Математика', 'Български език', 'Английски език', 'Програмиране', 'Физика', 'История', 'Физическо', 'Химия', 'География', 'Биология')
# (weeks ago, question, the right answer first, why)
POLLS = (
    (0, 'Колко е 0,1 + 0,2 в повечето езици за програмиране?', ('0,30000000000000004', '0,3', '0,03', 'Грешка'), 'Компютърът пази числата в двоична система, а там 0,1 е безкрайна дроб.'),
    (1, 'Кое от тези е най-бързо?', ('Процесорният кеш', 'SSD диск', 'Оперативната памет', 'Интернетът в кабинета'), 'Кешът е в самия процесор.'),
    (2, 'Какво значи „404“?', ('Страницата я няма', 'Сървърът спи', 'Паролата е грешна', 'Свърши мястото'), 'Числата, които започват с 4, са за грешка в заявката.'),
)
SONGS = (('Rick Astley – Never Gonna Give You Up', 'dQw4w9WgXcQ', 'morning', 7), ('PSY – Gangnam Style', '9bZkp7q19f0', 'afterLunch', 4), ('Ed Sheeran – Shape of You', 'JGwWNGJdvx8', 'startClass', 2))
MEMES = ('Когато кодът тръгне от първия път', 'Аз в понеделник, първи час', 'Домашното: „само пет минути“')
PAGE = {
    'title': 'Примерна страница', 'slug': 'primerna-stranica', 'label': 'Пример', 'text': 'Направена с блокове от админ панела, без код.', 'art': 'rocket', 'picture': '', 'published': True,
    'blocks': [
        {'type': 'text', 'text': 'Отвори **Съдържание → Страници** в админ панела и я промени.'},
        {'type': 'timeline', 'rows': [{'when': 'Първо', 'title': 'Измисли какво искаш да кажеш', 'text': ''}, {'when': 'После', 'title': 'Избери блок', 'text': 'Има дванайсет вида.'}]},
        {'type': 'questions', 'title': 'Чести въпроси', 'rows': [{'question': 'Мога ли да я изтрия?', 'answer': 'Да. Всичко тук е измислено.'}]},
    ],
}
LEGAL = '## Това е пример\n\nИстинският текст се пише в админ панела и се пази с дата. Тук е само за да работи сайтът на твоя компютър.'


def is_local():
    """Only a computer for work: never the server, and never a copy of its database."""
    return settings.DEBUG and connection.vendor == 'sqlite'


def picture(seed, size=(1200, 800)):
    """Circles over two colours, so no picture of a real person or place is needed."""
    dice = random.Random(seed)
    hue = dice.randrange(360)
    image = Image.new('RGB', size, f'hsl({hue}, 45%, 32%)')
    draw = ImageDraw.Draw(image)
    for step in range(14):
        radius = dice.randrange(60, 320)
        x, y = dice.randrange(size[0]), int(size[1] / 2 + math.sin(step) * size[1] / 3)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=f'hsl({(hue + dice.randrange(-40, 60)) % 360}, 50%, {dice.randrange(35, 75)}%)')
    file = BytesIO()
    image.save(file, 'WEBP', quality=80)
    return ContentFile(file.getvalue(), name=f'primer-{seed}.webp')


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument('--password', help='For all example people. Without it: a new one, written at the end.')

    def handle(self, *args, password=None, **options):
        if not is_local():
            raise CommandError('Примерните данни са само за местен компютър: DJANGO_DEBUG=True и DB_ENGINE=sqlite.')
        if Posts.objects.exists() or User.objects.exists():
            raise CommandError('Тук вече има хора или публикации. За ново начало изтрий файла db.sqlite3 и пусни migrate.')
        self.now, self.dice = timezone.now().replace(minute=0, second=0, microsecond=0), random.Random(2025)
        password = password or secrets.token_urlsafe(9)
        with transaction.atomic():
            people = self.people(password)
            posts = self.posts(people)
            self.calendar_and_timetable()
            self.polls(people)
            self.songs_and_memes(people)
            self.site(people['primer_urednik'])
            self.visits(posts)
        self.stdout.write(self.style.SUCCESS(f'Готово. Всички хора са с парола {password}'))
        self.stdout.write('  primer_urednik – за админ панела: http://127.0.0.1:8000/admin/\n  primer_maya – ученик, за сайта: http://127.0.0.1:5173/login')

    def people(self, password):
        found = {}
        for name, (first_name, team) in PEOPLE.items():
            create = User.objects.create_superuser if team else User.objects.create_user
            found[name] = user = create(name, f'{name}@example.com', password, first_name=first_name)
            UserProfile.objects.update_or_create(user=user, defaults={'email_verified': True, 'public_profile_enabled': True, 'leaderboard_opt_in': True, 'gamification_points': self.dice.randrange(10, 240)})
        return found

    def posts(self, people):
        categories = [Category.objects.create(full_name=full_name, short_name=short_name) for full_name, short_name in CATEGORIES]
        pupils = [user for user in people.values() if not user.is_staff]
        made = []
        for number, (days, category, title, hook, text, pictures) in enumerate(POSTS):
            when = self.now - timedelta(days=days)
            post = Posts.objects.create(title=title, hook=hook, content=text, author=people['primer_urednik'], published=True, allowed=True, published_at=when, publication_notified_at=when)
            post.categories.add(categories[category])
            for position in range(pictures):
                PostImage.objects.create(post=post, image=picture(number * 10 + position), title=f'Снимка {position + 1}', alt_text='Цветни кръгове', position=position, is_featured=position == 0)
            Posts.objects.filter(pk=post.pk).update(created_at=when)
            made.append(post)
        first = Comments.objects.create(post=made[0], user=pupils[0], content='Браво! Ще има ли запис от финала?')
        Comments.objects.create(post=made[0], user=people['primer_urednik'], parent=first, content='Да, качваме го още същата вечер.')
        Comments.objects.create(post=made[1], user=pupils[1], content='Кой носи чая следващия път?')
        return made

    def calendar_and_timetable(self):
        for days, hour, title, place, kind in EVENTS:
            start = timezone.make_aware(datetime.combine(timezone.localdate() + timedelta(days=days), time(hour)))
            Event.objects.create(
                title=title, start_datetime=start, end_datetime=start + timedelta(hours=2), location=place, category=kind, description='Измислено събитие за примера.', attendees_text='Всички', published=True,
                publication_notified_at=self.now, reminder_notified_at=self.now,
            )
        for grade in ('8А', '9Б', '10В', '11А', '12Б'):
            for lesson in range(1, 8):
                ScheduleEntry.objects.create(
                    class_name=grade, lesson_number=lesson, **{day: self.dice.choice(SUBJECTS) if lesson < 7 or self.dice.random() < .5 else '' for day in ('monday', 'tuesday', 'wednesday', 'thursday', 'friday')},
                )

    def polls(self, people):
        monday = timezone.make_aware(datetime.combine(timezone.localdate() - timedelta(days=timezone.localdate().weekday()), time()))
        for weeks, title, answers, why in POLLS:
            start = monday - timedelta(weeks=weeks)
            question = PollQuestion.objects.create(title=title, explanation=why, start_date=start, end_date=start + timedelta(days=7, seconds=-1), activation_notified_at=self.now)
            order = self.dice.sample(range(4), 4)
            options = [PollOption.objects.create(question=question, text=answers[place], key=key, is_correct=place == 0) for key, place in zip('abcd', order, strict=True)]
            for user in list(people.values())[1 + (weeks == 0):]:  # primer_maya can still answer this week
                right = options[order.index(0)]
                PollAnswer.objects.create(user=user, question=question, selected_option=right if self.dice.random() < .6 else self.dice.choice(options))

    def songs_and_memes(self, people):
        pupils = [user for user in people.values() if not user.is_staff]
        for title, video, slot, votes in SONGS:
            BellSongSuggestion.objects.create(user=self.dice.choice(pupils), title=title, link=f'https://www.youtube.com/watch?v={video}', slot=slot, status='approved', votes=votes)
        BellSongSuggestion.objects.create(user=pupils[0], title='Песен, която чака одобрение', link='https://www.youtube.com/watch?v=jNQXAC9IVRw', slot='special')
        for number, title in enumerate(MEMES):
            MemeOfWeek.objects.create(user=self.dice.choice(pupils), title=title, image=picture(900 + number, (800, 800)), status='approved', week_start=meme_week_start(), votes=self.dice.randrange(1, 9))

    def site(self, editor):
        SiteSettings.objects.get_or_create(pk=1)
        PrivacyPolicy.objects.create(user=editor, content=LEGAL)
        TermsOfService.objects.create(user=editor, content=LEGAL)
        Changelog.objects.create(content='## Първо пускане\n\n- сайтът работи на твоя компютър\n- данните са измислени', is_active=True, notification_notified_at=self.now)
        Notification.objects.create(text='Добре дошли в примерния сайт!', enabled=True, action_url='/primerna-stranica')
        page, wrong = site_pages.clean_page(PAGE)
        if wrong:
            raise CommandError(f'Примерната страница вече не е по правилата за блоковете: {wrong}')
        site_pages.keep(SitePage(), page, editor)

    def visits(self, posts):
        """A month of visits, so the statistics in the admin are not empty."""
        paths = ['/', '/', '/', '/news', '/events', '/program', '/program', '/bell-suggest', '/weekly-poll', '/meme-of-the-week', '/gallery']
        rows, moments = [], []
        for _ in range(900):
            post = self.dice.choice(posts) if self.dice.random() < .35 else None
            seconds, entry = self.dice.randrange(5, 240), self.dice.random() < .5
            rows.append(PageView(
                path=f'/post/{post.pk}' if post else self.dice.choice(paths), post=post, visitor=f'{self.dice.getrandbits(40):010x}', entry=entry, source=self.dice.choice(['direct', 'direct', 'google', 'instagram', 'facebook']) if entry else '',
                device=self.dice.choice(['phone', 'phone', 'phone', 'computer', 'tablet']), browser=self.dice.choice(['chrome', 'chrome', 'safari', 'firefox']), system=self.dice.choice(['android', 'ios', 'windows']),
                country='BG', city=self.dice.choice(['Стара Загора', 'Стара Загора', 'Казанлък', 'София']), load_ms=self.dice.randrange(300, 2600), seconds=seconds, read_percent=min(100, seconds) if post else None,
            ))
            moments.append(self.now - timedelta(days=self.dice.triangular(0, 30, 0), hours=self.dice.randrange(0, 14)))
        PageView.objects.bulk_create(rows)
        rows = list(PageView.objects.order_by('pk'))  # there were none before; MySQL does not say the numbers of the new ones
        for row, moment in zip(rows, moments, strict=True):
            row.created_at = moment
        PageView.objects.bulk_update(rows, ['created_at'], batch_size=200)
