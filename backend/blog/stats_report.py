"""The month of the site on one sheet, for the principal: what is in it besides the visits."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from .models import BellSongSuggestion, Comments, DailyTotal, Event, MemeOfWeek, PollAnswer, PostImage
from .stats_insights import number, published_posts
from .visit_stats import day_bounds

MONTHS = ('Януари', 'Февруари', 'Март', 'Април', 'Май', 'Юни', 'Юли', 'Август', 'Септември', 'Октомври', 'Ноември', 'Декември')


def month_name(day):
    return f'{MONTHS[day.month - 1]} {day.year}'


def month_before(day):
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


def report_months(limit=18):
    """[(first day, name)], the newest first, back to the first month with visits."""
    month = timezone.localdate().replace(day=1)
    oldest = DailyTotal.objects.filter(metric='views').order_by('day').values_list('day', flat=True).first() or month
    months = [month]
    while len(months) < limit and months[-1] > oldest:
        months.append(month_before(months[-1]))
    return [(day, month_name(day)) for day in months]


def month_days(month):
    """(first, last) of the month, up to today, and the same days of the month before it."""
    last = min((month + timedelta(days=31)).replace(day=1) - timedelta(days=1), timezone.localdate())
    before = month_before(month)
    whole = last == (month + timedelta(days=31)).replace(day=1) - timedelta(days=1)
    return month, last, before, month - timedelta(days=1) if whole else min(before + (last - month), month - timedelta(days=1))


def school_life(first, last):
    """What the team and the students did on the site in these days."""
    start, end = day_bounds(first)[0], day_bounds(last)[1]

    def count(rows, field='created_at'):
        return rows.filter(**{f'{field}__gte': start, f'{field}__lt': end}).count()

    posts = sum(len(day) for day in published_posts(first, last).values())
    rows = (
        ('article', 'публикации', posts), ('photo_library', 'снимки в тях', count(PostImage.objects.all(), 'post__published_at')),
        ('event', 'събития в календара', count(Event.objects.filter(published=True), 'start_datetime')),
        ('chat', 'коментари', count(Comments.objects.all())), ('ballot', 'гласа в анкетите', count(PollAnswer.objects.all())),
        ('music_note', 'предложени песни', count(BellSongSuggestion.objects.all(), 'submitted_at')),
        ('mood', 'мемета', count(MemeOfWeek.objects.all())), ('person_add', 'нови профили', count(User.objects.filter(is_active=True), 'date_joined')),
    )
    return [{'icon': icon, 'label': label, 'value': number(value)} for icon, label, value in rows if value]
