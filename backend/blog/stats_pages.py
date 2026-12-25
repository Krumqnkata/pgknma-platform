"""Names of the pages of the site for the statistics."""

import re

from .models import Posts, SitePage

PAGES = {
    '/': 'Начало', '/news': 'Новини', '/gallery': 'Галерия', '/events': 'Училищен календар', '/program': 'Учебна програма',
    '/bell-suggest': 'Песни за звънеца', '/weekly-poll': 'Седмична анкета', '/meme-of-the-week': 'Меме на седмицата',
    '/games': 'Игри', '/gamification': 'Точки и награди', '/profile': 'Моят профил', '/users/*': 'Профили на хора',
    '/notification/*': 'Известия', '/login': 'Вход', '/register': 'Регистрация', '/contact': 'Контакт', '/faq': 'Въпроси и отговори',
    '/privacy-policy': 'Политика за поверителност', '/terms-of-service': 'Условия за ползване', '/changelog': 'Промени в сайта',
    '/developers': 'Екипът', '/easter-egg': 'Тайната страница', '/verify-email': 'Потвърждаване на имейл',
}
# Pages on which something can be finished: what „started“ and „done“ mean there.
GOALS = {
    '/weekly-poll': ('Седмична анкета', 'избраха отговор', 'гласуваха'),
    '/register': ('Регистрация', 'започнаха да попълват', 'се регистрираха'),
    '/bell-suggest': ('Предложение за песен', 'започнаха да попълват', 'изпратиха песен или гласуваха'),
    '/meme-of-the-week': ('Меме на седмицата', 'започнаха да попълват', 'качиха меме или гласуваха'),
    '/contact': ('Форма за контакт', 'започнаха да пишат', 'изпратиха съобщение'),
    '/post': ('Коментар под публикация', 'започнаха да пишат', 'пуснаха коментар'),
    '/login': ('Вход', 'започнаха да попълват', 'влязоха'),
}


def page_name(address):
    if address in PAGES:
        return PAGES[address]
    if re.fullmatch(r'/gallery/\d+', address):
        return f'Албум {address.rsplit("/", 1)[1]}'
    if address.startswith('/games/'):
        return f'Игра: {address.rsplit("/", 1)[1]}'
    return address


def page_names(addresses):
    """{address: name}, the posts with their titles."""
    ids = {address: int(match.group(1)) for address in addresses if (match := re.fullmatch(r'/post/(\d+)', address))}
    posts = Posts.with_deleted.in_bulk(set(ids.values()))
    own = {page.path: page.title for page in SitePage.objects.filter(slug__in=[address[1:] for address in addresses if address not in PAGES])}
    return {
        address: f'„{posts[ids[address]].title}“' if address in ids and ids[address] in posts else own.get(address) or page_name(address)
        for address in addresses
    }
