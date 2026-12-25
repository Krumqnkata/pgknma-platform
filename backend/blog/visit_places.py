"""Where a visit comes from on the map, with what system and through which operator.

Cloudflare tells the country and the city („Add visitor location headers“). The operator comes
from the local MaxMind file. Only these names are kept, never the address they came from.
"""

import re

from .network import get_client_ip
from .network_operator import lookup_network_operator

# Fewer people than this on every single day could be one student: shown as „Други“.
SMALL_GROUP = 5

# name from Cloudflare: (name here, longitude, latitude)
CITIES = {
    'Sofia': ('София', 23.32, 42.70), 'Plovdiv': ('Пловдив', 24.75, 42.15), 'Varna': ('Варна', 27.91, 43.21),
    'Burgas': ('Бургас', 27.47, 42.50), 'Ruse': ('Русе', 25.97, 43.85), 'Stara Zagora': ('Стара Загора', 25.63, 42.43),
    'Pleven': ('Плевен', 24.62, 43.41), 'Sliven': ('Сливен', 26.32, 42.68), 'Dobrich': ('Добрич', 27.83, 43.57),
    'Shumen': ('Шумен', 26.92, 43.27), 'Pernik': ('Перник', 23.04, 42.60), 'Haskovo': ('Хасково', 25.55, 41.93),
    'Yambol': ('Ямбол', 26.50, 42.48), 'Pazardzhik': ('Пазарджик', 24.33, 42.19), 'Blagoevgrad': ('Благоевград', 23.10, 42.02),
    'Veliko Tarnovo': ('Велико Търново', 25.62, 43.08), 'Vratsa': ('Враца', 23.55, 43.21), 'Gabrovo': ('Габрово', 25.32, 42.87),
    'Vidin': ('Видин', 22.87, 43.99), 'Kazanlak': ('Казанлък', 25.40, 42.62), 'Kardzhali': ('Кърджали', 25.37, 41.65),
    'Kyustendil': ('Кюстендил', 22.69, 42.28), 'Montana': ('Монтана', 23.23, 43.41), 'Targovishte': ('Търговище', 26.57, 43.25),
    'Lovech': ('Ловеч', 24.72, 43.13), 'Silistra': ('Силистра', 27.26, 44.12), 'Razgrad': ('Разград', 26.52, 43.53),
    'Smolyan': ('Смолян', 24.70, 41.58), 'Dimitrovgrad': ('Димитровград', 25.60, 42.06), 'Asenovgrad': ('Асеновград', 24.87, 42.01),
    'Nova Zagora': ('Нова Загора', 26.01, 42.49), 'Radnevo': ('Раднево', 25.93, 42.30), 'Chirpan': ('Чирпан', 25.33, 42.20),
    'Galabovo': ('Гълъбово', 25.86, 42.14), 'Pavel Banya': ('Павел баня', 25.21, 42.60), 'Maglizh': ('Мъглиж', 25.55, 42.60),
    'Gurkovo': ('Гурково', 25.80, 42.66), 'Nikolaevo': ('Николаево', 25.80, 42.63), 'Opan': ('Опан', 25.70, 42.22),
    'Karlovo': ('Карлово', 24.81, 42.64), 'Sevlievo': ('Севлиево', 25.10, 43.03), 'Gorna Oryahovitsa': ('Горна Оряховица', 25.70, 43.13),
    'Svilengrad': ('Свиленград', 26.20, 41.77), 'Petrich': ('Петрич', 23.21, 41.40), 'Sandanski': ('Сандански', 23.28, 41.57),
    'Samokov': ('Самоков', 23.55, 42.34), 'Botevgrad': ('Ботевград', 23.79, 42.91), 'Lom': ('Лом', 23.24, 43.82),
    'Svishtov': ('Свищов', 25.35, 43.62), 'Karnobat': ('Карнобат', 26.98, 42.65), 'Nesebar': ('Несебър', 27.73, 42.66),
    'Velingrad': ('Велинград', 23.99, 42.03), 'Troyan': ('Троян', 24.71, 42.89), 'Panagyurishte': ('Панагюрище', 24.18, 42.50),
}
# The places abroad where graduates and tourists usually are; the others stay as Cloudflare writes them.
_ABROAD = {
    'Berlin': 'Берлин', 'Munich': 'Мюнхен', 'Frankfurt am Main': 'Франкфурт', 'Hamburg': 'Хамбург', 'London': 'Лондон', 'Manchester': 'Манчестър',
    'Amsterdam': 'Амстердам', 'Vienna': 'Виена', 'Paris': 'Париж', 'Madrid': 'Мадрид', 'Barcelona': 'Барселона', 'Rome': 'Рим', 'Milan': 'Милано',
    'Athens': 'Атина', 'Thessaloniki': 'Солун', 'Istanbul': 'Истанбул', 'Bucharest': 'Букурещ', 'Belgrade': 'Белград', 'Skopje': 'Скопие',
    'Prague': 'Прага', 'Brussels': 'Брюксел', 'Zurich': 'Цюрих', 'Copenhagen': 'Копенхаген', 'Stockholm': 'Стокхолм', 'Dublin': 'Дъблин',
}
# Other spellings of the same places.
_SPELLINGS = {'Kazanluk': 'Kazanlak', 'Bourgas': 'Burgas', 'Rousse': 'Ruse', 'Veliko Turnovo': 'Veliko Tarnovo', 'Kurdzhali': 'Kardzhali', 'Turgovishte': 'Targovishte', 'Gulubovo': 'Galabovo'}

COUNTRIES = {
    'BG': 'България', 'DE': 'Германия', 'GB': 'Великобритания', 'US': 'САЩ', 'TR': 'Турция', 'GR': 'Гърция', 'RO': 'Румъния',
    'RS': 'Сърбия', 'MK': 'Северна Македония', 'ES': 'Испания', 'IT': 'Италия', 'FR': 'Франция', 'NL': 'Нидерландия',
    'BE': 'Белгия', 'AT': 'Австрия', 'CH': 'Швейцария', 'CZ': 'Чехия', 'PL': 'Полша', 'SK': 'Словакия', 'HU': 'Унгария',
    'HR': 'Хърватия', 'SI': 'Словения', 'BA': 'Босна и Херцеговина', 'AL': 'Албания', 'CY': 'Кипър', 'IE': 'Ирландия',
    'PT': 'Португалия', 'DK': 'Дания', 'SE': 'Швеция', 'NO': 'Норвегия', 'FI': 'Финландия', 'EE': 'Естония', 'LV': 'Латвия',
    'LT': 'Литва', 'UA': 'Украйна', 'MD': 'Молдова', 'RU': 'Русия', 'GE': 'Грузия', 'IL': 'Израел', 'AE': 'ОАЕ', 'EG': 'Египет',
    'CA': 'Канада', 'MX': 'Мексико', 'BR': 'Бразилия', 'AR': 'Аржентина', 'AU': 'Австралия', 'NZ': 'Нова Зеландия', 'IN': 'Индия',
    'CN': 'Китай', 'JP': 'Япония', 'KR': 'Южна Корея', 'SG': 'Сингапур', 'VN': 'Виетнам', 'ZA': 'ЮАР',
}

SYSTEMS = {
    'android': 'Android', 'ios': 'iPhone (iOS)', 'ipados': 'iPad', 'windows': 'Windows', 'macos': 'Mac', 'linux': 'Linux',
    'chromeos': 'Chromebook', 'other': 'Друга',
}
_SYSTEMS = (
    ('ipados', r'iPad'), ('ios', r'iPhone|iPod'), ('android', r'Android'), ('chromeos', r'CrOS'), ('windows', r'Windows'),
    ('macos', r'Macintosh|Mac OS X'), ('linux', r'Linux|X11'),
)

# The names of the companies are long and change; people know the brand.
_OPERATORS = (
    ('A1', r'\bA1 Bulgaria|Mobiltel|\bA1\b'), ('Vivacom', r'Vivacom|Bulgarian Telecommunications|\bBTC\b'), ('Yettel', r'Yettel|Telenor Bulgaria|Cosmo Bulgaria'),
    ('Булсатком', r'Bulsatcom'), ('Училищна мрежа', r'Ministry of Education|Bulgarian Research and Education|\bBREN\b'),
    ('VPN или iCloud Private Relay', r'Cloudflare|Akamai|Fastly|iCloud|NordVPN|M247|Datacamp|Mullvad|Proton'),
)


def place_of(request):
    """(country code, city) from Cloudflare's headers; empty when they are switched off."""
    country = request.META.get('HTTP_CF_IPCOUNTRY', '').strip().upper()
    if not re.fullmatch(r'[A-Z]{2}', country) or country == 'XX':
        country = ''
    raw = request.META.get('HTTP_CF_IPCITY', '').strip()
    try:
        raw = raw.encode('latin-1').decode('utf-8')  # WSGI gives the bytes of a header as latin-1
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    city = _SPELLINGS.get(raw, raw)
    if not re.fullmatch(r"[\w .'’()-]{2,60}", city):
        city = ''
    return country, city


def system_of(user_agent):
    return next((key for key, pattern in _SYSTEMS if re.search(pattern, user_agent)), 'other')


def operator_of(request):
    name, _ = lookup_network_operator(get_client_ip(request))
    if not name:
        return ''
    return next((brand for brand, pattern in _OPERATORS if re.search(pattern, name, re.I)), name[:40])


def city_name(key):
    return CITIES[key][0] if key in CITIES else _ABROAD.get(key, key)


def country_name(key):
    return COUNTRIES.get(key, key)


def system_name(key):
    return SYSTEMS.get(key, 'Друга')

