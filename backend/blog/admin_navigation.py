"""Permission-aware Unfold sidebar navigation."""

from urllib.parse import parse_qsl

from django.apps import apps
from django.contrib import admin


def _permissions(app_label, model_name, actions=("view", "add", "change", "delete")):
    return tuple(f"{app_label}.{action}_{model_name}" for action in actions)


def _item(title, link, icon, *permissions, **extra):
    item = {
        "title": title,
        "link": link,
        "icon": icon,
        "_permissions": tuple(permissions),
    }
    item.update(extra)
    return item



def _can_cleanup(request):
    """„Почистване на записи“ needs settings access plus a delete permission."""
    from .models import SiteSettings

    model_admin = admin.site._registry.get(SiteSettings)
    return model_admin is not None and model_admin._can_cleanup(request)


def _can_open_calendar(request):
    """Posts, events or polls: one of them is enough."""
    from .admin_calendar import can_open

    return can_open(request)


def _model_items(app_label, rows):
    return tuple(
        _item(title, f"/admin/{app_label}/{model}/", icon, *_permissions(app_label, model))
        for title, model, icon in rows
    )


_SITE_TEXTS = _permissions("blog", "sitecontent", ("view", "change"))

# The rail on the left: one icon with a name for every kind of work. Inside an area the
# sections of ADMIN_NAVIGATION with the same key are shown one below the other. An area with
# a "link" opens that page at once; the others open their list next to the rail.
AREAS = (
    {"key": "home", "title": "Начало", "icon": "home", "link": "/admin/"},
    {"key": "write", "title": "Съдържание", "icon": "edit_square"},
    {"key": "site", "title": "Сайт", "icon": "web"},
    {"key": "review", "title": "Преглед", "icon": "fact_check"},
    {"key": "play", "title": "Участие", "icon": "emoji_events"},
    {"key": "chat", "title": "Чат", "icon": "forum", "link": "/admin/team-chat/"},
    {"key": "stats", "title": "Статистика", "icon": "monitoring", "link": "/admin/blog/pageview/"},
    {"key": "people", "title": "Хора", "icon": "group"},
    {"key": "settings", "title": "Настройки", "icon": "settings"},
)

# Every page keeps its old address; only its place in the menu is new.
ADMIN_NAVIGATION = (
    {
        "area": "home",
        "items": (
            _item("Начало", "/admin/", "home"),
            _item("Ръководство", "/admin/help/", "menu_book"),
        ),
    },
    {
        "area": "chat",
        "items": (
            _item(
                "Екипен чат",
                "/admin/team-chat/",
                "forum",
                badge="blog.admin_chat.team_chat_unread_badge",
                badge_style="solid",
                badge_variant="danger",
            ),
        ),
    },
    {
        "area": "stats",
        "items": tuple(
            _item(title, link, icon, *_permissions("blog", "pageview")) for title, link, icon in (
                ("Статистика", "/admin/blog/pageview/", "monitoring"),
                ("На живо", "/admin/blog/pageview/live/", "sensors"),
                ("Пътища и фунии", "/admin/blog/pageview/journeys/", "conversion_path"),
                ("Здраве и скорост", "/admin/blog/pageview/health/", "speed"),
                ("Попитай статистиката", "/admin/blog/pageview/ask/", "auto_awesome"),
                ("Месечен отчет", "/admin/blog/pageview/report/", "summarize"),
            )
        ),
    },
    {
        "area": "write",
        "title": "Съдържание",
        "items": (
            _item("Публикации", "/admin/blog/posts/", "article", *_permissions("blog", "posts"), badge="blog.admin_badges.posts_pending", badge_variant="warning"),
            _item(
                "Календар на съдържанието",
                "/admin/content-calendar/",
                "calendar_view_month",
                _visible=_can_open_calendar,
            ),
            _item("Събития", "/admin/blog/event/", "event", *_permissions("blog", "event")),
            _item("Официални известия", "/admin/blog/notification/", "notifications", *_permissions("blog", "notification")),
            _item("Категории", "/admin/blog/category/", "label", *_permissions("blog", "category")),
        ),
    },
    {
        "area": "write",
        "title": "Медия",
        "items": (
            _item("Медийна библиотека", "/admin/blog/mediaitem/", "perm_media", *_permissions("blog", "mediaitem")),
            _item("Снимки към публикации", "/admin/blog/postimage/", "image", *_permissions("blog", "postimage")),
            _item("Видеа към публикации", "/admin/blog/postvideo/", "movie", *_permissions("blog", "postvideo")),
            _item("Файлове към публикации", "/admin/blog/postdocument/", "book", *_permissions("blog", "postdocument")),
        ),
    },
    {
        "area": "write",
        "title": "Училище",
        "items": (
            _item("Учебна програма", "/admin/blog/scheduleentry/", "calendar_month", *_permissions("blog", "scheduleentry")),
            _item("Ваканции от МОН", "/admin/blog/schoolcalendarimport/", "beach_access", *_permissions("blog", "schoolcalendarimport"), badge="blog.admin_badges.calendar_imports_pending", badge_variant="warning"),
            _item("Отбелязвани дни", "/admin/blog/calendarobservance/", "celebration", *_permissions("blog", "calendarobservance")),
        ),
    },
    {
        "area": "site",
        "title": "Страници и вид",
        "items": (
            _item("Страници", "/admin/blog/sitepage/", "web_stories", *_permissions("blog", "sitepage")),
            _item("Отговори от форми", "/admin/blog/formanswer/", "assignment", *_permissions("blog", "formanswer", ("view", "delete")), badge="blog.admin_badges.form_answers_new", badge_variant="info"),
            _item("Съобщение най-горе", "/admin/blog/sitecontent/notice/", "campaign", *_SITE_TEXTS),
            _item("Начална страница", "/admin/blog/sitecontent/home/", "home", *_SITE_TEXTS),
            _item("Менюта", "/admin/blog/sitecontent/menus/", "menu", *_SITE_TEXTS),
            _item("Празнични логота", "/admin/blog/headerlogo/", "palette", *_permissions("blog", "headerlogo")),
        ),
    },
    {
        "area": "site",
        "title": "Текстове",
        "items": (
            _item("Текстове на сайта", "/admin/blog/sitecontent/", "text_fields", *_SITE_TEXTS),
            _item("Често задавани въпроси", "/admin/blog/sitecontent/faq/", "help", *_SITE_TEXTS),
            _item("Контакти и долна част", "/admin/blog/sitecontent/contact/", "call", *_SITE_TEXTS),
            _item("Заглавия и споделяне", "/admin/blog/sitecontent/pages/", "share", *_SITE_TEXTS),
        ),
    },
    {
        "area": "review",
        "title": "Модерация",
        "items": (
            _item("Коментари", "/admin/blog/comments/", "comment", *_permissions("blog", "comments"), badge="blog.admin_badges.comments_flagged", badge_variant="warning"),
            _item("Предложения за песни", "/admin/blog/bellsongsuggestion/", "music_note", *_permissions("blog", "bellsongsuggestion"), badge="blog.admin_badges.songs_pending", badge_variant="warning"),
            _item("Меме на седмицата", "/admin/blog/memeofweek/", "sentiment_very_satisfied", *_permissions("blog", "memeofweek"), badge="blog.admin_badges.memes_pending", badge_variant="warning"),
            _item("Победители по седмици", "/admin/blog/memeweekresult/", "emoji_events", *_permissions("blog", "memeweekresult")),
            _item(
                "Контактни съобщения",
                "/admin/blog/contactsubmission/",
                "mail",
                *_permissions("blog", "contactsubmission"),
                badge="blog.admin_badges.contact_recent", badge_variant="warning",
            ),
        ),
    },
    {
        "area": "review",
        "title": "ИИ асистент",
        "items": (
            _item("Въпроси без отговор", "/admin/blog/assistantunansweredquestion/", "contact_support", *_permissions("blog", "assistantunansweredquestion"), badge="blog.admin_badges.unanswered_questions", badge_variant="warning"),
            _item("Чернови на правила (ИИ)", "/admin/blog/assistantrule/?review_status__exact=pending", "auto_awesome", *_permissions("blog", "assistantrule"), badge="blog.admin_badges.rule_drafts_pending", badge_variant="warning"),
            _item("Правила на ИИ асистента", "/admin/blog/assistantrule/", "smart_toy", *_permissions("blog", "assistantrule")),
        ),
    },
    {
        "area": "play",
        "title": "Седмична анкета",
        "items": (
            _item("ИИ чернови за анкети", "/admin/blog/polldraft/?status__exact=pending", "auto_awesome", *_permissions("blog", "polldraft"), badge="blog.admin_badges.poll_drafts_pending", badge_variant="warning"),
            _item("Въпроси за анкети", "/admin/blog/pollquestion/", "ballot", *_permissions("blog", "pollquestion")),
            _item("Отговори на анкети", "/admin/blog/pollanswer/", "how_to_vote", *_permissions("blog", "pollanswer")),
        ),
    },
    {
        "area": "play",
        "title": "Геймификация",
        "items": _model_items("blog", (
            ("Мисии", "mission", "flag"),
            ("Значки", "badge", "workspace_premium"),
            ("Дигитални награди", "digitalreward", "redeem"),
            ("Нива", "gamificationlevel", "military_tech"),
            ("Правила за точки", "gamificationpointrule", "rule"),
            ("Настройки на игрите", "gamesettings", "sports_esports"),
            ("Игрови задачи", "gamepuzzle", "extension"),
        )),
    },
    {
        "area": "play",
        "collapsible": True,
        "title": "Геймификация: история",
        "items": _model_items("blog", (
            ("История на точките", "pointtransaction", "stars"),
            ("Получени значки", "userbadge", "emoji_events"),
            ("Прогрес по мисии", "usermissionprogress", "task_alt"),
            ("Активности по мисии", "missionactivity", "timeline"),
            ("Отключени награди", "userdigitalreward", "lock_open"),
            ("Игрови сесии", "gamesession", "history"),
            ("Известия от играта", "gamificationnotification", "notifications_active"),
        )),
    },
    {
        "area": "play",
        "collapsible": True,
        "title": "Валентинки",
        "items": _model_items("valentine", (
            ("Текущи сигнали", "valenitines", "message"),
            ("Потребители", "profile", "person"),
            ("Регистър на вписаните", "register", "privacy_tip"),
            ("Годишни кампании", "valentinecampaign", "calendar_month"),
            ("Архивирани сигнали", "archivedvalentine", "archive"),
            ("Настройки", "settings", "settings"),
        )),
    },
    {
        "area": "people",
        "title": "Потребители и достъп",
        "items": (
            _item("Потребители", "/admin/auth/user/", "person", *_permissions("auth", "user")),
            _item("Роли и права", "/admin/auth/group/", "admin_panel_settings", *_permissions("auth", "group")),
            _item("Профили в сайта", "/admin/blog/userprofile/", "account_circle", *_permissions("blog", "userprofile")),
            _item("Активни сесии", "/admin/blog/blogloginsession/?session_status=active", "devices", *_permissions("blog", "blogloginsession")),
        ),
    },
    {
        "area": "settings",
        "title": "Сайт",
        "items": (
            _item("Настройки на сайта", "/admin/blog/sitesettings/", "settings", *_permissions("blog", "sitesettings")),
            _item("ИИ доставчици и модели", "/admin/blog/aiprovider/", "hub", *_permissions("blog", "aiprovider")),
            _item("Регистър с промени", "/admin/blog/changelog/", "update", *_permissions("blog", "changelog")),
            _item("Push абонаменти", "/admin/blog/pushsubscription/", "notifications_active", *_permissions("blog", "pushsubscription")),
        ),
    },
    {
        "area": "settings",
        "title": "Документи и лични данни",
        "items": (
            _item("Политики за поверителност", "/admin/blog/privacypolicy/", "privacy_tip", *_permissions("blog", "privacypolicy")),
            _item("Условия за ползване", "/admin/blog/termsofservice/", "gavel", *_permissions("blog", "termsofservice")),
            _item("Съгласия за бисквитки", "/admin/blog/consentrecord/", "cookie", *_permissions("blog", "consentrecord")),
        ),
    },
    {
        "area": "settings",
        "title": "Поддръжка",
        "items": (
            _item("Журнал на действията", "/admin/admin/logentry/", "history", *_permissions("admin", "logentry", ("view",))),
            _item(
                "Почистване на записи", "/admin/blog/sitesettings/cleanup/", "delete_sweep",
                *_permissions("blog", "sitesettings", ("change",)), _visible=_can_cleanup,
            ),
            _item("История на почистването", "/admin/blog/personaldatacleanuprun/", "cleaning_services", *_permissions("blog", "personaldatacleanuprun")),
        ),
    },
)

# „+ Ново“ in the menu.
NEW = (
    ("Публикация", "blog", "posts", "article"),
    ("Събитие", "blog", "event", "event"),
    ("Страница", "blog", "sitepage", "web_stories"),
    ("Анкета", "blog", "pollquestion", "ballot"),
    ("Официално известие", "blog", "notification", "notifications"),
    ("Мисия", "blog", "mission", "flag"),
    ("Потребител", "auth", "user", "person_add"),
)


def _registered_model_admin(permissions):
    for permission in permissions:
        try:
            app_label, codename = permission.split(".", 1)
        except ValueError:
            continue
        for action in ("view", "add", "change", "delete"):
            prefix = f"{action}_"
            if not codename.startswith(prefix):
                continue
            try:
                model = apps.get_model(app_label, codename[len(prefix):])
            except LookupError:
                return None
            return admin.site._registry.get(model) if model is not None else None
    return None


def _model_admin_allows_access(request, permissions):
    model_admin = _registered_model_admin(permissions)
    if model_admin is None:
        return True
    if not model_admin.has_module_permission(request):
        return False
    return any(
        (
            model_admin.has_view_permission(request),
            model_admin.has_add_permission(request),
            model_admin.has_change_permission(request),
            model_admin.has_delete_permission(request),
        )
    )


def build_admin_navigation(request):
    """Return only menu entries the current staff user may actually open."""

    user = request.user
    if not user.is_active or not user.is_staff:
        return []

    navigation = []
    for section in ADMIN_NAVIGATION:
        visible_items = []
        for configured_item in section["items"]:
            required = configured_item.get("_permissions", ())
            if required and not user.is_superuser and not any(
                user.has_perm(permission) for permission in required
            ):
                continue
            if required and not _model_admin_allows_access(request, required):
                continue
            # Optional extra check for pages that are not a model list.
            visible = configured_item.get("_visible")
            if visible is not None and not visible(request):
                continue
            visible_items.append(
                {key: value for key, value in configured_item.items() if not key.startswith("_")}
            )

        if not visible_items:
            continue
        visible_section = {key: value for key, value in section.items() if key != "items"}
        visible_section["items"] = visible_items
        navigation.append(visible_section)

    return navigation


def new_links(request):
    """What this person may create, for „+ Ново“."""
    links = []
    for title, app_label, model_name, icon in NEW:
        model_admin = admin.site._registry.get(apps.get_model(app_label, model_name))
        if model_admin is not None and model_admin.has_add_permission(request):
            links.append({"title": title, "icon": icon, "link": f"/admin/{app_label}/{model_name}/add/"})
    return links


def _filters(link):
    return dict(parse_qsl(link.partition("?")[2]))


def build_areas(navigation, params=None):
    """The menu for the template: areas with their sections, from the navigation Unfold has
    prepared (it has set „active“ and the badges). `params` are the filters in the address."""
    params = params or {}
    areas = []
    for area in AREAS:
        sections = [section for section in navigation if section.get("area") == area["key"]]
        items = [item for section in sections for item in section["items"]]
        if not items:
            continue
        areas.append({**area, "sections": sections, "items": items})
    actives = [(item, area) for area in areas for item in area["items"] if item.get("active")]
    if actives:
        # One page is lit. The longest address wins (/cleanup/ is inside the settings, too), then
        # the one whose filter is really on („Чернови на правила“ is a filtered „Правила“).
        def fits(row):
            filters = _filters(row[0]["link"])
            on = all(params.get(key) == value for key, value in filters.items())
            return on, len(row[0]["link"].partition("?")[0]), len(filters)

        chosen, area = max(actives, key=fits)
        for item, _ in actives:
            item["active"] = item is chosen
        area["active"] = True
    elif areas:
        areas[0]["active"] = True
    return areas
