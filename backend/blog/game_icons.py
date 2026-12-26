"""The pictures of badges, levels and rewards, as the site draws them.

One more: `node scripts/game-icon.mjs rocket "Ракета"` in frontend/ writes it in game_icons.json,
and frontend/src/lib/game-icons.ts needs the same name.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

from django.utils.html import format_html, mark_safe

FILE = Path(__file__).with_name('game_icons.json')
RARITIES = {'common': '#64748b', 'rare': '#2563eb', 'epic': '#7c3aed', 'seasonal': '#d97706'}


@lru_cache(maxsize=1)
def game_icons():
    """{'rocket': {'label': 'Ракета', 'svg': '<path …/>'}}"""
    return json.loads(FILE.read_text(encoding='utf-8'))


def icon_svg(name, otherwise='award'):
    icons = game_icons()
    return format_html('<svg viewBox="0 0 24 24" aria-hidden="true">{}</svg>', mark_safe(icons.get(name, icons[otherwise])['svg']))  # noqa: S308 - our own file


def safe_color(value, otherwise):
    return value if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value) else otherwise


def badge_art(badge):
    return format_html('<span class="ga is-badge" style="--one:{}">{}</span>', RARITIES.get(badge.rarity, RARITIES['common']), icon_svg(badge.icon))


def reward_art(reward):
    """A small copy of what the site shows for the reward (components/game/CatalogCards.tsx)."""
    config = reward.config or {}
    colors = safe_color(config.get('color'), '#8b5cf6'), safe_color(config.get('secondary_color'), '#22d3ee')
    style = config.get('style') if config.get('style') in ('gradient', 'glow') else 'solid'
    inside = {
        'avatar_frame': 'А', 'user_title': str(config.get('text') or reward.title)[:60], 'special_icon': icon_svg(config.get('icon'), 'sparkles'),
    }.get(reward.kind, format_html('<i></i><i></i><i></i>'))
    return format_html('<span class="ga is-{} is-{}" style="--one:{};--two:{}">{}</span>', reward.kind, style, *colors, inside)
