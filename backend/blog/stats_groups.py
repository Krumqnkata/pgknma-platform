"""The groups of people the statistics can show on their own, with their names."""

from .stats_insights import source_name
from .visit_places import city_name, country_name, system_name
from .visit_stats import BROWSERS, DEVICES

SHARES = {
    'copy': 'Копирана връзка', 'facebook': 'Facebook', 'viber': 'Viber', 'telegram': 'Telegram', 'whatsapp': 'WhatsApp',
    'other': 'Друго приложение',
}

# What can be clicked to see only these people: the address, its field, the names, the title.
FILTERS = {
    'city': ('Град', city_name), 'country': ('Държава', country_name), 'operator': ('Оператор', str), 'system': ('Система', system_name),
    'device': ('Устройство', lambda key: DEVICES.get(key, 'Друго')), 'browser': ('Браузър', lambda key: BROWSERS.get(key, 'Друг')),
    'source': ('Идват от', source_name),
}
