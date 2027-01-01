from rest_framework import serializers
from .models import GoogleIdentity, Posts, UserProfile, Comments, PollQuestion, PollAnswer, PollOption, ContactSubmission, Notification, \
    Event, TermsOfService, PostImage, BellSongSuggestion, PrivacyPolicy, MemeOfWeek, ConsentRecord, SiteSettings, PostDocument, Changelog, ScheduleEntry, \
    validate_meme_image_size, BlogLoginSession, Badge, DigitalReward, GamificationLevel, PointTransaction, UserDigitalReward, \
    NotificationPreference, PushSubscription, SiteAction, meme_week_start
from .avatars import AVATAR_PRESET_IDS, validate_avatar_upload_size
from .header_logos import current_header_logo
from django.conf import settings
from django.contrib.auth.models import User, update_last_login
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django import forms
from django.core.validators import FileExtensionValidator
import re
from datetime import datetime
from typing import Literal, get_args
from urllib.parse import parse_qs, urlsplit
from django.utils.html import escape
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenObtainSerializer,
)
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework.response import Response
from rest_framework import status
from drf_spectacular.utils import extend_schema_field
from .api_shapes import EventPost, HeaderLogoNow, Mission, PollResult, PostCategory, PostVideo, SchoolDay, ShownReward, WritingStop, gives
from .network import get_client_ip
from . import site_content, turnstile
from .one_login import open_admin
from .school_day import school_day
from .session_auth import issue_session_tokens
from .site_roles import SiteRole, get_site_role
from .turnstile import ask_turnstile
from . import accounts
from .accounts import seen, writing_stop
from .usernames import is_taken, refusal
from .visit_stats import counted_path
from .notification_retention import notification_is_expired
from .push_endpoints import UnsafePushEndpoint, validate_web_push_endpoint


def _user_profile(user):
    if not user:
        return None
    try:
        return user.userprofile
    except UserProfile.DoesNotExist:
        return None


class HiddenPersonMixin(serializers.Serializer):
    """The name is empty for a deleted account and for one that its owner has stopped; this tells them apart."""

    user_hidden = serializers.SerializerMethodField()

    def get_user_hidden(self, obj) -> bool:
        return obj.user is not None and seen(obj.user) is None


def _seen_name(user):
    user = seen(user)
    return user.username if user else None


def _user_avatar_url(user):
    profile = _user_profile(seen(user))
    return profile.avatar_url if profile else None


def _digital_reward_payload(row):
    return {
        'key': row.reward.key,
        'title': row.reward.title,
        'kind': row.reward.kind,
        'config': row.reward.config,
        'unlocked_at': row.unlocked_at,
        'selected': row.selected,
    }


def _user_equipped_rewards(user):
    if not user:
        return []
    prefetched_rewards = getattr(user, 'prefetched_equipped_rewards', None)
    if prefetched_rewards is not None:
        return [_digital_reward_payload(row) for row in prefetched_rewards]
    return [
        _digital_reward_payload(row)
        for row in UserDigitalReward.objects.filter(
            user=user,
            selected=True,
            reward__active=True,
        ).select_related('reward')
    ]


class CurrentUserSerializer(serializers.ModelSerializer):
    has_password = serializers.SerializerMethodField()
    has_google = serializers.SerializerMethodField(help_text='Свързан ли е Google акаунт.')
    avatar_url = serializers.SerializerMethodField()
    avatar_source = serializers.SerializerMethodField()
    avatar_preset = serializers.SerializerMethodField()
    email_verified = serializers.SerializerMethodField()
    site_role = serializers.SerializerMethodField()
    can_access_admin = serializers.SerializerMethodField()
    equipped_rewards = serializers.SerializerMethodField()
    writing_stopped = serializers.SerializerMethodField(help_text='Докога и защо човекът не може да пише; null, когато може.')

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'has_password',
            'has_google',
            'writing_stopped',
            'avatar_url',
            'avatar_source',
            'avatar_preset',
            'email_verified',
            'site_role',
            'can_access_admin',
            'equipped_rewards',
        )
        read_only_fields = fields

    def get_has_password(self, obj) -> bool:
        return obj.has_usable_password()

    def get_has_google(self, obj) -> bool:
        return GoogleIdentity.objects.filter(user=obj).exists()

    @gives(WritingStop | None)
    def get_writing_stopped(self, obj):
        return writing_stop(obj)

    def get_avatar_url(self, obj) -> str | None:
        return _user_avatar_url(obj)

    def get_avatar_source(self, obj) -> Literal[*UserProfile.AvatarSource.values]:
        profile = _user_profile(obj)
        return (
            profile.avatar_source
            if profile
            else UserProfile.AvatarSource.INITIALS
        )

    def get_avatar_preset(self, obj) -> str:
        profile = _user_profile(obj)
        return profile.avatar_preset if profile else ''

    def get_email_verified(self, obj) -> bool:
        profile = _user_profile(obj)
        return profile.email_verified if profile else True

    def get_site_role(self, obj) -> SiteRole | None:
        return get_site_role(obj)

    def get_can_access_admin(self, obj) -> bool:
        return bool(obj.is_active and obj.is_staff)

    @gives(list[ShownReward])
    def get_equipped_rewards(self, obj):
        return _user_equipped_rewards(obj)


class ProfileAvatarUpdateSerializer(serializers.Serializer):
    avatar = serializers.ImageField(
        required=False,
        validators=[validate_avatar_upload_size],
    )
    preset_id = serializers.ChoiceField(
        required=False,
        choices=sorted(AVATAR_PRESET_IDS),
    )

    def validate(self, attrs):
        supplied = [key for key in ('avatar', 'preset_id') if key in attrs]
        if len(supplied) != 1:
            raise serializers.ValidationError(
                'Изберете или своя снимка, или един от готовите аватари.'
            )
        return attrs


class AvatarPresetSerializer(serializers.Serializer):
    id = serializers.CharField()
    label = serializers.CharField()
    url = serializers.CharField()


class AvatarOptionsSerializer(serializers.Serializer):
    max_upload_bytes = serializers.IntegerField()
    output_size = serializers.IntegerField()
    allowed_mime_types = serializers.ListField(
        child=serializers.CharField(),
    )
    presets = AvatarPresetSerializer(many=True)


class PublicProfileSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = (
            'bio',
            'public_profile_enabled',
            'show_email_on_profile',
            'show_comments_on_profile',
        )

    def validate_bio(self, value):
        return value.strip()


class CurrentProfileResponseSerializer(serializers.Serializer):
    user = CurrentUserSerializer()
    avatar_options = AvatarOptionsSerializer()
    public_profile = PublicProfileSettingsSerializer()


class AvatarUpdateResponseSerializer(serializers.Serializer):
    user = CurrentUserSerializer()

class PostImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    display_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()

    class Meta:
        model = PostImage
        fields = (
            'id',
            'image_url',
            'display_url',
            'thumbnail_url',
            'title',
            'alt_text',
            'position',
            'is_featured',
            'focus_x',
            'focus_y',
        )

    # Only pictures that have a file come here (PostSerializer._photos).
    def get_image_url(self, obj) -> str:
        return obj.image.url

    def get_display_url(self, obj) -> str:
        return obj.display_image.url if obj.display_image else self.get_image_url(obj)

    def get_thumbnail_url(self, obj) -> str:
        return obj.thumbnail_image.url if obj.thumbnail_image else self.get_image_url(obj)

class PostDocumentSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()
    file_name = serializers.SerializerMethodField()

    class Meta:
        model = PostDocument
        fields = ['id', 'file_name', 'file_url', 'uploaded_at']

    # A document without its file is not shown (PostSerializer.get_documents).
    def get_file_url(self, obj) -> str:
        return obj.file.url

    def get_file_name(self, obj) -> str:
        return obj.file.name.split('/')[-1]

class PostSerializer(serializers.ModelSerializer):
    author_username = serializers.SerializerMethodField()
    author_avatar_url = serializers.SerializerMethodField()
    author_site_role = serializers.SerializerMethodField()
    author_equipped_rewards = serializers.SerializerMethodField()
    category_name = serializers.SerializerMethodField()
    categories = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    gallery = serializers.SerializerMethodField()
    documents = serializers.SerializerMethodField()
    videos = serializers.SerializerMethodField()
    banner = serializers.SerializerMethodField()
    views_this_month = serializers.SerializerMethodField()
    ai_summary = serializers.SerializerMethodField()

    class Meta:
        model = Posts
        fields = (
            'id',
            'category_name',
            'categories',
            'author',
            'author_username',
            'author_avatar_url',
            'author_site_role',
            'author_equipped_rewards',
            'title',
            'banner',
            'hook',
            'content',
            'created_at',
            'published_at',
            'published',
            'allowed',
            'images',
            'gallery',
            'documents',
            'videos',
            'views_this_month',
            'ai_summary',
        )

    @gives(list[PostVideo])
    def get_videos(self, obj):
        """Only videos that are ready to play."""
        return [
            {
                'id': video.pk,
                'title': video.title,
                'video_url': video.video.url,
                'poster_url': video.poster.url if video.poster else None,
                'duration': video.duration,
                'width': video.width,
                'height': video.height,
            }
            for video in obj.videos.all() if video.status == video.Status.READY and video.video and not video.waiting
        ]

    def get_ai_summary(self, obj) -> str:
        # The context dict is shared by every item of a list, so the switch is
        # read from the database once per response, not once per post.
        enabled = self.context.get('_ai_summaries_enabled')
        if enabled is None:
            from .ai import config

            enabled = config.ai_feature_enabled(config.SUMMARIES)
            self.context['_ai_summaries_enabled'] = enabled
        return obj.ai_summary if enabled else ''

    def get_banner(self, obj) -> str | None:
        if obj.banner and hasattr(obj.banner, 'url'):
            return obj.banner.url
        return None

    def get_category_name(self, obj) -> str | None:
        # .all() reads the prefetched rows; .first() would ask the database again for every post.
        first = min(obj.categories.all(), key=lambda category: category.pk, default=None)
        return first.full_name if first else None

    @gives(list[PostCategory])
    def get_categories(self, obj):
        return [
            {'id': c.pk, 'full_name': c.full_name, 'short_name': c.short_name}
            for c in obj.categories.all()
        ]

    def get_author_username(self, obj) -> str | None:
        return _seen_name(obj.author)

    def get_author_avatar_url(self, obj) -> str | None:
        return _user_avatar_url(obj.author)

    def get_author_site_role(self, obj) -> SiteRole | None:
        return get_site_role(seen(obj.author))

    @gives(list[ShownReward])
    def get_author_equipped_rewards(self, obj):
        return _user_equipped_rewards(seen(obj.author))

    def _photos(self, obj):
        """Without those that wait for approval (post_changes.py)."""
        return [image for image in obj.images.all() if image.image and not image.waiting]

    def get_images(self, obj) -> list[str]:
        return [image.image.url for image in self._photos(obj)]

    @extend_schema_field(PostImageSerializer(many=True))
    def get_gallery(self, obj):
        return PostImageSerializer(self._photos(obj), many=True, context=self.context).data

    @extend_schema_field(PostDocumentSerializer(many=True))
    def get_documents(self, obj):
        request = self.context.get('request')
        documents = [document for document in obj.documents.all() if document.file and not document.waiting]
        return [PostDocumentSerializer(doc, context={'request': request}).data for doc in documents]

    def get_views_this_month(self, obj) -> int:
        return int(getattr(obj, 'views_this_month', 0) or 0)


class PostCardSerializer(PostSerializer):
    """One post in a list: what a card, an album cover or a „next article“ link needs.

    The text, the documents and the whole gallery come only with the post itself,
    so the list stays small.
    """

    photo_count = serializers.SerializerMethodField()
    read_time = serializers.SerializerMethodField()

    class Meta(PostSerializer.Meta):
        fields = (
            'id',
            'category_name',
            'categories',
            'author',
            'author_username',
            'author_site_role',
            'title',
            'banner',
            'hook',
            'created_at',
            'published_at',
            'published',
            'allowed',
            'gallery',
            'photo_count',
            'read_time',
            'views_this_month',
        )

    @extend_schema_field(PostImageSerializer(many=True))
    def get_gallery(self, obj):
        """Only the cover photo: the featured one, else the first."""
        photos = self._photos(obj)
        if not photos:
            return []
        cover = min(photos, key=lambda image: (not image.is_featured, image.position, image.pk))
        return [PostImageSerializer(cover).data]

    def get_photo_count(self, obj) -> int:
        return len(self._photos(obj))

    def get_read_time(self, obj) -> int:
        """Minutes to read at 200 words per minute."""
        words = len(f'{obj.content} {obj.hook}'.split())
        return max(1, -(-words // 200))


class RegisterSerializer(serializers.ModelSerializer):
    username = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=User._meta.get_field('username').max_length,
        trim_whitespace=True,
        validators=[UnicodeUsernameValidator()],
    )
    email = serializers.EmailField(required=True, allow_blank=False)
    first_name = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=User._meta.get_field('first_name').max_length,
        trim_whitespace=True,
    )
    last_name = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=User._meta.get_field('last_name').max_length,
        trim_whitespace=True,
    )
    password = serializers.CharField(
        write_only=True,
        required=True,
    )

    password2 = serializers.CharField(
        write_only=True,
        required=True
    )
    
    # Тук вече приемаме само токена от Cloudflare
    captcha_answer = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = User
        fields = (
            'username', 'password', 'password2', 'email', 
            'first_name', 'last_name', 'captcha_answer'
        )
    def validate_username(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Потребителското име е задължително.")
        if why := refusal(value):
            raise serializers.ValidationError(why)
        return value

    def validate_email(self, value):
        return User.objects.normalize_email(value).strip().lower()

    def validate(self, attrs):
        # 1. Проверка на паролите
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({"password": "Двете пароли не съвпадат. Напишете ги еднакво."})

        candidate = User(
            username=attrs['username'],
            email=attrs['email'],
            first_name=attrs['first_name'],
            last_name=attrs['last_name'],
        )
        try:
            validate_password(attrs['password'], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': exc.messages}) from exc

        request = self.context.get('request')
        answer = ask_turnstile(attrs['captcha_answer'], get_client_ip(request) if request else None)
        if answer != turnstile.OK:
            raise serializers.ValidationError({'captcha': {
                turnstile.NOT_SET: 'Регистрацията временно не е достъпна. Опитайте по-късно.',
                turnstile.REFUSED: 'Проверката, че не сте робот, не успя. Опитайте пак.',
                turnstile.UNAVAILABLE: 'Проверката, че не сте робот, не отговаря. Опитайте пак след малко.',
            }[answer]})
        # Only a person may learn that somebody has a profile with this e-mail.
        if User.objects.filter(email__iexact=attrs['email']).exists():
            raise serializers.ValidationError({'email': 'Вече съществува акаунт с този имейл адрес.'})

        # Премахваме помощните полета
        attrs.pop('password2')
        attrs.pop('captcha_answer')
        return attrs

    def create(self, validated_data):
        # Serialize all account creation paths on the singleton settings row.
        # This closes the gap between case-insensitive e-mail validation and
        # insert even though Django's built-in User.email is not DB-unique.
        try:
            with transaction.atomic():
                site_settings, _ = (
                    SiteSettings.objects.select_for_update()
                    .get_or_create(pk=1)
                )
                if not site_settings.enable_user_registration:
                    raise serializers.ValidationError({
                        'detail': "Регистрацията временно е деактивирана."
                    })
                if User.objects.filter(
                    email__iexact=validated_data['email']
                ).exists():
                    raise serializers.ValidationError({
                        'email': "Вече съществува акаунт с този имейл адрес."
                    })
                if is_taken(validated_data['username']):
                    raise serializers.ValidationError({
                        'username': "Това потребителско име вече е заето."
                    })
                user = User(
                    username=validated_data['username'],
                    email=validated_data['email'],
                    first_name=validated_data['first_name'],
                    last_name=validated_data['last_name']
                )
                user.set_password(validated_data['password'])
                user.save()

                # Създаваме свързания UserProfile
                profile, _ = UserProfile.objects.get_or_create(user=user)
                profile.email_verified = False
                profile.email_verified_at = None
                profile.save(
                    update_fields=('email_verified', 'email_verified_at')
                )
        except IntegrityError:
            raise serializers.ValidationError({
                'detail': (
                    "Акаунт с тези данни вече съществува. "
                    "Проверете потребителското име и имейла."
                )
            }) from None

        return user


class PasswordChangeSerializer(serializers.Serializer):
    new_password = serializers.CharField(style={"input_type": "password"}, required=True)
    new_password_confirm = serializers.CharField(style={"input_type": "password"}, required=True)

    def validate_new_password(self, value):
        request = self.context.get('request')
        user = request.user if request else None
        validate_password(value, user=user)
        return value

    def validate(self, data):
        if data['new_password'] != data['new_password_confirm']:
            raise serializers.ValidationError({"new_password": "Двете нови пароли не съвпадат. Напишете ги еднакво."})
        return data


class UsernameChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(style={"input_type": "password"}, required=False, allow_blank=True, default='')
    new_username = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=User._meta.get_field('username').max_length,
        trim_whitespace=True,
        validators=[UnicodeUsernameValidator()],
    )

    def validate_new_username(self, value):
        value = value.strip()
        user = self.context['request'].user
        if why := refusal(value, except_user=user):
            raise serializers.ValidationError(why)
        return value


class EmailChangeSerializer(serializers.Serializer):
    new_email = serializers.EmailField(required=True, allow_blank=False, max_length=User._meta.get_field('email').max_length)

    def validate_new_email(self, value):
        value = User.objects.normalize_email(value).strip().lower()
        user = self.context['request'].user
        if value == (user.email or '').lower():
            raise serializers.ValidationError('Това е имейлът, който имате сега.')
        if User.objects.filter(email__iexact=value).exclude(pk=user.pk).exists():
            raise serializers.ValidationError('Вече има друг профил с този имейл.')
        return value


class CommentSerializer(HiddenPersonMixin, serializers.ModelSerializer):
    content = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=5000,
        trim_whitespace=True,
    )
    username = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    site_role = serializers.SerializerMethodField()
    equipped_rewards = serializers.SerializerMethodField()
    post_id = serializers.IntegerField(source='post.id', read_only=True)
    parent_id = serializers.PrimaryKeyRelatedField(source='parent', read_only=True, allow_null=True)
    parent_username = serializers.SerializerMethodField()
    parent_site_role = serializers.SerializerMethodField()
    reply_count = serializers.SerializerMethodField()
    is_deleted = serializers.SerializerMethodField()

    class Meta:
        model = Comments
        fields = [
            'id', 'post_id', 'username', 'user_hidden', 'avatar_url', 'site_role', 'equipped_rewards', 'content', 'created_at', 'edited_at', 'is_deleted',
            'parent', 'parent_id', 'parent_username', 'parent_site_role', 'reply_count',
        ]
        extra_kwargs = {
            'parent': {
                'write_only': True, 'required': False, 'allow_null': True, 'queryset': Comments.objects.all(),
                'error_messages': {'does_not_exist': 'Този коментар вече е изтрит, затова не може да му се отговори.'},
            },
        }
        read_only_fields = ['id', 'created_at', 'edited_at', 'username', 'user_hidden', 'avatar_url', 'site_role', 'equipped_rewards', 'post_id', 'parent_id', 'parent_username', 'parent_site_role', 'reply_count']

    def get_is_deleted(self, obj) -> bool:
        """An empty place: the comment is gone, its answers are not."""
        return obj.deleted_at is not None

    def get_parent_username(self, obj) -> str | None:
        answered = obj.reply_to or obj.parent
        return _seen_name(answered.user) if answered else None

    def get_parent_site_role(self, obj) -> SiteRole | None:
        answered = obj.reply_to or obj.parent
        return get_site_role(seen(answered.user)) if answered else None

    def get_username(self, obj) -> str | None:
        return _seen_name(obj.user)

    def get_avatar_url(self, obj) -> str | None:
        return _user_avatar_url(obj.user)

    def get_site_role(self, obj) -> SiteRole | None:
        return get_site_role(seen(obj.user))

    @gives(list[ShownReward])
    def get_equipped_rewards(self, obj):
        return _user_equipped_rewards(seen(obj.user))

    def get_reply_count(self, obj) -> int:
        if obj.parent is None:
            annotated_count = getattr(obj, 'reply_count_value', None)
            if annotated_count is not None:
                return annotated_count
            return obj.replies.count()
        return 0

    def validate_parent(self, parent):
        post = self.context.get('post')
        if post and parent and parent.post_id != post.pk:
            raise serializers.ValidationError(
                "Коментарът, на който отговаряте, е от друга публикация."
            )
        return parent

    def create(self, validated_data):
        parent = validated_data.get('parent')
        if parent and parent.parent:
            validated_data.update(parent=parent.parent, reply_to=parent)
        return super().create(validated_data)


class MyCommentSerializer(CommentSerializer):
    """In the profile, where the post is not on the screen."""

    post_title = serializers.CharField(source='post.title', read_only=True)

    class Meta(CommentSerializer.Meta):
        fields = [*CommentSerializer.Meta.fields, 'post_title']


class PollOptionSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = PollOption
        fields = ['id', 'key', 'text', 'image_url']

    def get_image_url(self, obj) -> str | None:
        if obj.image and hasattr(obj.image, 'url'):
            return obj.image.url
        return None

class PollQuestionSerializer(serializers.ModelSerializer):
    options = PollOptionSerializer(many=True, read_only=True)
    id = serializers.IntegerField(read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = PollQuestion
        fields = ['id', 'title', 'subtitle', 'task_description', 'image_url', 'options']

    def get_image_url(self, obj) -> str | None:
        if obj.image and hasattr(obj.image, 'url'):
            return obj.image.url
        return None

class PollAnswerSerializer(serializers.ModelSerializer):
    class Meta:
        model = PollAnswer
        fields = ['question', 'selected_option']

    def validate(self, attrs):
        question = attrs.get('question')
        selected_option = attrs.get('selected_option')
        if (
            question
            and selected_option
            and selected_option.question_id != question.pk
        ):
            raise serializers.ValidationError({
                'selected_option': "Този отговор вече не е в анкетата. Презаредете страницата и опитайте пак."
            })
        return attrs


@gives(PollResult | None)
class PollResultField(serializers.JSONField):
    """What the person has answered and what is right."""


class UserPollStatusSerializer(serializers.Serializer):
    is_locked = serializers.BooleanField()
    unlocks_at = serializers.DateTimeField(allow_null=True)
    last_result = PollResultField(allow_null=True)
    question = PollQuestionSerializer(allow_null=True)


class PastPollSerializer(PollQuestionSerializer):
    """A question whose time is over: with its right answer and how the school did."""

    correct = serializers.SerializerMethodField()
    selected = serializers.SerializerMethodField()
    answers = serializers.IntegerField(source='answer_total')
    right_answers = serializers.IntegerField(source='answer_correct')

    class Meta(PollQuestionSerializer.Meta):
        fields = [*PollQuestionSerializer.Meta.fields, 'end_date', 'explanation', 'correct', 'selected', 'answers', 'right_answers']

    def get_correct(self, obj) -> str | None:
        return next((option.key for option in obj.options.all() if option.is_correct), None)

    def get_selected(self, obj) -> str | None:
        """What this person has answered."""
        return self.context['selected'].get(obj.pk)


class PollLeaderboardEntrySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    correct_answers = serializers.IntegerField()
    answers = serializers.IntegerField(help_text='На колко въпроса е отговорил изобщо.')
    avatar_url = serializers.CharField(allow_null=True)
    public_profile = serializers.BooleanField(help_text='Дали профилът му може да се отвори.')
    site_role = serializers.ChoiceField(choices=get_args(SiteRole), allow_null=True)


class PollWeekSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    start_date = serializers.DateTimeField()
    end_date = serializers.DateTimeField()
    answers = serializers.IntegerField()
    right_answers = serializers.IntegerField(allow_null=True, help_text='Празно, докато въпросът е отворен.')


class PollQuestionNumbersSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    answers = serializers.IntegerField()
    right_answers = serializers.IntegerField()


class PollMeSerializer(serializers.Serializer):
    answers = serializers.IntegerField()
    correct_answers = serializers.IntegerField()
    place = serializers.IntegerField(allow_null=True, help_text='Мястото по верни отговори сред всички; празно без отговори.')
    of = serializers.IntegerField(help_text='Колко души са отговаряли изобщо.')
    streak = serializers.IntegerField(help_text='Верни отговори подред до най-новия въпрос.')
    in_leaderboard = serializers.BooleanField()


class PollStatisticsSerializer(serializers.Serializer):
    total_participants = serializers.IntegerField()
    total_answers = serializers.IntegerField()
    correct_answers = serializers.IntegerField()
    leaderboard = PollLeaderboardEntrySerializer(many=True, help_text='Само хора, включили „Участва в класацията“.')
    weeks = PollWeekSerializer(many=True, help_text='Последните започнали въпроси, от най-стария.')
    hardest = PollQuestionNumbersSerializer(allow_null=True, help_text='Затвореният въпрос с най-малко познали.')
    easiest = PollQuestionNumbersSerializer(allow_null=True)
    me = PollMeSerializer(allow_null=True, help_text='Само за влезлия човек.')


class ContactSubmissionSerializer(serializers.ModelSerializer):
    message = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=5000,
        trim_whitespace=True,
    )

    class Meta:
        model = ContactSubmission
        fields = ['name', 'email', 'message', 'reason']

    def validate_reason(self, value):
        if value not in site_content.load('contact')['reasons']:
            raise serializers.ValidationError('Изберете причина от списъка. Ако я няма, презаредете страницата.')
        return value


class NotificationSerializer(serializers.ModelSerializer):
    html_text = serializers.SerializerMethodField()
    is_gamification = serializers.SerializerMethodField()
    is_read = serializers.SerializerMethodField()
    read_at = serializers.SerializerMethodField()
    is_archived = serializers.SerializerMethodField()
    archived_at = serializers.SerializerMethodField()
    is_auto_archived = serializers.SerializerMethodField()
    can_restore = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            'id', 'text', 'enabled', 'created_at', 'html_text',
            'category', 'action_url',
            'is_gamification', 'is_read', 'read_at',
            'important', 'expires_at',
            'is_archived', 'archived_at', 'is_auto_archived', 'can_restore',
        ]
        read_only_fields = fields

    def get_html_text(self, obj) -> str:
        # Markdown with the HTML in it escaped. Two spaces at the end of a line are a line break;
        # with <br> the next line would not start a list.
        return '  \n'.join(escape(obj.text).splitlines())

    def get_is_gamification(self, obj) -> bool:
        return obj.category.startswith('gamification_')

    def get_is_read(self, obj) -> bool:
        return getattr(obj, '_read_at', None) is not None

    def get_read_at(self, obj) -> datetime | None:
        return getattr(obj, '_read_at', None)

    def get_is_archived(self, obj) -> bool:
        return (
            getattr(obj, '_archived_at', None) is not None
            or notification_is_expired(obj)
        )

    def get_archived_at(self, obj) -> datetime | None:
        if notification_is_expired(obj):
            return obj.expires_at
        return getattr(obj, '_archived_at', None)

    def get_is_auto_archived(self, obj) -> bool:
        return notification_is_expired(obj)

    def get_can_restore(self, obj) -> bool:
        return bool(
            getattr(obj, '_archived_at', None) is not None
            and not notification_is_expired(obj)
        )


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = (
            'general_enabled',
            'points_enabled',
            'levels_enabled',
            'badges_enabled',
            'missions_enabled',
            'rewards_enabled',
            'posts_enabled',
            'events_enabled',
            'polls_enabled',
            'memes_enabled',
            'changelog_enabled',
            'comment_replies_enabled',
            'submissions_enabled',
            'mission_available_enabled',
            'security_enabled',
            'updated_at',
        )
        read_only_fields = ('updated_at',)


class PushSubscriptionSerializer(serializers.ModelSerializer):
    endpoint = serializers.URLField(max_length=2048)
    management_token = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
        max_length=200,
    )

    class Meta:
        model = PushSubscription
        fields = (
            'endpoint',
            'p256dh',
            'auth',
            'management_token',
            'general_enabled',
            'posts_enabled',
            'events_enabled',
            'polls_enabled',
            'memes_enabled',
            'changelog_enabled',
        )

    def validate_endpoint(self, value):
        try:
            return validate_web_push_endpoint(value)
        except UnsafePushEndpoint as exc:
            raise serializers.ValidationError(str(exc)) from exc


class PageViewCreateSerializer(serializers.Serializer):
    path = serializers.CharField(max_length=255)
    # Only for the first page of a visit: where the visitor came from.
    entry = serializers.BooleanField(default=False)
    referrer = serializers.CharField(max_length=2000, allow_blank=True, default='')
    campaign = serializers.CharField(max_length=60, allow_blank=True, default='')
    previous = serializers.CharField(max_length=255, allow_blank=True, default='')

    def validate_path(self, value):
        path = value.strip()
        if not path.startswith('/') or path.startswith('//'):
            raise serializers.ValidationError('Адресът на страницата не е правилен.')
        if '?' in path or '#' in path:
            raise serializers.ValidationError('Адресът на страницата трябва да е без „?“ и „#“.')
        return path


class PageProgressSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=120)
    seconds = serializers.IntegerField(min_value=0, max_value=86_400)
    read_percent = serializers.IntegerField(min_value=0, max_value=100, required=False, allow_null=True)
    stage = serializers.IntegerField(min_value=0, max_value=2, default=0)
    load_ms = serializers.IntegerField(min_value=0, max_value=600_000, required=False, allow_null=True)


class SiteActionSerializer(serializers.Serializer):
    SHARES = ('copy', 'facebook', 'viber', 'telegram', 'whatsapp', 'other')

    kind = serializers.ChoiceField(choices=SiteAction.Kind.choices)
    post = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    detail = serializers.CharField(max_length=500, allow_blank=True, default='')
    value = serializers.IntegerField(min_value=0, max_value=100, required=False, allow_null=True)

    def validate(self, data):
        kind, detail = data['kind'], ' '.join(data['detail'].lower().split())
        if kind == SiteAction.Kind.SHARE:
            detail = detail if detail in self.SHARES else 'other'
        elif kind in (SiteAction.Kind.SEARCH, SiteAction.Kind.SEARCH_EMPTY):
            # An address or a phone number typed by mistake is counted, but not kept.
            if '@' in detail or len(re.findall(r'\d', detail)) >= 6:
                detail = ''
            detail = detail[:60]
        elif kind == SiteAction.Kind.ERROR:
            detail = ' '.join(data['detail'].split())[:160]
        elif kind in (SiteAction.Kind.NOT_FOUND, SiteAction.Kind.BROKEN):
            # Only an address of this site, without what comes after „?“ and without usernames.
            path = data['detail'].split('?')[0].split('#')[0]
            detail = (counted_path(path) or '')[:160] if path.startswith('/') and not path.startswith('//') else ''
        else:
            detail = ''
        return {**data, 'detail': detail}


class GamificationLevelSerializer(serializers.ModelSerializer):
    class Meta:
        model = GamificationLevel
        fields = ('number', 'title', 'icon', 'minimum_points')


class GamificationBadgeSerializer(serializers.ModelSerializer):
    earned = serializers.BooleanField(read_only=True)
    awarded_at = serializers.DateTimeField(read_only=True, allow_null=True)

    class Meta:
        model = Badge
        fields = (
            'slug', 'title', 'description', 'icon', 'rarity', 'hidden',
            'points_reward', 'earned', 'awarded_at',
        )


class PointTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PointTransaction
        fields = (
            'id', 'action', 'points', 'balance_after', 'description',
            'source', 'created_at',
        )


@gives(list[Mission])
class MissionsField(serializers.ListField):
    """Rows of `active_missions_for_user`."""


@gives(list[ShownReward])
class RewardsField(serializers.ListField):
    """Rows of `_digital_reward_payload`."""


class GamificationProfileResponseSerializer(serializers.Serializer):
    points = serializers.IntegerField()
    level = GamificationLevelSerializer(allow_null=True)
    next_level = GamificationLevelSerializer(allow_null=True)
    progress_percent = serializers.IntegerField()
    points_to_next = serializers.IntegerField()
    leaderboard_opt_in = serializers.BooleanField()
    badges = GamificationBadgeSerializer(many=True)
    recent_transactions = PointTransactionSerializer(many=True)
    missions = MissionsField(child=serializers.DictField())
    rewards = RewardsField(child=serializers.DictField())


class GamificationActivitySerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=('post_read', 'calendar_visit'))
    object_id = serializers.IntegerField(required=False, min_value=1)
    engagement_seconds = serializers.IntegerField(
        required=False,
        min_value=0,
        max_value=86400,
    )

    def validate(self, attrs):
        if attrs['action'] == 'post_read':
            if 'object_id' not in attrs:
                raise serializers.ValidationError({
                    'object_id': 'Не се разбра коя публикация е прочетена.',
                })
            if attrs.get('engagement_seconds', 0) < 15:
                raise serializers.ValidationError({
                    'engagement_seconds': 'Нужни са поне 15 секунди четене.',
                })
        return attrs


class DigitalRewardSelectionSerializer(serializers.Serializer):
    selected = serializers.BooleanField(default=True)


class LeaderboardPreferenceSerializer(serializers.Serializer):
    leaderboard_opt_in = serializers.BooleanField()


class PublicUserSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    avatar_url = serializers.CharField(allow_null=True)
    email = serializers.EmailField(allow_null=True)
    member_since = serializers.DateTimeField()
    site_role = serializers.ChoiceField(choices=get_args(SiteRole), allow_null=True)


class PublicEarnedBadgeSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField()
    icon = serializers.CharField()
    rarity = serializers.ChoiceField(choices=Badge.Rarity.choices)
    awarded_at = serializers.DateTimeField()


class PublicDigitalRewardSerializer(serializers.Serializer):
    key = serializers.CharField()
    title = serializers.CharField()
    kind = serializers.ChoiceField(choices=DigitalReward.Kind.choices)
    config = serializers.DictField()
    unlocked_at = serializers.DateTimeField()
    selected = serializers.BooleanField()


class PublicProfileCommentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    post_id = serializers.IntegerField()
    post_title = serializers.CharField()
    content = serializers.CharField()
    created_at = serializers.DateTimeField()


class PublicProfileStatsSerializer(serializers.Serializer):
    comments = serializers.IntegerField()
    approved_memes = serializers.IntegerField()
    approved_songs = serializers.IntegerField()
    poll_answers = serializers.IntegerField()
    badges = serializers.IntegerField()
    rewards = serializers.IntegerField()


class PublicProfileResponseSerializer(serializers.Serializer):
    user = PublicUserSummarySerializer()
    is_owner = serializers.BooleanField()
    profile_is_public = serializers.BooleanField()
    email_is_public = serializers.BooleanField()
    comments_are_public = serializers.BooleanField()
    bio = serializers.CharField(allow_blank=True)
    level = GamificationLevelSerializer(allow_null=True)
    points = serializers.IntegerField()
    badges = PublicEarnedBadgeSerializer(many=True)
    rewards = PublicDigitalRewardSerializer(many=True)
    stats = PublicProfileStatsSerializer()
    recent_comments = PublicProfileCommentSerializer(many=True)
    comments_visible = serializers.BooleanField()


class EventSerializer(serializers.ModelSerializer):
    post = serializers.SerializerMethodField()

    class Meta:
        model = Event
        exclude = ('auto_key', 'calendar_import', 'publication_notified_at', 'reminder_notified_at')

    @gives(EventPost | None)
    def get_post(self, obj):
        """The news about the event, once it is on the site."""
        post = obj.post
        if post is None or not (post.published and post.allowed) or post.published_at and post.published_at > timezone.now():
            return None
        return {'id': post.pk, 'title': post.title}


class ChangelogSerializer(serializers.ModelSerializer):
    class Meta:
        model = Changelog
        fields = ['content', 'updated_at']


class TermsOfServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = TermsOfService
        fields = ['content', 'date']

class PrivacyPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = PrivacyPolicy
        fields = ['content', 'date']


class BellSongSuggestionSerializer(HiddenPersonMixin, serializers.ModelSerializer):
    title = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=255,
        trim_whitespace=True,
    )
    note = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=1000,
        trim_whitespace=True,
    )
    user_username = serializers.SerializerMethodField()
    has_voted = serializers.SerializerMethodField()

    class Meta:
        model = BellSongSuggestion
        fields = ['id', 'link', 'slot', 'note', 'title', 'status', 'refusal', 'playing_since', 'submitted_at', 'user_username', 'user_hidden', 'votes', 'has_voted']
        read_only_fields = ['user', 'status', 'refusal', 'playing_since', 'submitted_at', 'votes', 'user_username', 'user_hidden', 'has_voted']

    def get_has_voted(self, obj) -> bool:
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not user:
            return False
        if user.is_authenticated:
            annotated = getattr(obj, 'user_has_voted', None)
            if annotated is not None:
                return annotated
            return obj.voted_by.filter(id=user.id).exists()
        return False

    def get_user_username(self, obj) -> str | None:
        return _seen_name(obj.user)


    def validate_link(self, value):
        """Every ordinary way to share a song, kept as one short address that the site can play."""
        parts = urlsplit(value.strip())
        host = re.sub(r'^(www|m|music)\.', '', (parts.hostname or '').lower())
        if host in ('youtube.com', 'youtu.be'):
            found = parse_qs(parts.query).get('v', [''])[0] or re.sub(r'^/(shorts/|live/|embed/|v/)?', '', parts.path).split('/')[0]
            if re.fullmatch(r'[\w-]{11}', found):
                return self._new_song(f'https://www.youtube.com/watch?v={found}', found)
        elif host == 'open.spotify.com':
            found = re.match(r'/(?:intl-[\w-]+/)?(track|episode)/([a-zA-Z0-9]{22})', parts.path)
            if found:
                return self._new_song(f'https://open.spotify.com/{found[1]}/{found[2]}', found[2])
        elif host == 'spotify.link':
            raise serializers.ValidationError('Това е съкратен линк. Отворете го и копирайте адреса, който започва с open.spotify.com.')
        raise serializers.ValidationError('Линкът трябва да е към една песен в YouTube или Spotify, а не към плейлист или канал.')

    def _new_song(self, link, key):
        """The same song is suggested once. The older links are written in other ways, so only the mark of the song is compared."""
        sent = BellSongSuggestion.objects.filter(link__contains=key).order_by('status').first()  # approved, pending, rejected
        if sent is None:
            return link
        raise serializers.ValidationError({
            'approved': f'Тази песен вече е одобрена: „{sent.title}“. Гласувайте за нея в списъка.',
            'pending': 'Тази песен вече е предложена и чака одобрение.',
            'rejected': f'Тази песен вече беше предложена и отказана{f": {sent.refusal}" if sent.refusal else "."}',
        }[sent.status])


MEME_FORMATS = {'JPEG', 'PNG', 'WEBP', 'GIF'}
MEME_FORMAT_REFUSAL = 'Мемето трябва да е снимка JPG, PNG, WEBP или GIF.'


class _MemePicture(forms.ImageField):
    # Instead of the long list of everything Pillow opens: only what every browser shows.
    default_validators = [FileExtensionValidator(('jpg', 'jpeg', 'png', 'webp', 'gif'), message=MEME_FORMAT_REFUSAL)]


class MemeImageField(serializers.ImageField):
    """A picture that the browsers of the pupils can show; a TIFF renamed to .png is refused as well."""

    def __init__(self, **kwargs):
        super().__init__(_DjangoImageField=_MemePicture, **kwargs)

    def to_internal_value(self, data):
        picture = super().to_internal_value(data)
        if getattr(getattr(picture, 'image', None), 'format', None) not in MEME_FORMATS:
            raise serializers.ValidationError(MEME_FORMAT_REFUSAL)
        return picture


class MemeOfWeekSerializer(HiddenPersonMixin, serializers.ModelSerializer):
    title = serializers.CharField(
        required=True,
        allow_blank=False,
        allow_null=False,
        max_length=100,
        trim_whitespace=True,
    )
    image = MemeImageField(
        write_only=True,
        required=True,
        allow_null=False,
        validators=[validate_meme_image_size],
    )
    user_username = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    has_voted = serializers.SerializerMethodField()
    is_current_week = serializers.SerializerMethodField()

    class Meta:
        model = MemeOfWeek
        fields = ['id', 'title', 'image', 'image_url', 'user_username', 'user_hidden', 'created_at', 'status', 'refusal', 'votes', 'has_voted', 'week_start', 'is_current_week']
        read_only_fields = ['id', 'user_username', 'user_hidden', 'created_at', 'image_url', 'status', 'refusal', 'votes', 'has_voted', 'week_start', 'is_current_week']

    def get_is_current_week(self, obj) -> bool:
        # Voting is open only for memes of the running week.
        current = self.context.get('_current_meme_week')
        if current is None:
            current = meme_week_start()
            self.context['_current_meme_week'] = current
        return obj.status == 'approved' and obj.week_start == current

    def get_image_url(self, obj) -> str | None:
        if obj.pk and obj.image:
            return reverse('meme-image', kwargs={'pk': obj.pk})
        return None

    def get_has_voted(self, obj) -> bool:
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not user:
            return False
        if user.is_authenticated:
            annotated = getattr(obj, 'user_has_voted', None)
            if annotated is not None:
                return annotated
            return obj.voted_by.filter(id=user.id).exists()
        return False

    def get_user_username(self, obj) -> str | None:
        return _seen_name(obj.user)

class ConsentRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConsentRecord
        fields = ['consent_status', 'policy_version']
        read_only_fields = ['id', 'timestamp', 'user', 'ip_address']

    def validate_policy_version(self, value):
        # The site sends the moment of the policy it showed; anything else is not a proof of consent.
        try:
            moment = parse_datetime(value)
        except ValueError:
            moment = None
        if moment is None or timezone.is_naive(moment) or not PrivacyPolicy.objects.filter(date=moment).exists():
            raise serializers.ValidationError('Няма такава версия на политиката. Презаредете страницата.')
        return value

class SiteSettingsSerializer(serializers.ModelSerializer):
    header_logo = serializers.SerializerMethodField()
    ai_summaries_enabled = serializers.SerializerMethodField()
    ai_assistant_enabled = serializers.SerializerMethodField()
    bell_rules = serializers.SerializerMethodField(help_text='Адресът на качения регламент за звънеца или празно.')
    content_version = serializers.SerializerMethodField(help_text='Сменя се, щом някой промени текстовете на сайта.')
    school_day = serializers.SerializerMethodField(help_text='Има ли днес часове: {date, off: защо няма или празно, next: следващият учебен ден}.')

    class Meta:
        model = SiteSettings
        fields = ['maintenance_mode', 'enable_bell_suggestions', 'bell_rules', 'enable_weekly_poll', 'enable_meme_of_the_week', 'enable_comments', 'enable_user_registration', 'enable_program_page', 'enable_push_prompt', 'enable_install_prompt', 'meme_max_mb', 'header_logo', 'ai_summaries_enabled', 'ai_assistant_enabled', 'content_version', 'school_day']

    @gives(HeaderLogoNow | None)
    def get_header_logo(self, obj):
        return current_header_logo()

    def get_bell_rules(self, obj) -> str:
        return obj.bell_rules.url if obj.bell_rules else ''

    def get_content_version(self, obj) -> str:
        return site_content.version()

    @gives(SchoolDay)
    def get_school_day(self, obj):
        return school_day()

    # Effective values: main switch + feature switch + configured credentials.
    def get_ai_summaries_enabled(self, obj) -> bool:
        from .ai import config

        return config.ai_feature_enabled(config.SUMMARIES, obj)

    def get_ai_assistant_enabled(self, obj) -> bool:
        from .ai import config

        return config.assistant_visible(obj)


class ScheduleEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = ScheduleEntry
        fields = ['class_name', 'lesson_number', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday']


class BlogLoginSessionSerializer(serializers.ModelSerializer):
    revoked_reason = serializers.ChoiceField(choices=BlogLoginSession.REVOKED_REASON_CHOICES, allow_blank=True, read_only=True)
    auth_method_display = serializers.CharField(
        source='get_auth_method_display',
        read_only=True,
    )
    revoked_reason_display = serializers.SerializerMethodField(
        help_text='Човеко-четимо описание на причината за прекратяване.',
    )
    status = serializers.SerializerMethodField(
        help_text='Текущ статус: active, expired или revoked.',
    )
    is_current = serializers.SerializerMethodField(
        help_text='Дали това е сесията на текущата API заявка.',
    )

    class Meta:
        model = BlogLoginSession
        fields = (
            'id',
            'auth_method',
            'auth_method_display',
            'ip_address',
            'network_operator',
            'network_asn',
            'device_label',
            'created_at',
            'last_seen_at',
            'expires_at',
            'revoked_at',
            'revoked_reason',
            'revoked_reason_display',
            'status',
            'is_current',
        )
        read_only_fields = fields

    def get_revoked_reason_display(self, obj) -> str:
        return obj.get_revoked_reason_display() if obj.revoked_reason else ''

    def get_status(self, obj) -> Literal['active', 'expired', 'revoked']:
        if obj.revoked_at is not None:
            return 'revoked'
        if obj.expires_at <= timezone.now():
            return 'expired'
        return 'active'

    def get_is_current(self, obj) -> bool:
        return str(obj.pk) == str(self.context.get('current_session_id') or '')


class ApiDetailResponseSerializer(serializers.Serializer):
    detail = serializers.CharField(
        help_text='Съобщение с резултата или причината за грешката.',
    )


class RegistrationResponseSerializer(ApiDetailResponseSerializer):
    username = serializers.CharField()
    email = serializers.EmailField()
    verification_required = serializers.BooleanField()
    email_sent = serializers.BooleanField()
    auto_verified = serializers.BooleanField()
    email_failure_reason = serializers.ChoiceField(
        choices=(
            'daily_quota_exceeded',
            'monthly_quota_exceeded',
            'rate_limit_exceeded',
            'service_unavailable',
            'delivery_failed',
        ),
        allow_null=True,
        required=False,
    )


class EmailVerificationResendRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class BlogSessionRevokeOthersResponseSerializer(ApiDetailResponseSerializer):
    revoked_count = serializers.IntegerField(
        min_value=0,
        help_text='Брой прекратени активни сесии.',
    )


class PersonalDataExportSchemaSerializer(serializers.Serializer):
    format_version = serializers.CharField()
    scope = serializers.CharField()
    generated_at = serializers.DateTimeField()
    account = serializers.JSONField(
        help_text='Профилни данни, роли и информация за свързан Google профил.',
    )
    created_content = serializers.JSONField(
        help_text='Публикации, коментари, предложения, мемета и контактни форми на потребителя.',
    )
    activity = serializers.JSONField(
        help_text='Отговори на анкети и направени гласове.',
    )
    privacy_and_security = serializers.JSONField(
        help_text='Записи за съгласие и история на сесиите в рамките на срока за съхранение.',
    )
    excluded_for_security = serializers.ListField(
        child=serializers.CharField(),
    )
    notes = serializers.ListField(child=serializers.CharField())



class BlogTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        returned = accounts.wake(accounts.sign_in_name(attrs.get(self.username_field)), attrs.get('password'))
        data = TokenObtainSerializer.validate(self, attrs)
        profile, _ = UserProfile.objects.get_or_create(user=self.user)
        if not profile.email_verified:
            raise serializers.ValidationError({
                'detail': (
                    'Потвърдете имейл адреса си, преди да влезете.'
                ),
                'code': 'email_not_verified',
            })
        login_session, refresh = issue_session_tokens(
            self.user,
            self.context['request'],
            auth_method='password',
        )
        data['returned'] = returned  # „Добре дошли отново“
        data['refresh'] = str(refresh)
        data['access'] = str(refresh.access_token)
        data['user'] = CurrentUserSerializer(
            self.user,
            context=self.context,
        ).data
        if settings.SIMPLE_JWT.get('UPDATE_LAST_LOGIN', False):
            update_last_login(None, self.user)
        open_admin(self.context['request'], self.user, login_session)
        return data


class MyTokenObtainPairView(TokenObtainPairView):
    serializer_class = BlogTokenObtainPairSerializer
    throttle_scope = 'login'

    def post(self, request, *args, **kwargs):
        token = request.data.get('captcha_answer')
        answer = ask_turnstile(token, get_client_ip(request))
        if answer != turnstile.OK:
            text, code = {
                turnstile.NOT_SET: ('Входът временно не е достъпен.', status.HTTP_503_SERVICE_UNAVAILABLE),
                turnstile.UNAVAILABLE: ('Проверката, че не сте робот, не отговаря. Опитайте пак след малко.', status.HTTP_503_SERVICE_UNAVAILABLE),
                turnstile.REFUSED: ('Проверката, че не сте робот, не успя. Опитайте пак.', status.HTTP_403_FORBIDDEN),
            }[answer] if token or answer == turnstile.NOT_SET else ('Потвърдете, че не сте робот.', status.HTTP_400_BAD_REQUEST)
            return Response({'detail': text}, status=code)

        return super().post(request, *args, **kwargs)
