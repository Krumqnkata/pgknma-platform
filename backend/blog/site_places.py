"""The point on the map for an address, for the block „Карта“. Asked only from the admin, when somebody presses „Намери“."""

import hashlib
import logging
import re

import requests
from django.core.cache import cache

logger = logging.getLogger(__name__)

SEARCH = 'https://nominatim.openstreetmap.org/search'


class PlaceNotFound(Exception):
    """`words` are for the person."""

    def __init__(self, words):
        super().__init__(words)
        self.words = words


def find_place(words):
    """{'lat', 'lon'} of an address, or of coordinates like „42.4264, 25.6457“ copied from a map."""
    words = ' '.join(str(words).split())[:200]
    if found := re.search(r'(-?\d{1,2}\.\d{3,})\s*[,; ]\s*(-?\d{1,3}\.\d{3,})', words):
        return {'lat': float(found[1]), 'lon': float(found[2])}
    if len(words) < 4:
        raise PlaceNotFound('Напиши улица и град, например „бул. Цар Симеон Велики 100, Стара Загора“.')
    key = f'site-place:{hashlib.sha256(words.casefold().encode()).hexdigest()}'
    if known := cache.get(key):
        return known
    try:
        answer = requests.get(
            SEARCH, params={'q': words, 'format': 'jsonv2', 'limit': 1, 'countrycodes': 'bg', 'accept-language': 'bg'},
            headers={'User-Agent': 'school-site-admin/1.0'}, timeout=8,
        )
        answer.raise_for_status()
        rows = answer.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning('The map did not answer: %s', type(exc).__name__)
        raise PlaceNotFound('Картата не отговори. Опитай пак след малко или постави координати, например 42.4264, 25.6457.') from exc
    if not rows:
        raise PlaceNotFound('Не намирам такъв адрес. Опитай само с улица и град или постави координати от картата.')
    place = {'lat': round(float(rows[0]['lat']), 6), 'lon': round(float(rows[0]['lon']), 6)}
    cache.set(key, place, 86400)
    return place
