"""What the page of the weekly poll shows under „Статистика“.

Everybody is counted, but a name is shown only for those who switched on „Участва в класацията“ in their
profile, as in the ranking of the points. Where somebody stands is told only to that person.
"""

from urllib.parse import urljoin

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.utils import timezone

from .models import PollAnswer, PollQuestion, UserProfile

RIGHT = Q(pollanswer__selected_option__is_correct=True)
WEEKS = 8  # the chart: the last questions that have started
LEADERS = 5
TELLING = 3  # with fewer answers a question is not „the hardest“, only unlucky
STREAK_LOOKS_BACK = 60


def _role(row):
    return 'administrator' if row['is_superuser'] else 'contributor' if row['is_staff'] else None


def _avatar(profile):
    url = profile.avatar_url if profile else None
    return urljoin(f'{settings.PUBLIC_SITE_URL}/', url.lstrip('/')) if url else None


def _leaderboard():
    rows = list(
        get_user_model().objects.filter(
            is_active=True, userprofile__leaderboard_opt_in=True, pollanswer__selected_option__is_correct=True,
        )
        .annotate(correct_answers=Count('pollanswer', filter=RIGHT))
        .order_by('-correct_answers', 'username', 'id')
        .values('id', 'username', 'correct_answers', 'is_staff', 'is_superuser')[:LEADERS]
    )
    ids = [row['id'] for row in rows]
    profiles = {profile.user_id: profile for profile in UserProfile.objects.filter(user_id__in=ids)}
    answered = dict(PollAnswer.objects.filter(user_id__in=ids).values('user_id').annotate(n=Count('id')).values_list('user_id', 'n'))
    return [
        {
            'id': row['id'],
            'username': row['username'],
            'correct_answers': row['correct_answers'],
            'answers': answered.get(row['id'], row['correct_answers']),
            'avatar_url': _avatar(profiles.get(row['id'])),
            'public_profile': bool(profiles.get(row['id']) and profiles[row['id']].public_profile_enabled),
            'site_role': _role(row),
        }
        for row in rows
    ]


def _counted(questions):
    return questions.annotate(answers=Count('pollanswer'), right=Count('pollanswer', filter=RIGHT))


def _weeks(now):
    started = list(_counted(PollQuestion.objects.filter(start_date__lte=now)).order_by('-start_date', '-pk')[:WEEKS])
    return [
        {
            'id': question.pk,
            'title': question.title,
            'start_date': question.start_date,
            'end_date': question.end_date,
            'answers': question.answers,
            # Until the question closes, how many got it right would be a hint.
            'right_answers': question.right if question.end_date < now else None,
        }
        for question in reversed(started)
    ]


def _share(question):
    return question.right / question.answers


def _question(question):
    return {'id': question.pk, 'title': question.title, 'answers': question.answers, 'right_answers': question.right}


def _extremes(now):
    closed = list(_counted(PollQuestion.objects.filter(end_date__lt=now)).filter(answers__gte=TELLING))
    if not closed:
        return None, None
    hardest = min(closed, key=lambda question: (_share(question), -question.answers))
    easiest = max(closed, key=lambda question: (_share(question), question.answers))
    return _question(hardest), _question(easiest) if easiest.pk != hardest.pk else None


def _streak(user, now):
    """How many questions in a row, up to the newest, the person got right. An open question does not break it."""
    answered = dict(PollAnswer.objects.filter(user=user).values_list('question_id', 'selected_option__is_correct'))
    streak = 0
    for question in PollQuestion.objects.filter(start_date__lte=now).order_by('-start_date', '-pk').only('pk', 'end_date')[:STREAK_LOOKS_BACK]:
        if question.pk not in answered:
            if question.end_date >= now:
                continue
            break
        if not answered[question.pk]:
            break
        streak += 1
    return streak


def _me(user, now):
    mine = PollAnswer.objects.filter(user=user).aggregate(answers=Count('id'), right=Count('id', filter=Q(selected_option__is_correct=True)))
    active = PollAnswer.objects.filter(user__is_active=True)
    ahead = (
        active.filter(selected_option__is_correct=True).values('user').annotate(n=Count('id')).filter(n__gt=mine['right']).count()
        if mine['answers'] else None
    )
    return {
        'answers': mine['answers'],
        'correct_answers': mine['right'],
        'place': ahead + 1 if ahead is not None else None,
        'of': active.values('user').distinct().count(),
        'streak': _streak(user, now) if mine['answers'] else 0,
        'in_leaderboard': UserProfile.objects.filter(user=user, leaderboard_opt_in=True).exists(),
    }


def poll_statistics(user):
    now = timezone.now()
    numbers = PollAnswer.objects.aggregate(
        total_participants=Count('user', distinct=True),
        total_answers=Count('id'),
        correct_answers=Count('id', filter=Q(selected_option__is_correct=True)),
    )
    hardest, easiest = _extremes(now)
    return {
        **numbers,
        'leaderboard': _leaderboard(),
        'weeks': _weeks(now),
        'hardest': hardest,
        'easiest': easiest,
        'me': _me(user, now) if user.is_authenticated else None,
    }
