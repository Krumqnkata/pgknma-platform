"""The shapes of the answers of the API that are not serializers. They become the types of the site (see api_description.py)."""

from types import NoneType, UnionType
from typing import Any, Literal, NotRequired, TypedDict, Union, get_args, get_origin, get_type_hints

from drf_spectacular.utils import extend_schema_field
from rest_framework.serializers import BaseSerializer

from .models import DigitalReward, HeaderLogo
from .site_content import ART
from .site_roles import SiteRole

SHAPES = {}  # name -> JSON schema, for the components of schema.yml
_SIMPLE = {str: 'string', int: 'integer', float: 'number', bool: 'boolean'}


def shape_of(kind):
    """The JSON schema of a type. A TypedDict becomes a component with its own name; a serializer has one already."""
    if kind in _SIMPLE:
        return {'type': _SIMPLE[kind]}
    if kind is Any:
        return {}
    origin, inside = get_origin(kind), get_args(kind)
    if origin is list:
        return {'type': 'array', 'items': shape_of(inside[0])}
    if origin is dict:
        return {'type': 'object', 'additionalProperties': shape_of(inside[1])}
    if origin is Literal:
        return {'type': 'string', 'enum': list(inside)}
    if origin in (Union, UnionType):
        parts = [shape_of(part) for part in inside if part is not NoneType]
        found = parts[0] if len(parts) == 1 else {'oneOf': parts}
        if NoneType not in inside:
            return found
        return {'allOf': [found], 'nullable': True} if '$ref' in found else {**found, 'nullable': True}
    if issubclass(kind, BaseSerializer):
        return {'$ref': f'#/components/schemas/{kind.__name__.removesuffix("Serializer")}'}
    if kind.__name__ not in SHAPES:
        SHAPES[kind.__name__] = {}  # before its fields: a shape may hold itself
        SHAPES[kind.__name__] = {
            'type': 'object', 'properties': {name: shape_of(hint) for name, hint in get_type_hints(kind).items()},
            **({'required': sorted(kind.__required_keys__)} if kind.__required_keys__ else {}),
        }
    return {'$ref': f'#/components/schemas/{kind.__name__}'}


def gives(kind):
    """What a method of a serializer returns: `@gives(list[ShownReward])`."""
    return extend_schema_field(shape_of(kind))


# ---------- Shapes ----------

class Said(TypedDict):
    detail: str


class Returned(TypedDict):
    was_waiting: bool


class Letter(TypedDict):
    status: str
    letter: bool


class DeletionPlan(TypedDict):
    may: bool
    days: int
    needs_password: bool
    goes: dict[str, int]
    stays: dict[str, int]


class DeletionDay(TypedDict):
    delete_on: str | None
    letter: bool


class EmailState(TypedDict):
    email: str
    waits: str
    until: str | None


class LetterResult(TypedDict):
    result: str


class NameFree(TypedDict):
    is_available: bool
    errors: NotRequired[list[str]]


class PasswordRight(TypedDict):
    is_valid: bool
    errors: NotRequired[list[str]]


class Username(TypedDict):
    username: str


class AssistantSource(TypedDict):
    title: str
    url: str


class AssistantReply(TypedDict):
    answer: str
    sources: list[AssistantSource]
    answer_source: Literal['rule', 'ai', 'none']
    conversation_id: NotRequired[int]
    message_id: NotRequired[int]
    ai_session: NotRequired[str]


class AssistantConversationSummary(TypedDict):
    id: int
    title: str
    updated_at: str


class AssistantStoredMessage(TypedDict):
    id: int
    role: Literal['user', 'assistant']
    content: str
    answer_source: Literal['rule', 'ai', 'none', '']
    sources: list[AssistantSource]
    created_at: str


class AssistantConversationDetail(TypedDict):
    id: int
    title: str
    updated_at: str
    messages: list[AssistantStoredMessage]


class VisitToken(TypedDict):
    token: str | None


class CodeChange(TypedDict):
    number: int
    title: str
    translated: bool
    author: str
    at: str
    added: int
    removed: int
    files: int


class CodeLanguage(TypedDict):
    name: str
    share: float


CodeActivity = TypedDict('CodeActivity', {
    'repository': str, 'commits': int, 'merged': int, 'days_of_work': int, 'from': str, 'days': list[int], 'changes': list[CodeChange], 'languages': list[CodeLanguage],
}, total=False)


class ActivityRecorded(TypedDict):
    recorded: bool
    points_awarded: int
    completed_mission_ids: list[int]


class LeaderboardChoice(TypedDict):
    leaderboard_opt_in: bool


class ShownReward(TypedDict):
    key: str
    title: str
    kind: Literal[*DigitalReward.Kind.values]
    config: dict[str, Any]
    unlocked_at: str
    selected: bool


class LeaderboardEntry(TypedDict):
    rank: int
    username: str
    avatar_url: str | None
    points: int
    site_role: SiteRole | None
    equipped_rewards: list[ShownReward]


class LeaderboardSection(TypedDict):
    top: list[LeaderboardEntry]
    current_user: LeaderboardEntry | None


class GamificationLeaderboard(TypedDict):
    weekly: LeaderboardSection
    monthly: LeaderboardSection
    all_time: LeaderboardSection


class NotificationArchived(TypedDict):
    id: int
    is_archived: bool
    archived_at: str | None


class NotificationRead(TypedDict):
    id: int
    read_at: str | None


class NotificationTarget(TypedDict):
    available: bool
    action_url: str
    detail: str


class ArchivedCount(TypedDict):
    archived: int


class ReadCount(TypedDict):
    marked_read: int


class PushConfig(TypedDict):
    enabled: bool
    public_key: str


class PushDevicePreferences(TypedDict):
    general_enabled: bool
    posts_enabled: bool
    events_enabled: bool
    polls_enabled: bool
    memes_enabled: bool
    changelog_enabled: bool


class PushSubscriptionStatus(TypedDict):
    subscribed: bool
    linked_to_account: NotRequired[bool]
    management_token: NotRequired[str]
    preferences: NotRequired[PushDevicePreferences]


class PushRemoved(TypedDict):
    subscribed: bool
    removed: bool


class GlobalSearchResult(TypedDict):
    kind: Literal['page', 'question', 'post', 'event', 'song', 'meme']
    id: int
    title: str
    description: str
    url: str
    image_url: str
    meta: str


class GlobalSearchResponse(TypedDict):
    query: str
    results: list[GlobalSearchResult]
    exact: bool


class SiteContentChanges(TypedDict):
    version: str
    changes: dict[str, dict[str, Any]]
    hidden: NotRequired[list[str]]
    around: NotRequired[list[str]]


class ShownPage(TypedDict):
    id: int
    path: str
    title: str
    label: str
    text: str
    art: Literal[*dict(ART)]
    picture: str
    published: bool
    updated_at: str
    blocks: list[dict[str, Any]]


class FormTaken(TypedDict):
    ok: bool


class PencilSaved(TypedDict):
    value: Any
    version: str
    waiting: NotRequired[bool]


class EarlierText(TypedDict):
    when: str
    who: str
    text: str
    gone: str
    came: str


class SchoolDay(TypedDict):
    date: str
    off: str
    next: str


class ProgramSchedule(TypedDict):
    classes: list[str]
    headers: list[str]
    rows: list[dict[str, str]]
    days: dict[str, SchoolDay]


class HeaderLogoNow(TypedDict):
    image_url: str
    static_image_url: str | None
    greeting: str
    alt: str
    effect: Literal[*HeaderLogo.Effect.values]


class WritingStop(TypedDict):
    until: str
    reason: str


class PostVideo(TypedDict):
    id: int
    title: str
    video_url: str
    poster_url: str | None
    duration: int
    width: int
    height: int


class PostCategory(TypedDict):
    id: int
    full_name: str
    short_name: str


class TeamLink(TypedDict):
    title: str
    url: str


class TeamEditLink(TypedDict):
    label: str
    title: str
    url: str


class PencilRights(TypedDict):
    content: bool
    page: bool
    post: bool
    post_waits: bool


class TeamBar(TypedDict):
    edit: TeamEditLink | None
    statistics: str | None
    pencil: PencilRights
    new: list[TeamLink]
    admin: str


class EventPost(TypedDict):
    id: int
    title: str


class PollResult(TypedDict):
    questionId: int
    selected: str
    correct: str | None
    explanation: str


class MissionRequirement(TypedDict):
    key: str
    label: str
    current: int
    target: int
    complete: bool


class Mission(TypedDict):
    slug: str
    title: str
    description: str
    start_date: str
    end_date: str
    reward_points: int
    requirements: list[MissionRequirement]
    progress_percent: int
    completed_at: str | None
    rewarded_at: str | None
