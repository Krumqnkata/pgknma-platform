from django.urls import path, include
from django.contrib.auth.decorators import user_passes_test
from rest_framework.routers import DefaultRouter
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from . import views as blog_views
from blog.ai.views import AIAssistantView, AssistantConversationDetailView, AssistantConversationListView
from blog.auth import GoogleAuthView, GoogleLinkView
from blog.gamification.catalog import GamificationCatalogView
from blog.games.views import GameActionView, GameCatalogView, GameSessionView, GameStartView
from blog.one_login import FromAdminView
from blog.site_api import CodeActivityView, PencilView, PreviewView, SiteContentView, SiteFormView, SitePageView
from blog.site_shell import csp_report

# Основен рутер за ViewSet-ове
router = DefaultRouter()
router.register('posts', blog_views.PostViewSet, basename='posts')
router.register('poll', blog_views.WeeklyPollViewSet, basename='poll')
router.register('memes', blog_views.MemeOfWeekViewSet, basename='memes')

# The schema itself is protected too, so no API map is exposed to staff users.
superuser_required = user_passes_test(
    lambda user: user.is_active and user.is_superuser,
    login_url='/admin/login/',
)

# URL пътища
urlpatterns = [
    path('games/', GameCatalogView.as_view(), name='game-catalog'),
    path('games/sessions/', GameStartView.as_view(), name='game-start'),
    path('games/sessions/<uuid:session_id>/', GameSessionView.as_view(), name='game-session'),
    path('games/sessions/<uuid:session_id>/actions/', GameActionView.as_view(), name='game-action'),
    # OpenAPI documentation: accessible only to active superusers.
    path(
        'schema/',
        superuser_required(SpectacularAPIView.as_view()),
        name='openapi-schema',
    ),
    path(
        'docs/',
        superuser_required(SpectacularSwaggerView.as_view(url_name='openapi-schema')),
        name='swagger-ui',
    ),
    path(
        'redoc/',
        superuser_required(SpectacularRedocView.as_view(url_name='openapi-schema')),
        name='redoc',
    ),

    # Meme binaries are authorization-aware and must not use MEDIA_URL.
    path(
        'memes/<int:pk>/image/',
        blog_views.ProtectedMemeImageView.as_view(),
        name='meme-image',
    ),

    # Включване на рутера
    path('', include(router.urls)),

    # google_auth
    path('auth/google/', GoogleAuthView.as_view(), name='google-auth'),
    path('auth/google/link/', GoogleLinkView.as_view(), name='google-link'),

    # Пътища за коментари
    path('posts/<int:post_pk>/comments/', blog_views.CommentList.as_view(), name='comment-list'),
    path('posts/<int:post_pk>/comments/add/', blog_views.AddCommentAPIView.as_view(), name='add-comment'),

    # Път за регистрация
    path('auth/register/', blog_views.RegisterView.as_view(), name='register'),
    path(
        'auth/verify-email/',
        blog_views.EmailVerificationConfirmView.as_view(),
        name='email-verification-confirm',
    ),
    path(
        'auth/verify-email/resend/',
        blog_views.EmailVerificationResendView.as_view(),
        name='email-verification-resend',
    ),
    path('auth/check-username/', blog_views.CheckUsernameView.as_view(), name='check-username'),
    path('auth/validate-password/', blog_views.ValidatePasswordView.as_view(), name='validate-password'),
    path('auth/profile/change-password/', blog_views.PasswordChangeView.as_view(), name='password-change'),
    path('auth/profile/change-username/', blog_views.UsernameChangeView.as_view(), name='username-change'),
    path('auth/profile/deactivate/', blog_views.AccountDeactivateView.as_view(), name='account-deactivate'),
    path('auth/profile/delete/', blog_views.AccountDeleteView.as_view(), name='account-delete'),
    path('auth/profile/email/', blog_views.EmailChangeView.as_view(), name='email-change'),
    path('auth/profile/email/letter/', blog_views.EmailLetterView.as_view(), name='email-letter'),
    path('auth/profile/return/', blog_views.AccountReturnView.as_view(), name='account-return'),
    path('auth/logout/', blog_views.LogoutView.as_view(), name='logout'),
    path(
        'profile/',
        blog_views.CurrentProfileView.as_view(),
        name='profile-current',
    ),
    path(
        'profile/public-settings/',
        blog_views.PublicProfileSettingsView.as_view(),
        name='profile-public-settings',
    ),
    path(
        'users/<str:username>/profile/',
        blog_views.PublicUserProfileView.as_view(),
        name='public-user-profile',
    ),
    path(
        'gamification/catalog/',
        GamificationCatalogView.as_view(),
        name='gamification-catalog',
    ),
    path(
        'gamification/profile/',
        blog_views.GamificationProfileView.as_view(),
        name='gamification-profile',
    ),
    path(
        'gamification/transactions/',
        blog_views.PointTransactionListView.as_view(),
        name='gamification-transactions',
    ),
    path(
        'gamification/activity/',
        blog_views.GamificationActivityView.as_view(),
        name='gamification-activity',
    ),
    path(
        'gamification/rewards/<slug:reward_key>/select/',
        blog_views.DigitalRewardSelectionView.as_view(),
        name='gamification-reward-select',
    ),
    path(
        'gamification/preferences/',
        blog_views.LeaderboardPreferenceView.as_view(),
        name='gamification-preferences',
    ),
    path(
        'gamification/leaderboard/',
        blog_views.GamificationLeaderboardView.as_view(),
        name='gamification-leaderboard',
    ),
    path(
        'profile/avatar/',
        blog_views.ProfileAvatarView.as_view(),
        name='profile-avatar',
    ),
    path(
        'profile/sessions/',
        blog_views.BlogSessionListView.as_view(),
        name='profile-sessions',
    ),
    path(
        'profile/sessions/<uuid:session_id>/revoke/',
        blog_views.BlogSessionRevokeView.as_view(),
        name='profile-session-revoke',
    ),
    path(
        'profile/sessions/revoke-others/',
        blog_views.BlogSessionRevokeOthersView.as_view(),
        name='profile-sessions-revoke-others',
    ),
    path(
        'profile/export/',
        blog_views.PersonalDataExportView.as_view(),
        name='profile-personal-data-export',
    ),


    # Пътища за съдържание на потребителя
    path('my-content/songs/', blog_views.MySongSuggestionsView.as_view(), name='my-songs'),
    path('my-content/songs/<int:pk>/delete/', blog_views.MySongSuggestionDeleteView.as_view(), name='delete-my-song'),
    path('my-content/memes/', blog_views.MyMemesView.as_view(), name='my-memes'),
    path('my-content/memes/<int:pk>/delete/', blog_views.MyMemeDeleteView.as_view(), name='delete-my-meme'),
    path('my-content/comments/', blog_views.MyCommentsView.as_view(), name='my-comments'),
    path('my-content/comments/<int:pk>/', blog_views.MyCommentEditView.as_view(), name='edit-my-comment'),
    path('my-content/comments/<int:pk>/delete/', blog_views.MyCommentDeleteView.as_view(), name='delete-my-comment'),

    # Път за контактен формуляр
    path('contact/', blog_views.ContactFormSubmitView.as_view(), name='contact-submit'),

    # Път за известия
    path('notifications/', blog_views.NotificationListView.as_view(), name='notification-list'),
    path(
        'notifications/<int:pk>/target/',
        blog_views.NotificationTargetView.as_view(),
        name='notification-target',
    ),
    path(
        'notifications/<int:pk>/read/',
        blog_views.NotificationReadView.as_view(),
        name='notification-read',
    ),
    path(
        'notifications/read-all/',
        blog_views.NotificationReadAllView.as_view(),
        name='notification-read-all',
    ),
    path(
        'notifications/<int:pk>/archive/',
        blog_views.NotificationArchiveView.as_view(),
        name='notification-archive',
    ),
    path(
        'notifications/archive-read/',
        blog_views.NotificationArchiveReadView.as_view(),
        name='notification-archive-read',
    ),
    path(
        'notifications/preferences/',
        blog_views.NotificationPreferenceView.as_view(),
        name='notification-preferences',
    ),
    path('push/config/', blog_views.PushConfigView.as_view(), name='push-config'),
    path(
        'push/subscription/',
        blog_views.PushSubscriptionView.as_view(),
        name='push-subscription',
    ),

    # Общо търсене в публичните публикации, събития, песни и мемета.
    path('search/', blog_views.GlobalSearchView.as_view(), name='global-search'),

    # ИИ асистент: отговаря само от съдържанието на сайта, въпросите не се пазят.
    path('ai/assistant/', AIAssistantView.as_view(), name='ai-assistant'),
    path('ai/conversations/', AssistantConversationListView.as_view(), name='ai-conversations'),
    path('ai/conversations/<int:pk>/', AssistantConversationDetailView.as_view(), name='ai-conversation'),

    # Анонимна статистика за прегледи (не се съхранява IP адрес).
    path(
        'analytics/page-view/',
        blog_views.PageViewCreateView.as_view(),
        name='analytics-page-view',
    ),
    path('analytics/progress/', blog_views.PageProgressView.as_view(), name='analytics-progress'),
    path('analytics/action/', blog_views.SiteActionView.as_view(), name='analytics-action'),
    path('team-bar/', blog_views.TeamBarView.as_view(), name='team-bar'),

    # The texts and pages from the admin („Сайт“)
    path('site-content/', SiteContentView.as_view(), name='site-content'),
    path('code-activity/', CodeActivityView.as_view(), name='code-activity'),
    path('pages/<slug:slug>/', SitePageView.as_view(), name='site-page'),
    path('preview/<str:key>/', PreviewView.as_view(), name='preview'),
    path('pages/<slug:slug>/form/<slug:key>/', SiteFormView.as_view(), name='site-form'),
    path('pencil/', PencilView.as_view(), name='pencil'),
    path('csp-report/', csp_report, name='csp-report'),
    path('auth/from-admin/', FromAdminView.as_view(), name='auth-from-admin'),

    # Път за събития
    path('events/', blog_views.EventListView.as_view(), name='event-list'),
    path('events/<int:pk>/calendar.ics', blog_views.EventCalendarFileView.as_view(), name='event-calendar-file'),
    path('events/calendar.ics', blog_views.WholeCalendarView.as_view(), name='whole-calendar'),

    # Учебна програма, поддържана чрез CSV импорт в админ панела
    path('program/', blog_views.ProgramScheduleView.as_view(), name='program-schedule'),

    # Път за дневник на промените
    path('changelog/', blog_views.ChangelogListView.as_view(), name='changelog-list'),

    # Път за Условия за ползване
    path('terms-of-service/', blog_views.TermsOfServiceView.as_view(), name='terms-of-service'),

    # Път за Политика за поверителност
    path('privacy-policy/', blog_views.PrivacyPolicyView.as_view(), name='privacy-policy'),

    # Път за записване на съгласие за бисквитки
    path('consent/', blog_views.ConsentRecordCreateView.as_view(), name='record-consent'),

    # Път за статус на сайта (режим поддръжка)
    path('site-status/', blog_views.SiteStatusView.as_view(), name='site-status'),

    # Път за предложения за песни за звънец
    path('bell-song-suggestions/submit/', blog_views.BellSongSuggestionCreateAPIView.as_view(), name='bell-song-submit'),

    # Bell song voting system URLs
    path('approved-songs/', blog_views.ApprovedBellSongListView.as_view(), name='approved-songs-list'),
    path('songs/<int:pk>/vote/', blog_views.BellSongVoteView.as_view(), name='song-vote'),

    # Meme voting system URL
    path('memes/<int:pk>/vote/', blog_views.MemeVoteView.as_view(), name='meme-vote'),

]
