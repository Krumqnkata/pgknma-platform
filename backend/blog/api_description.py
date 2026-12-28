"""What the addresses of the API take and give, for those that do not say it with a serializer.

`manage.py spectacular --file schema.yml` writes schema.yml from here and from the serializers, and the types of the
site are made from it (`npm run types` in frontend/). In the tests every answer is compared with it
(cms/described_answers.py), so it cannot become old without anybody noticing.

A new address: a serializer in the view is enough, or a shape and one line in `_describe()`.
"""

import re
from functools import cache
from typing import Any, Literal, NotRequired, TypedDict

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, PolymorphicProxySerializer, extend_schema, extend_schema_view, inline_serializer
from rest_framework.serializers import BaseSerializer, BooleanField

from . import serializer as serializers
from .api_shapes import SHAPES, shape_of
from .api_shapes import (
    ActivityRecorded, ArchivedCount, AssistantConversationDetail, AssistantConversationSummary, AssistantReply, CodeActivity, DeletionDay, DeletionPlan, EarlierText, EmailState,
    FormTaken, GamificationLeaderboard, GlobalSearchResponse, LeaderboardChoice, Letter, LetterResult, NameFree, NotificationArchived, NotificationRead, NotificationTarget,
    PasswordRight, PencilSaved, ProgramSchedule, PushConfig, PushRemoved, PushSubscriptionStatus, ReadCount, Returned, Said, ShownPage, ShownReward, SiteContentChanges, TeamBar, Username, VisitToken,
)


def describe(endpoints, **kwargs):
    """For SPECTACULAR_SETTINGS, before the addresses are read."""
    _describe()
    return endpoints


_LARGEST = {2 ** bits - 1 for bits in (15, 16, 31, 32, 63, 64)}


def _for_every_database(value):
    """Without the smallest and the largest number: MySQL and SQLite have different ones."""
    if isinstance(value, list):
        return [_for_every_database(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {
        key: _for_every_database(item) for key, item in value.items()
        if not (key == 'maximum' and isinstance(item, int) and item in _LARGEST or key == 'minimum' and isinstance(item, int) and -item - 1 in _LARGEST or key == 'format' and item == 'int64')
    }


def finish(result, generator, request, public):
    """For SPECTACULAR_SETTINGS: the named shapes next to the serializers.

    A serializer always writes all its fields. „Not required“ is only about what is sent to the server.
    """
    schemas = result['components']['schemas']
    for name, schema in schemas.items():
        if schema.get('properties') and not name.endswith('Request') and name not in _MAY_MISS:
            schema['required'] = sorted(schema['properties'])
    if both := schemas.keys() & SHAPES.keys():
        raise ValueError(f'Both a serializer and a shape: {both}. Give the shape another name.')
    result['components']['schemas'] = schemas = dict(sorted({**schemas, **SHAPES}.items()))
    if unknown := set(re.findall(r"#/components/schemas/(\w+)", str(result))) - schemas.keys():
        raise ValueError(f'{unknown}: a shape can hold only a serializer that some address gives by itself. Use inline_serializer.')
    return _for_every_database(result)


_MAY_MISS = set()  # answers of serializers that leave fields out


class SignedIn(TypedDict):
    access: str
    refresh: str
    user: serializers.CurrentUserSerializer
    returned: NotRequired[Returned | None]


class PasswordChanged(TypedDict):
    status: str
    access: str
    refresh: str
    user: serializers.CurrentUserSerializer


class UsernameChanged(TypedDict):
    status: str
    user: serializers.CurrentUserSerializer


class MemeWeek(TypedDict):
    week_start: str
    meme_count: int
    winner: serializers.MemeOfWeekSerializer | None
    winner_votes: int


class MemeWeeks(TypedDict):
    current_week_start: str | None
    voting_ends_at: str | None
    results: list[MemeWeek]
    has_more: bool


class MemeWinner(TypedDict):
    week_start: NotRequired[str]
    winner_votes: NotRequired[int]
    winner: serializers.MemeOfWeekSerializer | None


class Preview(TypedDict):
    kind: Literal['post', 'page']
    expires_at: str
    sent_by: str
    post: NotRequired[serializers.PostSerializer]
    page: NotRequired[ShownPage]
    change: NotRequired[bool]
    approved: NotRequired[bool]
    can_approve: NotRequired[bool]
    version: NotRequired[str]


def _says(answer=None, status=200, body=None, **more):
    if not isinstance(answer, dict):
        plain = answer is not None and isinstance(answer, type) and issubclass(answer, BaseSerializer)
        answer = {status: answer if plain or answer is None else shape_of(answer)}
    return extend_schema(responses=answer, request=body, **more)


def _body(**fields):
    return {'application/json': {'type': 'object', 'properties': {name: shape_of(kind) for name, kind in fields.items()}}}


def _asked(name, about='', required=False):
    return OpenApiParameter(name, OpenApiTypes.STR, OpenApiParameter.QUERY, required=required, description=about)


@cache  # once is enough: it writes on the views themselves
def _describe():
    from . import auth, one_login, site_api, views
    from .ai import views as ai

    def of(view, **methods):
        extend_schema_view(**methods)(view)

    channel = _body(channel=Literal['official', 'updates', 'gamification'])
    calendar = {(200, 'text/calendar'): OpenApiTypes.STR}

    of(ai.AIAssistantView, post=_says(AssistantReply, body=ai.AssistantRequestSerializer))
    of(ai.AssistantConversationListView, get=_says(list[AssistantConversationSummary], operation_id='ai_conversations_list'))
    of(ai.AssistantConversationDetailView, get=_says(AssistantConversationDetail), delete=_says(status=204))
    of(views.SiteActionView, post=_says(status=204, body=serializers.SiteActionSerializer))
    of(views.PageViewCreateView, post=_says(VisitToken, 201, serializers.PageViewCreateSerializer))
    of(views.PageProgressView, post=_says(status=204, body=serializers.PageProgressSerializer))
    of(views.CheckUsernameView, get=_says(NameFree, parameters=[_asked('username', 'Името, което се проверява.', True)]))
    of(one_login.FromAdminView, post=_says(SignedIn))
    of(serializers.MyTokenObtainPairView, post=_says(SignedIn, body=serializers.BlogTokenObtainPairSerializer))
    of(views.PasswordChangeView, **{method: _says(PasswordChanged, body=serializers.PasswordChangeSerializer) for method in ('put', 'patch')})
    of(views.UsernameChangeView, **{method: _says(UsernameChanged, body=serializers.UsernameChangeSerializer) for method in ('put', 'patch')})
    of(auth.GoogleAuthView, post=_says(SignedIn, body=_body(credential=str)))
    of(auth.GoogleLinkView, post=_says(Said, body=_body(credential=str, current_password=str)))
    of(views.LogoutView, post=_says(status=205, body=_body(refresh=str)))
    of(views.AccountDeactivateView, **{method: _says(Letter) for method in ('post', 'put', 'patch')})
    of(views.AccountDeleteView, get=_says(DeletionPlan), post=_says(DeletionDay, body=_body(word=str, current_password=str, google_credential=str)))
    of(views.EmailChangeView, get=_says(EmailState), post=_says(EmailState, body=serializers.EmailChangeSerializer), delete=_says(EmailState))
    of(views.EmailLetterView, post=_says(LetterResult, body=_body(token=str)))
    of(views.AccountReturnView, post=_says(Username, body=_body(token=str)))
    of(views.ValidatePasswordView, post=_says(PasswordRight, body=_body(password=str)))
    of(site_api.CodeActivityView, get=_says(CodeActivity))
    of(views.ContactFormSubmitView, post=_says(Said, 201, serializers.ContactSubmissionSerializer))
    of(views.EventCalendarFileView, get=_says(calendar, operation_id='events_calendar_file'))
    of(views.WholeCalendarView, get=_says(calendar, operation_id='events_calendar_whole'))
    of(views.GamificationActivityView, post=_says(ActivityRecorded, 202, serializers.GamificationActivitySerializer))
    of(views.GamificationLeaderboardView, get=_says(GamificationLeaderboard))
    of(views.LeaderboardPreferenceView, patch=_says(LeaderboardChoice, body=serializers.LeaderboardPreferenceSerializer))
    of(views.DigitalRewardSelectionView, patch=_says(ShownReward, body=serializers.DigitalRewardSelectionSerializer))
    of(views.ProtectedMemeImageView, get=_says({(200, 'image/*'): OpenApiTypes.BINARY}))
    of(views.PostViewSet, list=_says({200: PolymorphicProxySerializer('PostInList', [serializers.PostCardSerializer, serializers.PostSerializer], None)}, parameters=[
        _asked('view', '„cards“ дава леки картички, без текст и документи.'), _asked('search', 'Думи от публикацията.'),
    ]))
    of(views.WeeklyPollViewSet, history=_says({200: inline_serializer('PastPolls', {'results': serializers.PastPollSerializer(many=True), 'has_more': BooleanField()})}, parameters=[_asked('page')]), submit=_says(serializers.UserPollStatusSerializer, 201, serializers.PollAnswerSerializer))
    of(views.MemeOfWeekViewSet, weeks=_says(MemeWeeks, parameters=[_asked('before', 'Само по-стари седмици: ГГГГ-ММ-ДД.')]), winner=_says(MemeWinner))
    of(views.TeamBarView, get=_says(TeamBar, parameters=[_asked('path', 'Отворената страница.')]))
    of(views.MemeVoteView, post=_says(serializers.MemeOfWeekSerializer))
    of(views.BellSongVoteView, post=_says(serializers.BellSongSuggestionSerializer))
    of(views.MyCommentEditView, patch=_says(serializers.CommentSerializer, body=_body(content=str)))
    of(views.AddCommentAPIView, post=_says(serializers.CommentSerializer, 201, serializers.CommentSerializer))
    of(views.NotificationArchiveView, post=_says(NotificationArchived), delete=_says(NotificationArchived))
    of(views.NotificationReadView, post=_says(NotificationRead))
    of(views.NotificationTargetView, get=_says({200: shape_of(NotificationTarget), 410: shape_of(NotificationTarget)}))
    of(views.NotificationArchiveReadView, post=_says(ArchivedCount, body=channel))
    of(views.NotificationReadAllView, post=_says(ReadCount, body=channel))
    of(views.NotificationPreferenceView, get=_says(serializers.NotificationPreferenceSerializer), patch=_says(serializers.NotificationPreferenceSerializer, body=serializers.NotificationPreferenceSerializer))
    of(site_api.SitePageView, get=_says(ShownPage))
    of(site_api.SiteFormView, post=_says(FormTaken, 201, _body(answers=dict[str, Any], website=str)))
    of(site_api.PencilView, get=_says(list[EarlierText], parameters=[_asked('target', required=True), _asked('path', required=True)]),
       post=_says(PencilSaved, body=_body(target=str, path=list[Any], before=Any, value=Any)))
    of(site_api.SiteContentView, get=_says(SiteContentChanges))
    of(site_api.PreviewView, get=_says(Preview), post=_says(Preview, body=_body(version=str)))
    of(views.ProgramScheduleView, get=_says(ProgramSchedule))
    of(views.PushConfigView, get=_says(PushConfig))
    of(views.PushSubscriptionView, get=_says(PushSubscriptionStatus, parameters=[_asked('endpoint')]), post=_says({200: shape_of(PushSubscriptionStatus), 201: shape_of(PushSubscriptionStatus)}, body=serializers.PushSubscriptionSerializer), delete=_says(PushRemoved, body=_body(endpoint=str)))
    of(views.GlobalSearchView, get=_says(GlobalSearchResponse, parameters=[_asked('q', 'Думите, които се търсят.', True)]))
