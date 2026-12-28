import type { SiteArtName } from '@/components/art/SiteArt';
import type { SchoolDay } from '@/lib/bell';
import type { SiteChanges, TextPath } from '@/lib/site-content';
import { apiRequest, apiUrl, API_BASE_URL, resolveApiUrl, siteFetch } from './api_auth';

export interface PostDocument {
    id: number;
    file_name: string | null;
    file_url: string;
    uploaded_at: string;
}

export interface PostGalleryImage {
    id: number;
    image_url: string;
    display_url?: string;
    thumbnail_url?: string;
    title: string;
    alt_text: string;
    position: number;
    is_featured: boolean;
    focus_x: number;
    focus_y: number;
}

export interface Category {
    id: number;
    full_name: string;
    short_name: string;
}

// ❗ Препоръчително: Дефинирайте типа на един пост, ако използвате TypeScript
export interface Post {
    id: number;
    category_name: string;
    categories: Category[];
    author: number;
    author_username: string; // ✅ Очакваме потребителско име на автора от Django
    author_avatar_url: string | null;
    author_site_role: SiteRole;
    author_equipped_rewards: PublicDigitalReward[];
    title: string;
    banner: string | null;
    hook: string; 
    content: string;
    created_at: string;
    published_at: string | null;
    views_this_month: number;
    published: boolean;
    allowed: boolean;
    images: string[];
    gallery: PostGalleryImage[];
    documents: PostDocument[];
    /** Videos kept on our own server; only the ones ready to play. */
    videos: PostVideo[];
    /** „Накратко“ AI summary. Empty when the feature is off or not generated yet. */
    ai_summary?: string;
}

export interface PostVideo {
    id: number;
    title: string;
    video_url: string;
    poster_url: string | null;
    /** Seconds. */
    duration: number;
    width: number;
    height: number;
}

/** A post in a list: no text, documents or videos, and only the cover photo in `gallery`. */
export interface PostCard extends Omit<
    Post,
    'content' | 'images' | 'documents' | 'videos' | 'ai_summary' | 'author_avatar_url' | 'author_equipped_rewards'
> {
    photo_count: number;
    /** Minutes. */
    read_time: number;
}

// Helper to safely extract array from DRF paginated response or plain array
export function normalizeArray<T>(data: unknown): T[] {
    if (Array.isArray(data)) {
        return data;
    }
    if (data && typeof data === 'object') {
        const record = data as Record<string, unknown>;
        if (Array.isArray(record.results)) return record.results as T[];
        if (Array.isArray(record.data)) return record.data as T[];
        if (Array.isArray(record.items)) return record.items as T[];
    }
    return [];
}

type ApiErrorPayload = Record<string, unknown>;

export class ApiResponseError extends Error {
    code?: string;
    status: number;
    /** The fields that the server has something against. */
    fields: string[];

    constructor(message: string, status: number, code?: string, fields: string[] = []) {
        super(message);
        this.name = 'ApiResponseError';
        this.status = status;
        this.code = code;
        this.fields = fields;
    }
}

const BLOG_DEVICE_ID_KEY = 'pgknma-blog-device-id-v1';

const getOrCreateBlogDeviceId = () => {
    const existing = localStorage.getItem(BLOG_DEVICE_ID_KEY);
    if (existing) return existing;
    const generated = window.crypto?.randomUUID?.()
        ?? `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
    localStorage.setItem(BLOG_DEVICE_ID_KEY, generated);
    return generated;
};

const errorValueToText = (value: unknown): string[] => {
    if (typeof value === "string") return [value];
    if (Array.isArray(value)) return value.flatMap(errorValueToText);
    if (value && typeof value === "object") {
        return Object.values(value as ApiErrorPayload).flatMap(errorValueToText);
    }
    return [];
};

/** What people see in front of an error about one field. Without a name here only the error is shown. */
const FIELD_LABELS: Record<string, string> = {
    username: 'Потребителско име',
    new_username: 'Ново потребителско име',
    new_email: 'Нов имейл',
    email: 'Имейл',
    password: 'Парола',
    password2: 'Повторена парола',
    current_password: 'Сегашна парола',
    new_password: 'Нова парола',
    new_password_confirm: 'Повторена нова парола',
    first_name: 'Име',
    last_name: 'Фамилия',
    name: 'Име',
    message: 'Съобщение',
    reason: 'Причина',
    content: 'Текст',
    question: 'Въпрос',
    title: 'Заглавие',
    link: 'Линк',
    slot: 'Кога да звучи',
    note: 'Бележка',
    image: 'Снимка',
    avatar: 'Снимка',
};

/** The likely reason and what to do, when the server sent no text of its own. */
const statusHint = (status: number) => {
    if (status === 401) return 'Влезте в профила си и опитайте пак.';
    if (status === 403) return 'Нямате права за това.';
    if (status === 404) return 'Може да е изтрито или преместено.';
    if (status === 413) return 'Файлът е твърде голям.';
    if (status === 429) return 'Твърде много опити за кратко време. Опитайте пак след малко.';
    if (status >= 500) return 'Сайтът има проблем в момента. Опитайте пак след малко.';
    return 'Презаредете страницата и опитайте пак.';
};

/** Converts Django/DRF error payloads into clear messages for the interface. */
export async function getApiErrorMessage(response: Response, fallback: string): Promise<string> {
    const withHint = `${fallback} ${statusHint(response.status)}`;
    const payload = await response.json().catch(() => null) as unknown;
    if (typeof payload === "string" && payload.trim()) return payload;
    if (!payload || typeof payload !== "object") return withHint;

    const data = payload as ApiErrorPayload;
    for (const key of ["detail", "message", "error"]) {
        if (typeof data[key] === "string" && data[key].trim()) {
            return data[key] as string;
        }
    }

    const messages = Object.entries(data).flatMap(([field, value]) =>
        errorValueToText(value).map((message) =>
            FIELD_LABELS[field] ? `${FIELD_LABELS[field]}: ${message}` : message
        )
    );
    return messages.length ? messages.join(" ") : withHint;
}

async function createApiResponseError(response: Response, fallback: string) {
    const payload = await response.clone().json().catch(() => null) as ApiErrorPayload | null;
    const message = await getApiErrorMessage(response, fallback);
    const rawCode = payload?.code;
    const code = typeof rawCode === 'string'
        ? rawCode
        : Array.isArray(rawCode) && typeof rawCode[0] === 'string'
            ? rawCode[0]
            : undefined;
    return new ApiResponseError(message, response.status, code, Object.keys(payload ?? {}));
}

const withResolvedPhotoUrls = (image: PostGalleryImage): PostGalleryImage => ({
    ...image,
    image_url: resolveApiUrl(image.image_url),
    display_url: resolveApiUrl(image.display_url || image.image_url),
    thumbnail_url: resolveApiUrl(image.thumbnail_url || image.image_url),
});

const withResolvedPostMedia = (post: Post): Post => {
    const resolvedImages = (post.images || []).map((image) => resolveApiUrl(image));
    const gallery = (
        post.gallery?.length
            ? post.gallery.map(withResolvedPhotoUrls)
            : resolvedImages.map((imageUrl, index) => ({
                id: index,
                image_url: imageUrl,
                display_url: imageUrl,
                thumbnail_url: imageUrl,
                title: "",
                alt_text: "",
                position: index,
                is_featured: false,
                focus_x: 50,
                focus_y: 50,
            }))
    ).sort((first, second) => (
        Number(second.is_featured) - Number(first.is_featured)
        || first.position - second.position
        || first.id - second.id
    ));

    return {
        ...post,
        // Older backends do not send the field yet.
        ai_summary: typeof post.ai_summary === 'string' ? post.ai_summary.trim() : '',
        banner: resolveApiUrl(post.banner) || null,
        author_avatar_url: resolveApiUrl(post.author_avatar_url) || null,
        images: resolvedImages,
        gallery,
        documents: post.documents.map((document) => ({
            ...document,
            file_url: resolveApiUrl(document.file_url),
        })),
        // Older backends do not send the field yet.
        videos: (post.videos || []).map((video) => ({
            ...video,
            video_url: resolveApiUrl(video.video_url),
            poster_url: resolveApiUrl(video.poster_url) || null,
        })),
    };
};

const withResolvedQuestion = <T extends PollQuestion>(question: T): T => ({
    ...question,
    image_url: resolveApiUrl(question.image_url) || null,
    options: question.options.map((option) => ({ ...option, image_url: resolveApiUrl(option.image_url) || null })),
});

const withResolvedPollMedia = (status: UserPollStatus): UserPollStatus => ({
    ...status,
    question: status.question ? withResolvedQuestion(status.question) : null,
});

const withResolvedMemeImage = (meme: Meme): Meme => ({ ...meme, image_url: resolveApiUrl(meme.image_url) });

/**
 * Взима списък с всички постове (без текста им) от Django API.
 * @param search - Търси в заглавието, текста и автора.
 */
export async function getPosts(search = ''): Promise<PostCard[]> {
    try {
        const params = new URLSearchParams({ view: 'cards' });
        if (search) params.set('search', search);
        const response = await apiRequest(`/api/posts/?${params}`, { method: 'GET' });

        if (!response.ok) {
            throw new Error(await getApiErrorMessage(response, 'Не можаха да се заредят новините.'));
        }

        const data = await response.json();
        return normalizeArray<PostCard>(data).map((post) => ({
            ...post,
            banner: resolveApiUrl(post.banner) || null,
            gallery: (post.gallery || []).map(withResolvedPhotoUrls),
        }));

    } catch (error) {
        console.error('Грешка при комуникация с API за постове:', error);
        throw error;
    }
}

/**
 * Fetches a single post by its ID from the API.
 * @param id - The ID of the post to fetch.
 * @returns A promise that resolves to the post object, or null when it does not exist.
 */
export async function getPost(id: string): Promise<Post | null> {
    try {
        const response = await apiRequest(`/api/posts/${id}/`, { method: 'GET' });

        if (!response.ok) {
            if (response.status === 404) return null;
            throw new Error(await getApiErrorMessage(response, 'Не можа да се зареди публикацията.'));
        }

        const data: Post = await response.json();
        return withResolvedPostMedia(data);

    } catch (error) {
        console.error('Грешка при комуникация с API за пост ID', id, error);
        throw error;
    }
}

export interface LoginCredentials {
    username: string;
    password: string;
    captcha_answer: string;
}

export interface TokenResponse {
    access: string;
    refresh: string;
    user?: User;
    returned?: Returned | null;
}

export interface User {
    id: number;
    username: string;
    email?: string;
    has_password?: boolean;
    /** Whether a Google account is connected. */
    has_google?: boolean;
    avatar_url?: string | null;
    avatar_source?: AvatarSource;
    avatar_preset?: string;
    email_verified?: boolean;
    site_role?: SiteRole;
    can_access_admin?: boolean;
    equipped_rewards?: PublicDigitalReward[];
    /** While the team has stopped the person from writing comments, memes and songs. */
    writing_stopped?: { until: string; reason: string } | null;
}

/** With the answer of a sign-in that has brought back an account stopped by its owner. */
export interface Returned { was_waiting: boolean }

export type AvatarSource = 'initials' | 'upload' | 'preset' | 'google';
export type SiteRole = 'administrator' | 'contributor' | null;

export interface AvatarPreset {
    id: string;
    label: string;
    url: string;
}

export interface AvatarOptions {
    max_upload_bytes: number;
    output_size: number;
    allowed_mime_types: string[];
    presets: AvatarPreset[];
}

export interface CurrentProfileResponse {
    user: User;
    avatar_options: AvatarOptions;
    public_profile: PublicProfileSettings;
}

export interface AvatarUpdateResponse {
    user: User;
}

export interface PublicProfileSettings {
    bio: string;
    public_profile_enabled: boolean;
    show_email_on_profile: boolean;
    show_comments_on_profile: boolean;
}

export interface Comment {
    id: number;
    post_id: number;
    /** Empty for a deleted account, and for one that its owner has stopped (`user_hidden`). */
    username: string | null;
    user_hidden?: boolean;
    avatar_url: string | null;
    site_role: SiteRole;
    equipped_rewards: PublicDigitalReward[];
    content: string;
    created_at: string;
    /** When its author has corrected it. */
    edited_at?: string | null;
    /** Deleted, but somebody has answered it: an empty place, without a text and a name. */
    is_deleted?: boolean;
    /** Only in the list of the own comments. */
    post_title?: string;
    parent?: number | null; // Optional, can be null for top-level comments
    parent_id: number | null;
    parent_username: string | null;
    parent_site_role: SiteRole;
    reply_count: number;
    replies?: Comment[];    // Nested replies
}

const withResolvedUserAvatar = (user: User): User => ({
    ...user,
    avatar_url: resolveApiUrl(user.avatar_url) || null,
});

const withResolvedCommentAvatar = (comment: Comment): Comment => ({
    ...comment,
    avatar_url: resolveApiUrl(comment.avatar_url) || null,
});

export async function login(credentials: LoginCredentials): Promise<TokenResponse | null> {
    const API_URL = `${API_BASE_URL}/api/auth/token/`; // Standard DRF Simple JWT endpoint

    try {
        const response = await siteFetch(API_URL, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Blog-Device-ID': getOrCreateBlogDeviceId(),
            },
            body: JSON.stringify(credentials),
        });

        if (!response.ok) {
            throw await createApiResponseError(response, 'Входът не успя.');
        }

        const data: TokenResponse = await response.json();
        if (data.user) data.user = withResolvedUserAvatar(data.user);
        return data;

    } catch (error) {
        console.error('Грешка при извикване на API за влизане:', error);
        throw error; // Re-throw the error to be caught by the calling component
    }
}

export interface GoogleLoginResponse {
    access: string;
    refresh: string;
    user: User;
    returned?: Returned | null;
}

export async function loginWithGoogle(credential: string): Promise<GoogleLoginResponse | null> {
    const API_URL = `${API_BASE_URL}/api/auth/google/`;

    try {
        const response = await siteFetch(API_URL, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Blog-Device-ID': getOrCreateBlogDeviceId(),
            },
            body: JSON.stringify({ credential }),
        });

        if (!response.ok) {
            throw new Error(await getApiErrorMessage(
                response,
                'Входът с Google не успя.'
            ));
        }

        const data: GoogleLoginResponse = await response.json();
        data.user = withResolvedUserAvatar(data.user);
        return data;
    } catch (error) {
        console.error('Грешка при извикване на API за влизане с Google:', error);
        throw error;
    }
}


export async function getComments(postId: string): Promise<Comment[]> {
    try {
        const response = await apiRequest(`/api/posts/${postId}/comments/`, { method: 'GET' });

        if (!response.ok) {
            throw new Error(await getApiErrorMessage(response, 'Не можаха да се заредят коментарите.'));
        }

        const data = await response.json();
        return normalizeArray<Comment>(data).map(withResolvedCommentAvatar);

    } catch (error) {
        console.error('Грешка при комуникация с API за коментари на пост', postId, error);
        throw error;
    }
}

export async function addComment(postId: string, content: string, parentId?: number | null): Promise<Comment | null> {
    try {
        const body: { content: string; parent?: number | null } = { content };
        if (parentId !== undefined && parentId !== null) {
            body.parent = parentId;
        }

        const response = await apiRequest(`/api/posts/${postId}/comments/add/`, {
            method: 'POST',
            body: JSON.stringify(body),
        });

        if (!response.ok) {
            throw new Error(await getApiErrorMessage(
                response,
                'Коментарът не беше изпратен.'
            ));
        }

        const data: Comment = await response.json();
        return withResolvedCommentAvatar(data);

    } catch (error) {
        console.error('Грешка при комуникация с API за добавяне на коментар към пост', postId, error);
        throw error;
    }
}


export interface PollOption {
    id: number;
    key: "a" | "b" | "c" | "d";
    text: string;
    image_url: string | null;
}

export interface PollQuestion {
    id: number;
    title: string;
    subtitle: string;
    task_description: string;
    image_url: string | null;
    options: PollOption[];
}

export interface UserPollStatus {
    is_locked: boolean;
    unlocks_at: string | null;
    question: PollQuestion | null;
    last_result: {
        questionId: number;
        selected: string; // 'a', 'b', etc.
        correct: string;
        /** Why it is right; empty when nobody has written it. */
        explanation?: string;
    } | null;
}

export async function getWeeklyPollStatus(): Promise<UserPollStatus> {
    const response = await apiRequest(`/api/poll/status/`, { method: 'GET' });

    if (response.status === 404) return { is_locked: false, unlocks_at: null, question: null, last_result: null }; // none this week
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Не можа да се зареди седмичната анкета.'));
    }

    return withResolvedPollMedia(await response.json());
}

/** A question whose time is over: with the right answer and how the school did. */
export interface PastPoll extends PollQuestion {
    end_date: string;
    explanation: string;
    correct: string | null;
    /** What this person has answered. */
    selected: string | null;
    answers: number;
    right_answers: number;
}

export async function getPastPolls(page: number): Promise<{ results: PastPoll[]; has_more: boolean }> {
    const response = await apiRequest(`/api/poll/history/?page=${page}`, { method: 'GET' });
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Миналите въпроси не се заредиха.'));
    const data = await response.json() as { results: PastPoll[]; has_more: boolean };
    return { ...data, results: data.results.map(withResolvedQuestion) };
}

export async function submitWeeklyPollAnswer(questionId: number, selectedOptionId: number): Promise<UserPollStatus> {
    const response = await apiRequest(`/api/poll/submit/`, {
        method: 'POST',
        body: JSON.stringify({ question: questionId, selected_option: selectedOptionId }),
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Отговорът ви не беше изпратен.'));
    }

    return withResolvedPollMedia(await response.json());
}


export interface PollStatistics {
    total_participants: number;
    total_answers: number;
    correct_answers: number;
    leaderboard: Array<{
        id: number;
        username: string;
        correct_answers: number;
        site_role: SiteRole;
    }>;
}

export async function linkGoogleAccount(credential: string, currentPassword: string): Promise<{ detail: string }> {
    const response = await apiRequest('/api/auth/google/link/', {
        method: 'POST',
        body: JSON.stringify({ credential, current_password: currentPassword }),
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Профилът не беше свързан с Google.'));
    }

    return response.json();
}

export async function getPollStatistics(): Promise<PollStatistics> {
    const response = await apiRequest(`/api/poll/statistics/`, { method: 'GET' });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Не можаха да се заредят статистиките на анкетата.'
        ));
    }

    return response.json();
}


export interface ContactFormData {
    name: string;
    email: string;
    message: string;
    reason: string;
}

export async function submitContactForm(data: ContactFormData): Promise<{ detail: string }> {
    const response = await apiRequest(`/api/contact/`, {
        method: 'POST',
        body: JSON.stringify(data),
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Съобщението ви не беше изпратено.'));
    }

    return response.json();
}


export interface Notification {
  id: number;
  text: string;
  html_text: string;
  enabled: boolean;
  created_at: string;
  category: string;
  action_url: string;
  is_gamification: boolean;
  is_read: boolean;
  read_at: string | null;
  important: boolean;
  expires_at: string | null;
  is_archived: boolean;
  archived_at: string | null;
  is_auto_archived: boolean;
  can_restore: boolean;
}

export type NotificationChannel = 'official' | 'updates' | 'gamification';

export interface NotificationTarget {
    available: boolean;
    action_url: string;
    detail: string;
}

export async function getNotificationTarget(id: string): Promise<NotificationTarget> {
    const response = await apiRequest(`/api/notifications/${id}/target/`, { method: 'GET' });
    if (response.status === 404 || response.status === 410) {
        const data = await response.json().catch(() => ({})) as Partial<NotificationTarget>;
        return {
            available: false,
            action_url: '',
            detail: data.detail || 'Това съдържание вече не е налично.',
        };
    }
    if (!response.ok) {
        throw await createApiResponseError(
            response,
            'Известието не може да се отвори.',
        );
    }
    return response.json();
}

export async function getNotifications(options?: { archived?: boolean }): Promise<Notification[]> {
    const query = options?.archived ? '?archived=true' : '';
    const response = await apiRequest(`/api/notifications/${query}`, { method: 'GET' });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Не можаха да се заредят известията.'));
    }

    const data = await response.json();
    return normalizeArray<Notification>(data);
}

export async function archiveNotification(
    id: number,
): Promise<{ id: number; is_archived: boolean; archived_at: string }> {
    const response = await apiRequest(`/api/notifications/${id}/archive/`, { method: 'POST' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Известието не може да бъде архивирано.'));
    }
    return response.json();
}

export async function restoreNotification(
    id: number,
): Promise<{ id: number; is_archived: boolean; archived_at: null }> {
    const response = await apiRequest(`/api/notifications/${id}/archive/`, { method: 'DELETE' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Известието не може да бъде възстановено.'));
    }
    return response.json();
}

export async function archiveReadNotifications(
    channel?: NotificationChannel,
): Promise<{ archived: number }> {
    const response = await apiRequest('/api/notifications/archive-read/', {
        method: 'POST',
        body: JSON.stringify(channel ? { channel } : {}),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Прочетените известия не могат да бъдат архивирани.'));
    }
    return response.json();
}

export async function markNotificationRead(id: number): Promise<{ id: number; read_at: string }> {
    const response = await apiRequest(`/api/notifications/${id}/read/`, { method: 'POST' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Известието не можа да се отбележи като прочетено.'));
    }
    return response.json();
}

export async function markAllNotificationsRead(
    channel?: NotificationChannel,
): Promise<{ marked_read: number }> {
    const response = await apiRequest('/api/notifications/read-all/', {
        method: 'POST',
        body: JSON.stringify(channel ? { channel } : {}),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Известията не можаха да се отбележат като прочетени.'));
    }
    return response.json();
}

export interface NotificationPreferences {
    general_enabled: boolean;
    points_enabled: boolean;
    levels_enabled: boolean;
    badges_enabled: boolean;
    missions_enabled: boolean;
    rewards_enabled: boolean;
    posts_enabled: boolean;
    events_enabled: boolean;
    polls_enabled: boolean;
    memes_enabled: boolean;
    changelog_enabled: boolean;
    comment_replies_enabled: boolean;
    submissions_enabled: boolean;
    mission_available_enabled: boolean;
    security_enabled: boolean;
    updated_at: string;
}

export async function getNotificationPreferences(): Promise<NotificationPreferences> {
    const response = await apiRequest('/api/notifications/preferences/', { method: 'GET' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Настройките за известия не могат да бъдат заредени.'));
    }
    return response.json();
}

export async function updateNotificationPreferences(
    values: Partial<Omit<NotificationPreferences, 'updated_at'>>,
): Promise<NotificationPreferences> {
    const response = await apiRequest('/api/notifications/preferences/', {
        method: 'PATCH',
        body: JSON.stringify(values),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Настройките за известия не могат да бъдат запазени.'));
    }
    return response.json();
}

export interface PushConfig {
    enabled: boolean;
    public_key: string;
}

export interface PushSubscriptionPayload {
    endpoint: string;
    p256dh: string;
    auth: string;
    management_token?: string;
    general_enabled?: boolean;
    posts_enabled?: boolean;
    events_enabled?: boolean;
    polls_enabled?: boolean;
    memes_enabled?: boolean;
    changelog_enabled?: boolean;
}

export interface PushDevicePreferences {
    general_enabled: boolean;
    posts_enabled: boolean;
    events_enabled: boolean;
    polls_enabled: boolean;
    memes_enabled: boolean;
    changelog_enabled: boolean;
}

export interface PushSubscriptionStatus {
    subscribed: boolean;
    linked_to_account?: boolean;
    management_token?: string;
    preferences?: PushDevicePreferences;
}

export async function getPushConfig(): Promise<PushConfig> {
    const response = await apiRequest('/api/push/config/', { method: 'GET' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Не можа да се провери дали известията са включени.'));
    }
    return response.json();
}

export async function savePushSubscription(values: PushSubscriptionPayload): Promise<PushSubscriptionStatus> {
    const response = await apiRequest('/api/push/subscription/', {
        method: 'POST',
        body: JSON.stringify(values),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Известията на това устройство не бяха включени.'));
    }
    return response.json();
}

export async function getPushSubscriptionStatus(
    endpoint: string,
    managementToken?: string,
): Promise<PushSubscriptionStatus> {
    const response = await apiRequest(
        `/api/push/subscription/?endpoint=${encodeURIComponent(endpoint)}`,
        {
            method: 'GET',
            headers: managementToken ? { 'X-Push-Management-Token': managementToken } : undefined,
        },
    );
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Не можа да се провери дали известията на това устройство са включени.'));
    }
    return response.json();
}

export async function deletePushSubscription(endpoint: string, managementToken?: string): Promise<void> {
    const response = await apiRequest('/api/push/subscription/', {
        method: 'DELETE',
        headers: managementToken ? { 'X-Push-Management-Token': managementToken } : undefined,
        body: JSON.stringify({ endpoint }),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Известията на това устройство не бяха изключени.'));
    }
}

export async function detachPushSubscription(
    endpoint: string,
    managementToken?: string,
): Promise<PushSubscriptionStatus> {
    const response = await apiRequest('/api/push/subscription/', {
        method: 'POST',
        headers: managementToken ? { 'X-Push-Management-Token': managementToken } : undefined,
        body: JSON.stringify({ endpoint, detach: true }),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Известията на това устройство не можаха да се отделят от профила.'));
    }
    return response.json();
}

export type GlobalSearchResultKind = 'page' | 'question' | 'post' | 'event' | 'song' | 'meme';

export interface GlobalSearchResult {
    kind: GlobalSearchResultKind;
    id: number;
    title: string;
    description: string;
    url: string;
    image_url: string;
    meta: string;
}

export interface GlobalSearchResponse {
    query: string;
    results: GlobalSearchResult[];
    /** False when nothing has all the words and this is only what is nearest. */
    exact?: boolean;
}

export async function globalSearch(query: string): Promise<GlobalSearchResponse> {
    const response = await apiRequest(`/api/search/?q=${encodeURIComponent(query)}`, { method: 'GET' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Търсенето не успя.'));
    }
    const data = await response.json() as GlobalSearchResponse;
    return {
        ...data,
        results: data.results.map((result) => ({
            ...result,
            image_url: resolveApiUrl(result.image_url),
        })),
    };
}

export interface AssistantSource {
    title: string;
    url: string;
}

export interface AssistantTurn {
    role: 'user' | 'assistant';
    content: string;
}

/** Where an answer came from: the site's rules (no AI), the AI model, or nobody knew. */
export type AssistantAnswerSource = 'rule' | 'ai' | 'none';

export interface AssistantReply {
    answer: string;
    sources: AssistantSource[];
    answer_source: AssistantAnswerSource;
    /** Saved conversation of a logged-in user. */
    conversation_id?: number;
    /** Short-lived pass for anonymous visitors so Turnstile is not asked on every question. */
    ai_session?: string;
}

export interface AssistantQuestion {
    question: string;
    /** Only for anonymous visitors; logged-in users continue `conversation_id` on the server. */
    history?: AssistantTurn[];
    conversation_id?: number | null;
    turnstile_token?: string;
    ai_session?: string;
}

export interface AssistantConversationSummary {
    id: number;
    title: string;
    updated_at: string;
}

export interface AssistantStoredMessage {
    id: number;
    role: 'user' | 'assistant';
    content: string;
    answer_source: AssistantAnswerSource | '';
    sources: AssistantSource[];
    created_at: string;
}

export interface AssistantConversationDetail extends AssistantConversationSummary {
    messages: AssistantStoredMessage[];
}

const asAnswerSource = (value: unknown): AssistantAnswerSource => (
    value === 'rule' || value === 'ai' ? value : 'none'
);

const asSources = (value: unknown): AssistantSource[] => (
    Array.isArray(value)
        ? value.filter((source): source is AssistantSource => (
            typeof source?.title === 'string' && typeof source?.url === 'string'
        ))
        : []
);

/** The user's saved assistant conversations, newest first (empty for older backends). */
export async function getAssistantConversations(): Promise<AssistantConversationSummary[]> {
    const response = await apiRequest('/api/ai/conversations/', { method: 'GET' });
    if (response.status === 404) return [];
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Историята с асистента не може да се зареди.'));
    }
    return normalizeArray<AssistantConversationSummary>(await response.json());
}

export async function getAssistantConversation(id: number): Promise<AssistantConversationDetail> {
    const response = await apiRequest(`/api/ai/conversations/${id}/`, { method: 'GET' });
    if (!response.ok) {
        throw await createApiResponseError(response, 'Разговорът не може да се зареди.');
    }
    const data = await response.json() as AssistantConversationDetail;
    return {
        ...data,
        messages: (data.messages || []).map((message) => ({
            ...message,
            answer_source: message.role === 'assistant' ? asAnswerSource(message.answer_source) : '',
            sources: asSources(message.sources),
        })),
    };
}

export async function deleteAssistantConversation(id: number): Promise<void> {
    const response = await apiRequest(`/api/ai/conversations/${id}/`, { method: 'DELETE' });
    if (!response.ok && response.status !== 404) {
        throw new Error(await getApiErrorMessage(response, 'Разговорът не може да се изтрие.'));
    }
}

/**
 * Asks the AI assistant. Throws ApiResponseError with `code` such as
 * `turnstile_required`, `ai_daily_limit`, `ai_disabled` or `ai_unavailable`.
 */
export async function askAssistant(body: AssistantQuestion): Promise<AssistantReply> {
    const response = await apiRequest('/api/ai/assistant/', {
        method: 'POST',
        body: JSON.stringify(body),
    });
    if (!response.ok) {
        throw await createApiResponseError(response, 'Асистентът не можа да отговори.');
    }
    const data = await response.json() as Partial<AssistantReply>;
    return {
        answer: typeof data.answer === 'string' ? data.answer : '',
        sources: asSources(data.sources),
        // Older backends do not say; their answers always came from the AI.
        answer_source: data.answer_source === undefined ? 'ai' : asAnswerSource(data.answer_source),
        conversation_id: typeof data.conversation_id === 'number' ? data.conversation_id : undefined,
        ai_session: typeof data.ai_session === 'string' ? data.ai_session : undefined,
    };
}

export interface Event {
    id: number;
    title: string;
    start_datetime: string; // ISO string
    end_datetime: string | null; // ISO string
    location: string;
    category: string;
    description: string;
    attendees_text: string;
    published: boolean;
    created_at: string;
    /** It stays in the calendar, but it will not take place. */
    cancelled?: boolean;
    /** The news about it, once it is on the site. */
    post?: { id: number; title: string } | null;
}

export async function getEvents(): Promise<Event[]> {
    const response = await apiRequest(`/api/events/`, { method: 'GET' });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Не можаха да се заредят събитията.'));
    }

    const data = await response.json();
    return normalizeArray<Event>(data);
}

export interface TermsOfServiceContent {
    content: string;
    date: string;
}

export async function getTermsOfService(): Promise<TermsOfServiceContent | null> {
    try {
        const response = await apiRequest('/api/terms-of-service/', { method: 'GET' });

        if (!response.ok) {
            if (response.status === 404) {
                console.warn('Не са намерени Условия за ползване.');
                return null;
            }
            throw new Error(await getApiErrorMessage(
                response,
                'Не можаха да се заредят Условията за ползване.'
            ));
        }
        

        const data: TermsOfServiceContent = await response.json();
        return data;

    } catch (error) {
        console.error('Грешка при комуникация с API за Условия за ползване:', error);
        throw error;
    }
}

export interface RegisterCredentials {
    username: string;
    password: string;
    password2: string;
    email: string;
    first_name: string; // Added first_name
    last_name: string;  // Added last_name
    captcha_answer: string;
}

export interface RegistrationResponse {
    username: string;
    email: string;
    verification_required: boolean;
    email_sent: boolean;
    auto_verified: boolean;
    email_failure_reason?: "daily_quota_exceeded" | "monthly_quota_exceeded" | "rate_limit_exceeded" | "service_unavailable" | "delivery_failed" | null;
    detail: string;
}

export async function register(credentials: RegisterCredentials): Promise<RegistrationResponse> {
    const API_URL = `${API_BASE_URL}/api/auth/register/`;

    try {
        const response = await siteFetch(API_URL, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(credentials),
        });

        if (!response.ok) {
            throw new Error(await getApiErrorMessage(response, 'Регистрацията не успя.'));
        }

        const data: RegistrationResponse = await response.json();
        return data;

    } catch (error) {
        console.error('Грешка при извикване на API за регистрация:', error);
        throw error;
    }
}

export async function resendVerificationEmail(email: string): Promise<{ detail: string }> {
    const response = await siteFetch(`${API_BASE_URL}/api/auth/verify-email/resend/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email }),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Писмото за потвърждение не беше изпратено.',
        ));
    }
    return response.json();
}

export interface PrivacyPolicyContent {
    content: string;
    date: string;
}

export async function getPrivacyPolicy(): Promise<PrivacyPolicyContent | null> {
    try {
        const response = await apiRequest('/api/privacy-policy/', { method: 'GET' });

        if (!response.ok) {
            if (response.status === 404) {
                console.warn('Не е намерена Политика за поверителност.');
                return null;
            }
            throw new Error(await getApiErrorMessage(
                response,
                'Не можа да се зареди Политиката за поверителност.'
            ));
        }

        const data: PrivacyPolicyContent = await response.json();
        return data;

    } catch (error) {
        console.error('Грешка при комуникация с API за Политика за поверителност:', error);
        throw error;
    }
}

export interface BellSongSuggestionData {
    link: string;
    slot: string;
    note: string;
    title: string;
}

export async function submitBellSongSuggestion(data: BellSongSuggestionData): Promise<{ detail: string }> {
    try {
        const response = await apiRequest(`/api/bell-song-suggestions/submit/`, {
            method: 'POST',
            body: JSON.stringify(data),
        });

        if (!response.ok) throw await createApiResponseError(response, 'Предложението ви не беше изпратено.');

        return response.json();
    } catch (error) {
        console.error('Грешка при извикване на API за предложение на звънец песен:', error);
        throw error;
    }
}

export interface ApprovedSong {
    id: number;
    link: string;
    slot: string;
    note: string;
    title: string;
    status: string;
    submitted_at: string;
    user_username: string | null;
    user_hidden?: boolean;
    votes: number;
    has_voted: boolean;
    /** Why it was refused; only its person sees it. */
    refusal?: string;
    /** The day from which it plays in the school, or null. */
    playing_since?: string | null;
}

export async function getApprovedSongs(): Promise<ApprovedSong[]> {
    const response = await apiRequest(`/api/approved-songs/`, { method: 'GET' });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Не можаха да се заредят песни за гласуване.'
        ));
    }

    const data = await response.json();
    return normalizeArray<ApprovedSong>(data);
}

export interface Meme {
    id: number;
    title: string;
    image_url: string;
    user_username: string | null;
    user_hidden?: boolean;
    created_at: string;
    status: "pending" | "approved" | "rejected";
    /** Why it was refused; only its person sees it. */
    refusal?: string;
    votes: number;
    has_voted: boolean;
    /** Monday of the meme's week (YYYY-MM-DD). Missing on older backends. */
    week_start?: string | null;
    /** Voting is open only for memes of the running week. */
    is_current_week?: boolean;
}

export interface MemeWeekSummary {
    week_start: string;
    meme_count: number;
    winner: Meme | null;
    winner_votes: number;
}

export interface MemeWeeksResponse {
    current_week_start: string | null;
    voting_ends_at: string | null;
    results: MemeWeekSummary[];
    has_more: boolean;
}

export interface MemeWinner {
    week_start: string;
    winner_votes: number;
    winner: Meme;
}

export interface MemeSubmission {
    title: string;
    image: File;
}

/** Memes of the running week, or of a past week when `week` (YYYY-MM-DD) is given. */
export async function getMemes(week?: string): Promise<Meme[]> {
    const query = week ? `?week=${encodeURIComponent(week)}` : '';
    const response = await apiRequest(`/api/memes/${query}`, { method: 'GET' });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Меметата не можаха да се заредят.'));
    }

    const data = await response.json();
    return normalizeArray<Meme>(data).map(withResolvedMemeImage);
}

/** Closed weeks with their winners, newest first. Empty on older backends. */
export async function getMemeWeeks(before?: string): Promise<MemeWeeksResponse> {
    const query = before ? `?before=${encodeURIComponent(before)}` : '';
    const response = await apiRequest(`/api/memes/weeks/${query}`, { method: 'GET' });
    if (response.status === 404) {
        return { current_week_start: null, voting_ends_at: null, results: [], has_more: false };
    }
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Не можа да се зареди архивът с мемета.'));
    }
    const data = await response.json() as MemeWeeksResponse;
    return {
        ...data,
        results: (data.results || []).map((week) => ({
            ...week,
            winner: week.winner ? withResolvedMemeImage(week.winner) : null,
        })),
    };
}

/** The latest weekly winner, or null when there is none yet. */
export async function getMemeWinner(): Promise<MemeWinner | null> {
    const response = await apiRequest('/api/memes/winner/', { method: 'GET' });
    if (response.status === 404) return null;
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Не можа да се зареди мемето на седмицата.'));
    }
    const data = await response.json() as Partial<MemeWinner>;
    if (!data.winner || !data.week_start) return null;
    return {
        week_start: data.week_start,
        winner_votes: data.winner_votes ?? data.winner.votes,
        winner: withResolvedMemeImage(data.winner),
    };
}

export async function submitMeme(data: MemeSubmission): Promise<Meme> {
    const formData = new FormData();
    formData.append('title', data.title);
    formData.append('image', data.image);

    const response = await apiRequest(`/api/memes/`, {
        method: 'POST',
        body: formData,
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Мемето не беше изпратено.'));
    }

    return withResolvedMemeImage(await response.json());
}

export async function voteForMeme(memeId: number): Promise<Meme> {
    const response = await apiRequest(`/api/memes/${memeId}/vote/`, {
        method: 'POST',
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Гласът ви не беше записан.'));
    }

    return withResolvedMemeImage(await response.json());
}

export async function voteForSong(songId: number): Promise<ApprovedSong> {
    const response = await apiRequest(`/api/songs/${songId}/vote/`, {
        method: 'POST',
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Гласът ви не беше записан.'));
    }

    return response.json();
}

export interface ConsentRecordData {
    consent_status: 'INFORMED' | 'ACCEPTED' | 'REJECTED';
    policy_version: string; // e.g., 'v1.0'
    analytical_accepted?: boolean;
    marketing_accepted?: boolean;
}

export async function recordConsent(data: ConsentRecordData): Promise<{ detail?: string }> {
    const response = await apiRequest(`/api/consent/`, {
        method: 'POST',
        body: JSON.stringify(data),
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Изборът ви за бисквитките не беше записан.'));
    }

    return response.json();
}

export async function getLatestPrivacyPolicyVersion(): Promise<string | null> {
    try {
        const policy = await getPrivacyPolicy();
        return policy ? policy.date : null;
    } catch (error) {
        console.error('Грешка при извличане на последната версия на политиката за поверителност:', error);
        return null;
    }
}

export async function checkUsername(username: string): Promise<{ is_available: boolean }> {
  try {
    const response = await apiRequest(`/api/auth/check-username/?username=${encodeURIComponent(username)}`, { method: 'GET' });
    if (!response.ok) {
      throw new Error(await getApiErrorMessage(response, 'Не можа да се провери дали името е свободно.'));
    }
    return response.json();
  } catch (error) {
    console.error('Грешка при проверка на потребителско име:', error);
    throw error;
  }
}

/** `person`: who is registering, because a password like the name or the e-mail is refused. */
export async function validatePassword(password: string, person: PasswordOwner = {}): Promise<{ is_valid: boolean; errors?: string[] }> {
  try {
    const response = await apiRequest('/api/auth/validate-password/', {
      method: 'POST',
      body: JSON.stringify({ password, ...person }),
    });
    if (response.ok) {
        return { is_valid: true };
    }
    // A 400 means that the password does not meet the rules; show those rules inline.
    if (response.status === 400) {
        const errorData = await response.json().catch(() => null) as ApiErrorPayload | null;
        const errors = errorData ? errorValueToText(errorData.errors ?? errorData) : [];
        return { is_valid: false, errors: errors.length ? errors : ['Тази парола не може да се използва. Опитайте с друга.'] };
    }
    throw new Error(await getApiErrorMessage(response, 'Паролата не можа да се провери.'));
  } catch (error) {
    console.error('Грешка при валидация на парола:', error);
    throw error;
  }
}

export type PasswordOwner = Partial<Record<"username" | "email" | "first_name" | "last_name", string>>;

export interface SiteStatus {
    maintenance_mode: boolean;
    enable_bell_suggestions: boolean;
    /** The PDF uploaded in the settings; empty means the one that comes with the site. */
    bell_rules?: string;
    enable_weekly_poll: boolean;
    enable_meme_of_the_week: boolean;
    enable_user_registration: boolean;
    enable_program_page: boolean;
    enable_comments: boolean;
    enable_push_prompt: boolean;
    enable_install_prompt: boolean;
    /** The biggest picture for a meme. */
    meme_max_mb: number;
    header_logo?: HeaderLogo | null;
    /** Effective AI switches (main admin switch + feature switch + server keys). */
    ai_summaries_enabled?: boolean;
    ai_assistant_enabled?: boolean;
    /** Another value means that somebody has changed the texts of the site. */
    content_version?: string;
    /** For the whole school. It is about its own `date` only: a kept answer can be from yesterday. */
    school_day?: SchoolDay;
}

// ---------- „Сайт“ in the admin: texts, pages from blocks, preview and the pencil ----------

export interface SiteContentChanges {
    version: string;
    changes: SiteChanges;
    /** Pages in the menus that cannot be opened now. */
    hidden?: string[];
    /** Pages of the site with blocks from the team above or below them. */
    around?: string[];
}

export async function getSiteContent(): Promise<SiteContentChanges> {
    const response = await siteFetch(apiUrl('/api/site-content/'));
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Текстовете на сайта не се заредиха.'));
    return response.json();
}

/** The accepted changes of the code and the days of work, as the server read them from GitHub. */
export interface CodeActivity {
    repository: string;
    commits: number;
    merged: number;
    days_of_work: number;
    /** A Monday; `days` has the changes of each day from it until today. */
    from: string;
    days: number[];
    changes: { number: number; title: string; translated: boolean; author: string; at: string; added: number; removed: number; files: number }[];
    languages: { name: string; share: number }[];
}

/** Nothing, when it is switched off or GitHub has not been read yet. */
export async function getCodeActivity(): Promise<CodeActivity | null> {
    const response = await siteFetch(apiUrl('/api/code-activity/'));
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Промените от GitHub не се заредиха.'));
    const data = await response.json();
    return data.repository ? data : null;
}

export type PageBlock =
    /** In the blocks around a page of the site: the page itself. */
    | { type: 'itself' }
    | { type: 'text'; text: string }
    | { type: 'images'; items: { id: number; url: string; thumbnail: string; text: string }[] }
    | { type: 'video'; items: PostVideo[] }
    | { type: 'files'; items: { id: number; url: string; name: string; size: number }[] }
    | { type: 'button'; label: string; link: string }
    | { type: 'columns'; rows: { title: string; picture: string; text: string }[] }
    | { type: 'questions'; title: string; rows: { question: string; answer: string }[] }
    | { type: 'timeline'; rows: { when: string; title: string; text: string }[] }
    | { type: 'people'; rows: { name: string; role: string; picture: string; text: string }[] }
    | { type: 'countdown'; title: string; date: string; after: string }
    | { type: 'map'; place: { address: string; lat: number; lon: number } }
    | PageFormBlock;

export interface PageFormQuestion {
    key: string;
    label: string;
    kind: 'short' | 'long' | 'email' | 'phone' | 'choice' | 'many' | 'yes';
    options: string[];
    required: boolean;
}

export interface PageFormBlock {
    type: 'form';
    key: string;
    title: string;
    text: string;
    questions: PageFormQuestion[];
    button: string;
    thanks: string;
    closes: string;
    who: 'all' | 'members';
    keep: string;
    state: 'open' | 'closed' | 'full';
}

export type PageFormAnswers = Record<string, string | string[] | boolean>;

/** What has to be put right: the whole form, or some of its questions. */
export class PageFormError extends Error {
    constructor(message: string, readonly fields: Record<string, string> = {}, readonly refused = false) { super(message); }
}

/** The name of a page in the addresses of the server: the first page has one too. */
export const pageSlug = (path: string) => path.replace(/^\/+|\/+$/g, '') || 'home';

export async function sendPageForm(path: string, key: string, answers: PageFormAnswers, website: string): Promise<void> {
    const response = await apiRequest(`/api/pages/${encodeURIComponent(pageSlug(path))}/form/${key}/`, { method: 'POST', body: JSON.stringify({ answers, website }) });
    if (response.ok) return;
    const problem = await response.clone().json().catch(() => null) as { fields?: Record<string, string>; refused?: boolean } | null;
    throw new PageFormError(await getApiErrorMessage(response, 'Отговорите не се изпратиха.'), problem?.fields, problem?.refused);
}

export interface SitePage {
    id?: number;
    path: string;
    title: string;
    label: string;
    text: string;
    art: SiteArtName;
    picture: string;
    blocks: PageBlock[];
}

/** A page made in the admin, or null when there is no such page. */
export async function getSitePage(slug: string): Promise<SitePage | null> {
    const response = await apiRequest(`/api/pages/${encodeURIComponent(slug)}/`);
    if (response.status === 404) return null;
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Страницата не се зареди.'));
    return response.json();
}

export interface Preview {
    kind: 'post' | 'page';
    post?: Post;
    page?: SitePage;
    sent_by: string;
    expires_at: string;
    approved?: boolean;
    can_approve?: boolean;
    /** The post is on the site already; this is how it will be with a change that waits. */
    change?: boolean;
    /** What is on the screen: nobody approves something that was changed meanwhile. */
    version?: string;
}

const readPreview = async (response: Response): Promise<Preview | null> => {
    if (response.status === 404) return null;
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Прегледът не се зареди.'));
    const preview: Preview = await response.json();
    return preview.post ? { ...preview, post: withResolvedPostMedia(preview.post) } : preview;
};

/** A draft on its secret address, or null when the address has expired. */
export const getPreview = async (key: string) => readPreview(await apiRequest(`/api/preview/${encodeURIComponent(key)}/`));
export const approvePreview = async (key: string, version?: string) => readPreview(await apiRequest(`/api/preview/${encodeURIComponent(key)}/`, { method: 'POST', body: JSON.stringify({ version }) }));

/** Somebody else has changed the same text; `value` is what is on the site now. */
export class PencilConflict extends Error {
    constructor(message: string, readonly value: string) {
        super(message);
    }
}

/** Answers with the text as the site keeps it. `waiting`: an editor has to approve the new one first, so the old one stays. */
export async function changeWithPencil(change: { target: string; path: TextPath; before: string; value: string }): Promise<{ value: string; waiting: boolean }> {
    const response = await apiRequest('/api/pencil/', { method: 'POST', body: JSON.stringify(change) });
    if (response.status === 409) {
        const { detail, value } = await response.json() as { detail: string; value: string };
        throw new PencilConflict(`${detail} „${value}“`, value);
    }
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Текстът не се запази. Опитай пак.'));
    const { value, waiting = false } = await response.json() as { value: string; waiting?: boolean };
    return { value, waiting };
}

/** `gone` and `came`: what the change after it took away and added, for the texts that are too long to be read in a list. */
export interface EarlierText { when: string; who: string; text: string; gone: string; came: string }

/** What stood in this place before the last changes, the newest first. */
export async function getEarlierTexts(target: string, path: TextPath): Promise<EarlierText[]> {
    const response = await apiRequest(`/api/pencil/?${new URLSearchParams({ target, path: JSON.stringify(path) })}`);
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Предишните текстове не се заредиха.'));
    return response.json();
}

export type HeaderLogoEffect =
    | 'none' | 'snow' | 'leaves' | 'petals' | 'hearts' | 'confetti'
    | 'stars' | 'balloons' | 'martenitsa' | 'tricolor' | 'bats' | 'eggs' | 'letters';

export interface HeaderLogo {
    image_url: string;
    static_image_url: string | null;
    greeting: string;
    alt: string;
    effect: HeaderLogoEffect;
}

export interface ProgramScheduleResponse {
    classes: string[];
    headers: string[];
    rows: Array<Record<string, string>>;
    /** Whether each grade has lessons today: {"11": …}. */
    days?: Record<string, SchoolDay>;
}

export async function getProgramSchedule(): Promise<ProgramScheduleResponse> {
    const response = await apiRequest('/api/program/', { method: 'GET' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Не можа да се зареди учебната програма.'));
    }
    return response.json();
}

export async function getSiteStatus(): Promise<SiteStatus> {
    try {
        const response = await apiRequest(`/api/site-status/`, { method: 'GET' });

        if (!response.ok) {
            console.error('HTTP грешка при извличане на статуса на сайта:', response.status);
            // Don't return maintenance mode here, let the error be handled by throwing
            throw new Error(await getApiErrorMessage(
                response,
                'Настройките на сайта не можаха да се заредят.'
            ));
        }

        return response.json();
    } catch (error) {
        console.error('Грешка при извличане на статуса на сайта:', error);
        // Re-throw the error so that useQuery can catch it and set isError to true
        throw error;
    }
}

export interface ChangelogEntry {
  content: string;
  updated_at: string;
}

export async function getChangelog(): Promise<ChangelogEntry[]> {
    try {
        const response = await apiRequest(`/api/changelog/`, { method: 'GET' });

        if (!response.ok) {
            if (response.status === 404) return []; // No changelog is not an error
            throw new Error(await getApiErrorMessage(
                response,
                'Историята на промените не можа да се зареди.'
            ));
        }

        const data = await response.json();
        return normalizeArray<ChangelogEntry>(data);
    } catch (error) {
        console.error('API communication error for changelog:', error);
        throw error;
    }
}

/** How somebody shows that it is really them: the password, or the window of Google for those without one. */
export interface Proof { current_password?: string; google_credential?: string }

export interface PasswordChangeData extends Proof {
    new_password: string;
    new_password_confirm: string;
}

export interface UsernameChangeData {
    current_password: string;
    new_username: string;
}

export async function changeUsername(data: UsernameChangeData): Promise<{ status: string; user: User }> {
    const response = await apiRequest(`/api/auth/profile/change-username/`, {
        method: 'PUT',
        body: JSON.stringify(data),
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Потребителското име не беше сменено.'
        ));
    }

    const answer = await response.json() as { status: string; user: User };
    return { ...answer, user: withResolvedUserAvatar(answer.user) };
}

/** The other devices are signed out; this one gets a new session in the answer. */
export async function updateUserPassword(data: PasswordChangeData): Promise<{ status: string; access: string; refresh: string; user: User }> {
    const response = await apiRequest(`/api/auth/profile/change-password/`, { method: 'PUT', body: JSON.stringify(data) });
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Паролата не беше сменена.'));
    const answer = await response.json() as { status: string; access: string; refresh: string; user: User };
    return { ...answer, user: withResolvedUserAvatar(answer.user) };
}

/** `waits`: a new address whose letter is not opened yet; until then the old one stays. */
export interface EmailState { email: string; waits: string; until: string | null }

const askAboutEmail = async (init: RequestInit, problem: string): Promise<EmailState> => {
    const response = await apiRequest('/api/auth/profile/email/', init);
    if (!response.ok) throw new Error(await getApiErrorMessage(response, problem));
    return response.json();
};
export const getEmailState = () => askAboutEmail({ method: 'GET' }, 'Имейлът не се зареди.');
export const changeEmail = (data: Proof & { new_email: string }) => askAboutEmail({ method: 'POST', body: JSON.stringify(data) }, 'Имейлът не беше сменен.');
export const keepOldEmail = () => askAboutEmail({ method: 'DELETE' }, 'Не стана. Опитайте пак.');

/** The button on the page to which the letters about another e-mail lead. */
export async function pressEmailLetter(key: { new: string } | { old: string }): Promise<'changed' | 'returned' | 'taken' | 'invalid'> {
    const response = await siteFetch(`${API_BASE_URL}/api/auth/profile/email/letter/`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(key) });
    const { result } = await response.json() as { result?: 'changed' | 'returned' | 'taken' | 'invalid' };
    if (!result) throw new Error('Не стана. Опитайте пак след малко.');
    return result;
}

/** `letter`: whether a letter has been sent about it. */
export async function deactivateMyAccount(currentPassword: string): Promise<{ letter: boolean }> {
    const response = await apiRequest('/api/auth/profile/deactivate/', { method: 'POST', body: JSON.stringify({ current_password: currentPassword }) });
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Профилът не беше спрян.'));
    return response.json();
}

/** What deleting the account means for this person. */
export interface Leaving {
    /** False for those who have worked in the admin: another administrator deletes them. */
    may: boolean;
    /** To think it over. */
    days: number;
    needs_password: boolean;
    goes: Record<'points' | 'badges' | 'rewards' | 'conversations', number>;
    stays: Record<'comments' | 'memes' | 'songs' | 'posts', number>;
}

export async function getLeaving(): Promise<Leaving> {
    const response = await apiRequest('/api/auth/profile/delete/');
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Не видяхме какво има в профила ви.'));
    return response.json();
}

/** Hides the account now; the server deletes it for good on `delete_on`, unless the person signs in. */
export async function deleteMyAccount(proof: { current_password: string } | { word: string }): Promise<{ delete_on: string; letter: boolean }> {
    const response = await apiRequest('/api/auth/profile/delete/', { method: 'POST', body: JSON.stringify(proof) });
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Профилът не беше изтрит.'));
    return response.json();
}

/** „Не бях аз“ in a letter. */
export async function returnMyAccount(token: string): Promise<{ username: string }> {
    const response = await siteFetch(apiUrl('/api/auth/profile/return/'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token }) });
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Профилът не се върна.'));
    return response.json();
}

const resolveCurrentProfile = (data: CurrentProfileResponse): CurrentProfileResponse => ({
    user: withResolvedUserAvatar(data.user),
    avatar_options: {
        ...data.avatar_options,
        presets: data.avatar_options.presets.map((preset) => ({
            ...preset,
            url: resolveApiUrl(preset.url),
        })),
    },
    public_profile: data.public_profile || {
        bio: '',
        public_profile_enabled: true,
        show_email_on_profile: false,
        show_comments_on_profile: true,
    },
});

const resolveAvatarUpdate = (data: AvatarUpdateResponse): AvatarUpdateResponse => ({
    user: withResolvedUserAvatar(data.user),
});

export async function getCurrentProfile(): Promise<CurrentProfileResponse> {
    const response = await apiRequest('/api/profile/', { method: 'GET' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Профилът не може да бъде зареден.'
        ));
    }
    return resolveCurrentProfile(await response.json());
}

export async function updatePublicProfileSettings(
    settings: Partial<PublicProfileSettings>,
): Promise<PublicProfileSettings> {
    const response = await apiRequest('/api/profile/public-settings/', {
        method: 'PATCH',
        body: JSON.stringify(settings),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Настройките за публичния профил не могат да бъдат запазени.',
        ));
    }
    return response.json();
}

export async function uploadProfileAvatar(file: File): Promise<AvatarUpdateResponse> {
    const formData = new FormData();
    formData.append('avatar', file);
    const response = await apiRequest('/api/profile/avatar/', {
        method: 'PUT',
        body: formData,
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Профилната снимка не може да бъде качена.'
        ));
    }
    return resolveAvatarUpdate(await response.json());
}

export async function selectProfileAvatarPreset(presetId: string): Promise<AvatarUpdateResponse> {
    const response = await apiRequest('/api/profile/avatar/', {
        method: 'PUT',
        body: JSON.stringify({ preset_id: presetId }),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Готовият аватар не може да бъде избран.'
        ));
    }
    return resolveAvatarUpdate(await response.json());
}

export async function resetProfileAvatar(): Promise<AvatarUpdateResponse> {
    const response = await apiRequest('/api/profile/avatar/', {
        method: 'DELETE',
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Профилната снимка не може да бъде премахната.'
        ));
    }
    return resolveAvatarUpdate(await response.json());
}

export type BlogSessionStatus = 'active' | 'expired' | 'revoked';

export interface BlogLoginSession {
    id: string;
    auth_method: 'password' | 'google';
    auth_method_display: string;
    ip_address: string | null;
    network_operator: string;
    network_asn: number | null;
    device_label: string;
    created_at: string;
    last_seen_at: string;
    expires_at: string;
    revoked_at: string | null;
    revoked_reason: string;
    revoked_reason_display: string;
    status: BlogSessionStatus;
    is_current: boolean;
}

export async function getBlogLoginSessions(): Promise<BlogLoginSession[]> {
    const response = await apiRequest('/api/profile/sessions/', {
        method: 'GET',
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Историята на входовете не може да бъде заредена.'
        ));
    }
    return normalizeArray<BlogLoginSession>(await response.json());
}

export async function revokeBlogLoginSession(sessionId: string): Promise<{ detail: string }> {
    const response = await apiRequest(
        `/api/profile/sessions/${sessionId}/revoke/`,
        { method: 'POST' },
    );
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Сесията не може да бъде прекратена.'
        ));
    }
    return response.json();
}

export async function revokeOtherBlogLoginSessions(): Promise<{ detail: string; revoked_count: number }> {
    const response = await apiRequest(
        '/api/profile/sessions/revoke-others/',
        { method: 'POST' },
    );
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Другите сесии не могат да бъдат прекратени.'
        ));
    }
    return response.json();
}

export async function downloadMyPersonalData(): Promise<{ filename: string }> {
    const response = await apiRequest('/api/profile/export/', {
        method: 'GET',
        headers: { Accept: 'application/json' },
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Файлът с личните ви данни не беше направен.'
        ));
    }

    const disposition = response.headers.get('Content-Disposition') || '';
    const encodedMatch = disposition.match(/filename\*=UTF-8''([^;]+)/i);
    const plainMatch = disposition.match(/filename="?([^";]+)"?/i);
    let filename = `pgknma-personal-data-${new Date().toISOString().slice(0, 10)}.json`;
    if (encodedMatch?.[1]) {
        try {
            filename = decodeURIComponent(encodedMatch[1]);
        } catch {
            filename = encodedMatch[1];
        }
    } else if (plainMatch?.[1]) {
        filename = plainMatch[1];
    }

    const objectUrl = URL.createObjectURL(await response.blob());
    const anchor = document.createElement('a');
    anchor.href = objectUrl;
    anchor.download = filename;
    anchor.style.display = 'none';
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    return { filename };
}

export async function logoutCurrentBlogSession(): Promise<void> {
    const refreshToken = localStorage.getItem('refreshToken');
    if (!refreshToken) return;

    const logoutRequest = (refresh: string) => apiRequest('/api/auth/logout/', {
        method: 'POST',
        body: JSON.stringify({ refresh }),
    });

    let response = await logoutRequest(refreshToken);
    const rotatedRefreshToken = localStorage.getItem('refreshToken');
    if (
        response.status === 400
        && rotatedRefreshToken
        && rotatedRefreshToken !== refreshToken
    ) {
        response = await logoutRequest(rotatedRefreshToken);
    }
    if (!response.ok && response.status !== 401) {
        throw new Error(await getApiErrorMessage(
            response,
            'Сесията не можа да бъде прекратена на сървъра.'
        ));
    }
}

export async function getMySongSuggestions(): Promise<ApprovedSong[]> {
    const response = await apiRequest(`/api/my-content/songs/`, { method: 'GET' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Предложенията ви за песни не можаха да се заредят.'
        ));
    }
    const data = await response.json();
    return normalizeArray<ApprovedSong>(data);
}

export async function getMyMemes(): Promise<Meme[]> {
    const response = await apiRequest(`/api/my-content/memes/`, { method: 'GET' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Меметата ви не можаха да се заредят.'));
    }
    const data = await response.json();
    return normalizeArray<Meme>(data).map(withResolvedMemeImage);
}

export async function getMyComments(): Promise<Comment[]> {
    const response = await apiRequest(`/api/my-content/comments/`, { method: 'GET' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Коментарите ви не можаха да се заредят.'));
    }
    const data = await response.json();
    return normalizeArray<Comment>(data);
}

export async function editMyComment(commentId: number, content: string): Promise<Comment> {
    const response = await apiRequest(`/api/my-content/comments/${commentId}/`, { method: 'PATCH', body: JSON.stringify({ content }) });
    if (!response.ok) throw new Error(await getApiErrorMessage(response, 'Коментарът не беше поправен.'));
    return response.json();
}

export async function deleteMyComment(commentId: number): Promise<void> {
    const response = await apiRequest(`/api/my-content/comments/${commentId}/delete/`, {
        method: 'DELETE',
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Коментарът не беше изтрит.'));
    }
    // No content is returned on successful deletion
}

export async function deleteMySongSuggestion(songId: number): Promise<void> {
    const response = await apiRequest(`/api/my-content/songs/${songId}/delete/`, {
        method: 'DELETE',
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Предложението не беше изтрито.'
        ));
    }
}

export async function deleteMyMeme(memeId: number): Promise<void> {
    const response = await apiRequest(`/api/my-content/memes/${memeId}/delete/`, {
        method: 'DELETE',
    });

    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Мемето не беше изтрито.'));
    }
}

export interface GamificationLevel {
    number: number;
    title: string;
    icon: string;
    minimum_points: number;
}

export type GamificationBadgeRarity = 'common' | 'rare' | 'epic' | 'seasonal';

export interface GamificationBadge {
    slug: string;
    title: string;
    description: string;
    icon: string;
    rarity: GamificationBadgeRarity;
    hidden: boolean;
    points_reward: number;
    earned: boolean;
    awarded_at: string | null;
}

export interface PointTransaction {
    id: number;
    action: string;
    points: number;
    balance_after: number;
    description: string;
    source: 'activity' | 'badge' | 'admin' | 'reversal';
    created_at: string;
}

export interface MissionRequirementProgress {
    key: string;
    label: string;
    current: number;
    target: number;
    complete: boolean;
}

export interface GamificationMission {
    slug: string;
    title: string;
    description: string;
    start_date: string;
    end_date: string;
    reward_points: number;
    requirements: MissionRequirementProgress[];
    progress_percent: number;
    completed_at: string | null;
    rewarded_at: string | null;
}

export interface GamificationProfile {
    points: number;
    level: GamificationLevel | null;
    next_level: GamificationLevel | null;
    progress_percent: number;
    points_to_next: number;
    leaderboard_opt_in: boolean;
    badges: GamificationBadge[];
    recent_transactions: PointTransaction[];
    missions: GamificationMission[];
    rewards: PublicDigitalReward[];
}

export interface GamificationPointRule {
    action: string;
    title: string;
    points: number;
    daily_limit: number | null;
    active: boolean;
    note: string;
}

export interface CatalogBadge {
    slug: string;
    title: string;
    description: string;
    icon: string;
    rarity: GamificationBadgeRarity;
    points_reward: number;
    condition: string;
    ends_at: string | null;
}

export interface CatalogReward extends Pick<PublicDigitalReward, 'key' | 'title' | 'kind' | 'config'> {
    badges: CatalogBadge[];
}

export interface GamificationCatalog {
    levels: GamificationLevel[];
    point_rules: GamificationPointRule[];
    badges: CatalogBadge[];
    rewards: CatalogReward[];
}

export async function getGamificationCatalog(): Promise<GamificationCatalog> {
    const response = await apiRequest('/api/gamification/catalog/', { method: 'GET' });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(response, 'Правилата и наградите не могат да бъдат заредени.'));
    }
    return response.json();
}

export async function getGamificationProfile(): Promise<GamificationProfile> {
    const response = await apiRequest('/api/gamification/profile/', {
        method: 'GET',
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Прогресът ви не може да бъде зареден.',
        ));
    }
    return response.json();
}

export async function selectDigitalReward(
    rewardKey: string,
    selected: boolean,
): Promise<PublicDigitalReward> {
    const response = await apiRequest(
        `/api/gamification/rewards/${encodeURIComponent(rewardKey)}/select/`,
        {
            method: 'PATCH',
            body: JSON.stringify({ selected }),
        },
    );
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Наградата не може да бъде активирана.',
        ));
    }
    return response.json();
}

export interface LeaderboardEntry {
    rank: number;
    username: string;
    avatar_url: string | null;
    points: number;
    site_role: SiteRole;
    equipped_rewards: PublicDigitalReward[];
}

export interface LeaderboardSection {
    top: LeaderboardEntry[];
    current_user: LeaderboardEntry | null;
}

export interface GamificationLeaderboard {
    weekly: LeaderboardSection;
    monthly: LeaderboardSection;
    all_time: LeaderboardSection;
}

export async function getGamificationLeaderboard(): Promise<GamificationLeaderboard> {
    const response = await apiRequest('/api/gamification/leaderboard/', {
        method: 'GET',
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Класацията не може да бъде заредена.',
        ));
    }
    return response.json();
}

export async function updateLeaderboardPreference(
    leaderboardOptIn: boolean,
): Promise<{ leaderboard_opt_in: boolean }> {
    const response = await apiRequest('/api/gamification/preferences/', {
        method: 'PATCH',
        body: JSON.stringify({ leaderboard_opt_in: leaderboardOptIn }),
    });
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            'Настройката за класацията не може да бъде запазена.',
        ));
    }
    return response.json();
}

export async function recordGamificationActivity(
    action: 'post_read' | 'calendar_visit',
    options: { objectId?: number; engagementSeconds?: number } = {},
): Promise<void> {
    const response = await apiRequest('/api/gamification/activity/', {
        method: 'POST',
        body: JSON.stringify({
            action,
            object_id: options.objectId,
            engagement_seconds: options.engagementSeconds,
        }),
    });
    if (!response.ok && response.status !== 429) {
        throw new Error(await getApiErrorMessage(
            response,
            'Точките за това не бяха записани.',
        ));
    }
}

export interface PublicProfileUser {
    id: number;
    username: string;
    avatar_url: string | null;
    email: string | null;
    member_since: string;
    site_role: SiteRole;
}

export interface PublicProfileBadge {
    slug: string;
    title: string;
    description: string;
    icon: string;
    rarity: GamificationBadgeRarity;
    awarded_at: string;
}

export interface PublicDigitalReward {
    key: string;
    title: string;
    kind: 'avatar_frame' | 'profile_border' | 'profile_theme' | 'user_title' | 'special_icon';
    config: Record<string, unknown>;
    unlocked_at: string;
    selected: boolean;
}

export interface PublicProfileComment {
    id: number;
    post_id: number;
    post_title: string;
    content: string;
    created_at: string;
}

export interface PublicUserProfile {
    user: PublicProfileUser;
    is_owner: boolean;
    profile_is_public: boolean;
    email_is_public: boolean;
    comments_are_public: boolean;
    bio: string;
    level: GamificationLevel | null;
    points: number;
    badges: PublicProfileBadge[];
    rewards: PublicDigitalReward[];
    stats: {
        comments: number;
        approved_memes: number;
        approved_songs: number;
        poll_answers: number;
        badges: number;
        rewards: number;
    };
    recent_comments: PublicProfileComment[];
    comments_visible: boolean;
}

export async function getPublicUserProfile(username: string): Promise<PublicUserProfile> {
    const response = await apiRequest(
        `/api/users/${encodeURIComponent(username)}/profile/`,
        { method: 'GET' },
    );
    if (!response.ok) {
        throw new Error(await getApiErrorMessage(
            response,
            response.status === 404
                ? 'Профилът не съществува или е скрит.'
                : 'Профилът не може да бъде зареден.',
        ));
    }
    const data = await response.json() as PublicUserProfile;
    return {
        ...data,
        user: {
            ...data.user,
            avatar_url: resolveApiUrl(data.user.avatar_url) || null,
        },
    };
}
