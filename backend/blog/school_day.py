"""When the bell rings: „Кой час кога е“ from the page „Програма“, and whether there are lessons on a day.

The site counts the minutes by itself (frontend/src/lib/bell.ts); here it gets what it cannot know: why
there are no lessons today and which is the next day with lessons.
"""

from datetime import timedelta

from django.utils import timezone

from . import site_content
from .school_calendar import DaysOff

GRADES = tuple(range(8, 13))
WEEKEND = {5: 'събота', 6: 'неделя'}
AHEAD = 130  # days: longer than the summer of the class that finishes first


def lessons_on(day):
    """([{start, end}], whether they are the shortened ones). Whether there are lessons at all is another question."""
    lessons, day = site_content.load('lessons'), day.isoformat()
    is_short = bool(lessons['short']) and any(row['day'] <= day <= (row['until'] or row['day']) for row in lessons['short_days'])
    return lessons['short' if is_short else 'times'], is_short


def school_days(asked, today=None):
    """{name: {date, off, next}} for some grades: {'8': [8], 'всички': GRADES}. The bell rings while one of them has lessons."""
    today = today or timezone.localdate()
    ahead = [today + timedelta(days=number) for number in range(AHEAD)]
    calendar = DaysOff(ahead[0], ahead[-1])

    def why(day, grades):
        reasons = [WEEKEND.get(day.weekday()) or calendar.why(day, grade) for grade in grades]
        return reasons[0] if all(reasons) else ''

    return {
        name: {'date': today.isoformat(), 'off': why(today, grades), 'next': next((day.isoformat() for day in ahead[1:] if not why(day, grades)), '')}
        for name, grades in asked.items()
    }


def school_day(today=None):
    """The same for the whole school."""
    return school_days({'school': GRADES}, today)['school']


def times_text(day):
    """For the assistant: „1. час 08:00–08:45; 2. час …“."""
    lessons, is_short = lessons_on(day)
    text = '; '.join(f'{number}. час {row["start"]}–{row["end"]}' for number, row in enumerate(lessons, 1))
    return f'{text} (намалени часове)' if is_short else text
