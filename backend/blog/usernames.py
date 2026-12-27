"""Whether a user name is free, also when it only looks like another one.

„Кrum“ with a Cyrillic „К“ and „Krum“ are different to the computer and the same to a reader, so
nobody may take the name of another person in this way.
"""

import unicodedata

from django.contrib.auth import get_user_model

LOOKALIKES = str.maketrans('авекмнорстухіјѕ', 'abekmhopctyxijs')


def look(name):
    return unicodedata.normalize('NFKC', name).casefold().translate(LOOKALIKES)


def refusal(name, *, except_user=None):
    """Why this name cannot be taken, or ''."""
    if '@' in name:
        return 'Потребителското име се вижда от всички, затова не може да е имейл.'
    return 'Това потребителско име вече е заето.' if is_taken(name, except_user=except_user) else ''


def is_taken(name, *, except_user=None):
    from .accounts import name_is_kept

    if name_is_kept(name):
        return True
    others = get_user_model().objects.all()
    if except_user is not None:
        others = others.exclude(pk=except_user.pk)
    # A school has some hundreds of people, so the names are compared here and not in the database.
    wanted = look(name)
    return any(look(other) == wanted for other in others.values_list('username', flat=True).iterator())
