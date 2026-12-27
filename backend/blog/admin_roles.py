"""Predefined, permission-based roles for the Django administration."""

from dataclasses import dataclass

from django.contrib.auth.models import Group, Permission
from django.db import DEFAULT_DB_ALIAS, transaction


@dataclass(frozen=True)
class AdminRole:
    name: str
    description: str
    permissions: frozenset[str]


def _model_permissions(app_label, model_names, actions=("view", "add", "change", "delete")):
    return {
        f"{app_label}.{action}_{model_name}"
        for model_name in model_names
        for action in actions
    }


AUTHOR_PERMISSIONS = (
    _model_permissions("blog", ("posts",), ("view", "add", "change"))
    | _model_permissions("blog", ("category",), ("view",))
    | _model_permissions(
        "blog",
        ("postimage", "postdocument", "postvideo", "mediaitem"),
        ("view", "add", "change", "delete"),
    )
    | {"blog.view_only_posts"}
)

EDITOR_PERMISSIONS = (
    _model_permissions(
        "blog",
        (
            "posts",
            "category",
            "postimage",
            "postdocument",
            "postvideo",
            "mediaitem",
            "event",
            "scheduleentry",
            "notification",
            "changelog",
            "assistantrule",
        ),
    )
    | _model_permissions("blog", ("scheduleimport",), ("view", "change"))
    | _model_permissions("blog", ("assistantunansweredquestion",), ("view", "change", "delete"))
    | _model_permissions("blog", ("schoolcalendarimport",), ("view", "add", "change"))
    | _model_permissions("blog", ("calendarobservance",))
    | _model_permissions(
        "blog",
        ("termsofservice", "privacypolicy"),
        ("view", "add", "change"),
    )
    | {
        "blog.can_allow_posts",
        "blog.can_edit_users_post",
        "blog.can_view_all_pnp_posts",
    }
)

MODERATOR_PERMISSIONS = (
    _model_permissions("blog", ("comments", "pollanswer", "contactsubmission"), ("view", "delete"))
    | _model_permissions("blog", ("pollquestion",))
    | _model_permissions("blog", ("polldraft",), ("view", "change", "delete"))
    | _model_permissions(
        "blog",
        ("bellsongsuggestion", "memeofweek"),
        ("view", "change", "delete"),
    )
    | _model_permissions("blog", ("memeweekresult",), ("view",))
)

GAMIFICATION_PERMISSIONS = (
    _model_permissions("blog", ("userprofile",), ("view", "change"))
    | _model_permissions("blog", ("gamificationlevel",))
    | _model_permissions(
        "blog",
        (
            "badge",
            "gamificationpointrule",
            "mission",
            "digitalreward",
            "gamesettings",
        ),
        ("view", "add", "change"),
    )
    | _model_permissions(
        "blog",
        (
            "userbadge",
            "pointtransaction",
            "usermissionprogress",
            "missionactivity",
            "gamepuzzle",
            "gamesession",
        ),
        ("view",),
    )
    | _model_permissions(
        "blog", ("userdigitalreward",), ("view", "add", "change")
    )
    | _model_permissions("blog", ("gamificationnotification",), ("view",))
    | _model_permissions("auth", ("user",), ("view",))
)

VALENTINE_PERMISSIONS = (
    _model_permissions("valentine", ("settings",), ("view", "add", "change"))
    | _model_permissions("valentine", ("profile",), ("view", "add", "change"))
    | _model_permissions(
        "valentine",
        ("register",),
        ("view", "change", "delete"),
    )
    | _model_permissions(
        "valentine",
        ("valenitines", "archivedvalentine"),
        ("view", "change"),
    )
    | _model_permissions(
        "valentine", ("valentinecampaign",), ("view", "add", "change")
    )
    | _model_permissions("valentine", ("valentinemoderationevent",), ("view",))
)

VALENTINE_CODE_PERMISSIONS = (
    _model_permissions("valentine", ("profile",), ("view",))
    | {"valentine.view_profile_codes"}
)

SITE_MANAGER_PERMISSIONS = (
    _model_permissions("blog", ("sitesettings",), ("view", "add", "change"))
    | _model_permissions("blog", ("aiprovider", "aimodel"))
    | _model_permissions("blog", ("changelog", "headerlogo", "sitepage"))
    | _model_permissions("blog", ("sitecontent", "mailsettings"), ("view", "change"))
    | _model_permissions("blog", ("formanswer",), ("view", "delete"))
    # Pictures, videos and files for the pages.
    | _model_permissions("blog", ("mediaitem",))
    | _model_permissions("blog", ("postvideo",), ("view", "add"))
    # The films in „Ръководство“.
    | _model_permissions("blog", ("guidevideo",), ("change",))
    | _model_permissions(
        "blog",
        ("privacypolicy", "termsofservice"),
        ("view", "add", "change"),
    )
    | _model_permissions(
        "blog",
        ("consentrecord", "blogloginsession", "pageview"),
        ("view",),
    )
    | _model_permissions("blog", ("pushsubscription",), ("view", "delete"))
    | _model_permissions("admin", ("logentry",), ("view",))
)


ADMIN_ROLES = (
    AdminRole(
        "Автори",
        "Създават и редактират собствените си публикации и прикачени файлове.",
        frozenset(AUTHOR_PERMISSIONS),
    ),
    AdminRole(
        "Редактори",
        "Управляват публикации, календар, програма, официални известия и страници с текстово съдържание.",
        frozenset(EDITOR_PERMISSIONS),
    ),
    AdminRole(
        "Модератори",
        "Обработват коментари, анкети, предложения за песни, мемета и контактни формуляри.",
        frozenset(MODERATOR_PERMISSIONS),
    ),
    AdminRole(
        "Мениджъри на геймификацията",
        "Управляват точки, нива, мисии, значки и дигитални награди.",
        frozenset(GAMIFICATION_PERMISSIONS),
    ),
    AdminRole(
        "Мениджъри на Валентинки",
        "Управляват Valentine профили, кампании, сигнали и архив, без достъп до тайните кодове.",
        frozenset(VALENTINE_PERMISSIONS),
    ),
    AdminRole(
        "Достъп до Valentine кодове",
        "Допълнителна чувствителна роля за преглед, експорт и регенериране на Valentine кодове.",
        frozenset(VALENTINE_CODE_PERMISSIONS),
    ),
    AdminRole(
        "Управление на сайта",
        "Управлява страниците, менютата и текстовете на сайта, настройки, политики, статистика и сесии, без права за роли и потребители.",
        frozenset(SITE_MANAGER_PERMISSIONS),
    ),
)

ADMIN_ROLE_BY_NAME = {role.name: role for role in ADMIN_ROLES}


def sync_admin_roles(*, using=DEFAULT_DB_ALIAS, reset=False):
    """Create the predefined groups and bring them up to date. Returns a short summary.

    A right that was added to a role in this file since the last run is given to the group: a new
    section of the admin reaches the people who should work with it. A right that somebody has
    taken away or added by hand in the admin stays as they left it. ``reset=True`` restores the
    exact predefined set of every standard role.
    """
    from .models import AdminRoleBaseline

    permission_lookup = {
        f"{permission.content_type.app_label}.{permission.codename}": permission
        for permission in Permission.objects.using(using).select_related("content_type")
    }
    result = {"created": 0, "updated": 0, "missing": set(), "added": {}}

    with transaction.atomic(using=using):
        for role in ADMIN_ROLES:
            group, created = Group.objects.using(using).get_or_create(name=role.name)
            result["missing"] |= role.permissions - set(permission_lookup)
            wanted = {name for name in role.permissions if name in permission_lookup}
            before = {
                f"{app_label}.{codename}"
                for app_label, codename in group.permissions.values_list("content_type__app_label", "codename")
            }
            baseline, _ = AdminRoleBaseline.objects.using(using).get_or_create(group=group)
            # What this file gave the last time; the rest of `wanted` is new since then.
            given = set(baseline.permissions)
            after = wanted if created or reset else before | (wanted - given)
            if after != before:
                group.permissions.set([permission_lookup[name] for name in after if name in permission_lookup])
                result["added"][role.name] = sorted(after - before)
            if given != wanted:
                baseline.permissions = sorted(wanted)
                baseline.save(using=using)
            result["created"] += int(created)
            result["updated"] += int(before != after and not created)

    return result


def role_difference(group):
    """(missing, extra) names of rights compared with the standard set, or None for an own role."""
    role = ADMIN_ROLE_BY_NAME.get(group.name)
    if role is None:
        return None
    has = {f"{permission.content_type.app_label}.{permission.codename}" for permission in group.permissions.select_related("content_type")}
    return sorted(role.permissions - has), sorted(has - role.permissions)


def sync_admin_roles_after_migrate(sender, using, **kwargs):
    """Install the role baseline after Django creates model permissions."""

    return sync_admin_roles(using=using)
