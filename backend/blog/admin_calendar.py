"""The content calendar: a month of posts, events and polls with their covers.

Drafts, planned posts and coming events can be moved to another day, by dragging or
through the dialog. The rights are those of the lists: every query and every change
goes through the ModelAdmin of its model.
"""

import calendar
import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Event, PollQuestion, Posts

DEFAULT_TIME = time(10, 0)
FEED_SIZE = 24
WEEKDAYS = ('Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Нд')
MONTHS = (
    'Януари', 'Февруари', 'Март', 'Април', 'Май', 'Юни',
    'Юли', 'Август', 'Септември', 'Октомври', 'Ноември', 'Декември',
)


class MoveError(Exception):
    """A reason the person can act on."""


def _model_admin(model):
    return admin.site.get_model_admin(model)


def _rows(request, model):
    """What this person sees in the list of the model."""
    model_admin = _model_admin(model)
    if not model_admin.has_view_permission(request):
        return model.objects.none()
    return model_admin.get_queryset(request)


def can_open(request):
    return any(_model_admin(model).has_view_permission(request) for model in (Posts, Event, PollQuestion))


def _posts(request):
    return _rows(request, Posts).annotate(
        shown_at=Coalesce('published_at', 'created_at'),
        comment_count=Count('comments', distinct=True),
    )


def _post_status(post, now):
    if not post.published:
        return 'draft', 'Чернова'
    if not post.allowed:
        return 'waiting', 'Чака одобрение'
    if post.published_at and post.published_at > now:
        return 'planned', 'Планирана'
    return 'published', 'Публикувана'


def _post_item(request, post, now):
    status, label = _post_status(post, now)
    can_move = not post.published or bool(post.published_at and post.published_at > now)
    when = timezone.localtime(post.published_at or post.created_at)
    return {
        'kind': 'post',
        'id': post.pk,
        'title': post.title,
        'status': status,
        'status_label': label,
        'cover': post.banner.url if post.banner else '',
        'when': when,
        'has_date': bool(post.published_at),
        'edit_url': reverse('admin:blog_posts_change', args=[post.pk]),
        'site_url': f'/post/{post.pk}' if status == 'published' else '',
        'movable': can_move and _model_admin(Posts).has_change_permission(request, post),
        'views': getattr(post, 'views_30', 0),
        'comments': getattr(post, 'comment_count', 0),
    }


def _event_item(request, event, now):
    start = timezone.localtime(event.start_datetime)
    end = timezone.localtime(event.end_datetime) if event.end_datetime else None
    return {
        'kind': 'event',
        'id': event.pk,
        'title': event.title,
        'status': 'event' if event.published else 'draft',
        'status_label': 'Събитие' if event.published else 'Скрито събитие',
        'when': start,
        'until': end if end and end.date() != start.date() else None,
        'has_date': True,
        'edit_url': reverse('admin:blog_event_change', args=[event.pk]),
        'site_url': '/events' if event.published else '',
        # Holidays and vacations keep the date of their source.
        'movable': (
            not event.auto_key
            and event.start_datetime > now
            and _model_admin(Event).has_change_permission(request, event)
        ),
    }


def _poll_item(poll):
    return {
        'kind': 'poll',
        'id': poll.pk,
        'title': poll.title,
        'status': 'poll',
        'status_label': 'Анкета',
        'when': timezone.localtime(poll.start_date),
        'until': timezone.localtime(poll.end_date),
        'has_date': True,
        'edit_url': reverse('admin:blog_pollquestion_change', args=[poll.pk]),
        'site_url': '',
        'movable': False,
    }


def _requested_month(request):
    try:
        return datetime.strptime(request.GET.get('month', ''), '%Y-%m').date()
    except ValueError:
        return timezone.localdate().replace(day=1)


def _start_of(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def _month_context(request, first, now):
    weeks = calendar.Calendar().monthdatescalendar(first.year, first.month)
    start, end = _start_of(weeks[0][0]), _start_of(weeks[-1][-1] + timedelta(days=1))

    days = defaultdict(lambda: {'posts': [], 'other': []})
    # Drafts without a date are in the row above the calendar.
    posts = _posts(request).filter(
        Q(published=True) | Q(published_at__isnull=False), shown_at__gte=start, shown_at__lt=end,
    ).order_by('shown_at')
    for post in posts:
        item = _post_item(request, post, now)
        days[item['when'].date()]['posts'].append(item)
    for event in _rows(request, Event).filter(start_datetime__gte=start, start_datetime__lt=end).order_by('start_datetime'):
        item = _event_item(request, event, now)
        days[item['when'].date()]['other'].append(item)
    for poll in _rows(request, PollQuestion).filter(start_date__gte=start, start_date__lt=end).order_by('start_date'):
        item = _poll_item(poll)
        days[item['when'].date()]['other'].append(item)

    today = timezone.localdate()
    grid = [
        {
            'date': day,
            'outside': day.month != first.month,
            'today': day == today,
            'past': day < today,
            'posts': days[day]['posts'],
            'other': days[day]['other'],
        }
        for week in weeks
        for day in week
    ]
    return {
        'days': grid,
        'agenda': [day for day in grid if not day['outside'] and (day['posts'] or day['other'])],
        'month_title': f'{MONTHS[first.month - 1]} {first.year}',
        'previous_month': (first - timedelta(days=1)).strftime('%Y-%m'),
        'next_month': (first + timedelta(days=32)).strftime('%Y-%m'),
    }


def _feed_context(request, now):
    rows = _posts(request).filter(published=True)
    planned = rows.filter(published_at__gt=now).order_by('-published_at')
    latest = rows.exclude(published_at__gt=now).order_by('-shown_at')[:FEED_SIZE]
    return {'feed': [_post_item(request, post, now) for post in (*planned, *latest)]}


def content_calendar(request):
    """Wrapped in admin_site.admin_view in urls.py: staff only."""
    if not can_open(request):
        raise PermissionDenied
    request.current_app = admin.site.name
    now = timezone.now()
    first = _requested_month(request)
    view = 'feed' if request.GET.get('view') == 'feed' else 'month'
    posts = _rows(request, Posts)
    drafts = _posts(request).filter(published=False).order_by('-created_at')[:20]
    context = {
        **admin.site.each_context(request),
        'title': 'Календар на съдържанието',
        'view': view,
        'month': first.strftime('%Y-%m'),
        'weekdays': WEEKDAYS,
        'drafts': [_post_item(request, post, now) for post in drafts],
        'can_add_post': _model_admin(Posts).has_add_permission(request),
        'can_add_event': _model_admin(Event).has_add_permission(request),
        'counts': {
            'published': posts.filter(published=True, allowed=True).exclude(published_at__gt=now).count(),
            'planned': posts.filter(published=True, published_at__gt=now).count(),
            'drafts': posts.filter(published=False).count(),
        },
        **(_feed_context(request, now) if view == 'feed' else _month_context(request, first, now)),
    }
    return TemplateResponse(request, 'admin/content_calendar.html', context)


def _find(request, model, pk):
    model_admin = _model_admin(model)
    item = _rows(request, model).filter(pk=pk).first()
    if item is None:
        raise MoveError('Записът вече го няма. Презаредете страницата.')
    if not model_admin.has_change_permission(request, item):
        raise PermissionDenied
    return model_admin, item


def _move_post(request, pk, day, at, publish):
    model_admin, post = _find(request, Posts, pk)
    now = timezone.now()
    if post.published and not (post.published_at and post.published_at > now):
        raise MoveError('Публикацията вече е излязла и датата ѝ не се мести оттук.')
    if at is None:
        at = timezone.localtime(post.published_at).time() if post.published_at else DEFAULT_TIME
    moment = timezone.make_aware(datetime.combine(day, at))
    if moment <= now:
        raise MoveError('Изберете бъдещ ден и час.')
    changed = ['published_at']
    post.published_at = moment
    if publish and not post.published:
        post.published = True
        changed.append('published')
    post.save(update_fields=changed)
    model_admin.log_change(request, post, [{'changed': {'fields': changed}}])
    return _post_item(request, post, now)


def _move_event(request, pk, day, at):
    model_admin, event = _find(request, Event, pk)
    now = timezone.now()
    if event.auto_key:
        raise MoveError('Датата на празниците и ваканциите идва автоматично.')
    if event.start_datetime <= now:
        raise MoveError('Събитието вече е започнало и не се мести оттук.')
    old_start = timezone.localtime(event.start_datetime).replace(tzinfo=None)
    new_start = datetime.combine(day, at or old_start.time())
    start = timezone.make_aware(new_start)
    if start <= now:
        raise MoveError('Изберете бъдещ ден и час.')
    if event.end_datetime:
        length = timezone.localtime(event.end_datetime).replace(tzinfo=None) - old_start
        event.end_datetime = timezone.make_aware(new_start + length)
    event.start_datetime = start
    try:
        event.full_clean()
    except ValidationError as exc:
        raise MoveError(' '.join(exc.messages)) from exc
    event.save(update_fields=('start_datetime', 'end_datetime'))
    model_admin.log_change(request, event, [{'changed': {'fields': ['start_datetime', 'end_datetime']}}])
    return _event_item(request, event, now)


@require_POST
def content_calendar_move(request):
    try:
        data = json.loads(request.body)
        day = date.fromisoformat(data['day'])
        at = time.fromisoformat(data['time']) if data.get('time') else None
        kind, pk = data['kind'], int(data['id'])
    except (ValueError, TypeError, KeyError, AttributeError):
        return JsonResponse({'error': 'Датата или часът не са попълнени правилно.'}, status=400)

    try:
        if kind == 'post':
            item = _move_post(request, pk, day, at, publish=data.get('publish') is True)
        elif kind == 'event':
            item = _move_event(request, pk, day, at)
        else:
            raise MoveError('Това не може да се мести.')
    except MoveError as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except PermissionDenied:
        return JsonResponse({'error': 'Нямате право да променяте този запис.'}, status=403)
    return JsonResponse({
        'day': item['when'].date().isoformat(),
        'time': item['when'].strftime('%H:%M'),
        'status': item['status'],
        'status_label': item['status_label'],
    })
