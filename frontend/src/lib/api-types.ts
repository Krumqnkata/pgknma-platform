// Made by `python manage.py describe_api` in backend/ from the views themselves. Not by hand: a test compares it.

export type ActionEnum = "post_read" | "calendar_visit";

export type ActionKind = "share" | "video" | "video_end" | "gallery" | "search" | "search_empty" | "error" | "not_found" | "broken";

export interface ActionRequest {
  request_id: string;
  revision: number;
  action: Record<string, unknown>;
}

export interface ActivityRecorded {
  recorded: boolean;
  points_awarded: number;
  completed_mission_ids: number[];
}

export interface ApiDetailResponse {
  /** Съобщение с резултата или причината за грешката. */
  detail: string;
}

export interface ArchivedCount {
  archived: number;
}

export interface AssistantConversationDetail {
  id: number;
  title: string;
  updated_at: string;
  messages: AssistantStoredMessage[];
}

export interface AssistantConversationSummary {
  id: number;
  title: string;
  updated_at: string;
}

export interface AssistantReply {
  answer: string;
  sources: AssistantSource[];
  answer_source: "rule" | "ai" | "none";
  conversation_id?: number;
  message_id?: number;
  ai_session?: string;
}

export interface AssistantRequestRequest {
  question: string;
  history?: AssistantTurnRequest[];
  conversation_id?: number | null;
  turnstile_token?: string;
  ai_session?: string;
}

export interface AssistantSource {
  title: string;
  url: string;
}

export interface AssistantStoredMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  answer_source: "rule" | "ai" | "none" | "";
  sources: AssistantSource[];
  created_at: string;
}

export interface AssistantTurnRequest {
  role: RoleEnum;
  content: string;
}

export type AuthMethodEnum = "password" | "google" | "admin";

export interface AvatarOptions {
  max_upload_bytes: number;
  output_size: number;
  allowed_mime_types: string[];
  presets: AvatarPreset[];
}

export interface AvatarPreset {
  id: string;
  label: string;
  url: string;
}

export type AvatarSourceEnum = "initials" | "upload" | "preset" | "google";

export interface AvatarUpdateResponse {
  user: CurrentUser;
}

export type BadgeRarity = "common" | "rare" | "epic" | "seasonal";

export interface BellSongSuggestion {
  id: number;
  /** URL към песента в Spotify или YouTube. */
  link: string;
  /** Изберете кога да звучи песента. * `startClass` - Начало на час * `endClass` - Край на час * `beforeLunch` - Преди голямо междучасие * `afterLunch` - След голямо междучасие * `morning` - Сутрешен звънец * `special` - Специален повод */
  slot: SlotEnum;
  note: string | null;
  title: string;
  /** Статус на предложението (чакащо, одобрено, отхвърлено). * `pending` - Чакащо одобрение * `approved` - Одобрено * `rejected` - Отхвърлено */
  status: ReviewStatus;
  /** Вижда го само човекът, който го е пратил. */
  refusal: string;
  playing_since: string | null;
  /** Дата и час на изпращане на предложението. */
  submitted_at: string;
  user_username: string | null;
  user_hidden: boolean;
  /** Брой на гласовете за песента. */
  votes: number;
  has_voted: boolean;
}

export interface BellSongSuggestionRequest {
  /** URL към песента в Spotify или YouTube. */
  link: string;
  /** Изберете кога да звучи песента. * `startClass` - Начало на час * `endClass` - Край на час * `beforeLunch` - Преди голямо междучасие * `afterLunch` - След голямо междучасие * `morning` - Сутрешен звънец * `special` - Специален повод */
  slot?: SlotEnum;
  note?: string | null;
  title: string;
}

export interface BlogLoginSession {
  id: string;
  auth_method: AuthMethodEnum;
  auth_method_display: string;
  ip_address: string | null;
  network_operator: string;
  network_asn: number | null;
  device_label: string;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  revoked_at: string | null;
  revoked_reason: RevokedReasonEnum | "";
  /** Човеко-четимо описание на причината за прекратяване. */
  revoked_reason_display: string;
  /** Текущ статус: active, expired или revoked. */
  status: SessionStatus;
  /** Дали това е сесията на текущата API заявка. */
  is_current: boolean;
}

export interface BlogSessionRevokeOthersResponse {
  /** Съобщение с резултата или причината за грешката. */
  detail: string;
  /** Брой прекратени активни сесии. */
  revoked_count: number;
}

export interface BlogTokenObtainPairRequest {
  username: string;
  password: string;
}

export interface CatalogBadge {
  slug: string;
  title: string;
  description: string;
  icon: string;
  rarity: BadgeRarity;
  points_reward: number;
  condition: string;
  ends_at: string | null;
}

export interface CatalogReward {
  key: string;
  title: string;
  kind: RewardKind;
  config: Record<string, unknown>;
  badges: CatalogBadge[];
}

export type CategoryEnum = "Academic" | "Sports" | "Arts" | "Community" | "Holiday" | "Other";

export interface Changelog {
  /** Какво е ново или поправено. */
  content: string;
  /** Дата на последна редакция. */
  updated_at: string;
}

export interface CodeActivity {
  repository?: string;
  commits?: number;
  merged?: number;
  days_of_work?: number;
  from?: string;
  days?: number[];
  changes?: CodeChange[];
  languages?: CodeLanguage[];
}

export interface CodeChange {
  number: number;
  title: string;
  translated: boolean;
  author: string;
  at: string;
  added: number;
  removed: number;
  files: number;
}

export interface CodeLanguage {
  name: string;
  share: number;
}

export interface Comment {
  id: number;
  post_id: number;
  username: string | null;
  user_hidden: boolean;
  avatar_url: string | null;
  site_role: SiteRole | null;
  equipped_rewards: ShownReward[];
  content: string;
  /** Дата и час на създаване на коментара. */
  created_at: string;
  edited_at: string | null;
  /** An empty place: the comment is gone, its answers are not. */
  is_deleted: boolean;
  parent_id: number | null;
  parent_username: string | null;
  parent_site_role: SiteRole | null;
  reply_count: number;
}

export interface CommentRequest {
  content: string;
  /** Родителският коментар, ако този е отговор. */
  parent?: number | null;
}

export interface ConsentRecord {
  /** Статус на даденото съгласие. * `INFORMED` - Само необходимите (стар избор) * `ACCEPTED` - Приел всички * `REJECTED` - Само нужните */
  consent_status: ConsentStatusEnum;
  /** Версия на политиката за бисквитки, за която е дадено съгласието. */
  policy_version: string;
}

export interface ConsentRecordRequest {
  /** Статус на даденото съгласие. * `INFORMED` - Само необходимите (стар избор) * `ACCEPTED` - Приел всички * `REJECTED` - Само нужните */
  consent_status: ConsentStatusEnum;
  /** Версия на политиката за бисквитки, за която е дадено съгласието. */
  policy_version?: string;
}

export type ConsentStatusEnum = "INFORMED" | "ACCEPTED" | "REJECTED";

export interface ContactSubmissionRequest {
  /** Име на изпращача. */
  name: string;
  /** Имейл адрес на изпращача. */
  email: string;
  message: string;
  /** Както е избрана от списъка в „Сайт“ → „Контакти и долна част“. */
  reason: string;
}

export interface CurrentProfileResponse {
  user: CurrentUser;
  avatar_options: AvatarOptions;
  public_profile: PublicProfileSettings;
}

export interface CurrentUser {
  id: number;
  /** Задължително. 150 знака или по-малко. Букви, цифри и @/./+/-/_ . */
  username: string;
  email: string;
  has_password: boolean;
  /** Свързан ли е Google акаунт. */
  has_google: boolean;
  /** Докога и защо човекът не може да пише; null, когато може. */
  writing_stopped: WritingStop | null;
  avatar_url: string | null;
  avatar_source: AvatarSourceEnum;
  avatar_preset: string;
  email_verified: boolean;
  site_role: SiteRole | null;
  can_access_admin: boolean;
  equipped_rewards: ShownReward[];
}

export interface DeletionDay {
  delete_on: string | null;
  letter: boolean;
}

export interface DeletionPlan {
  may: boolean;
  days: number;
  needs_password: boolean;
  goes: Record<string, number>;
  stays: Record<string, number>;
}

export interface EarlierText {
  when: string;
  who: string;
  text: string;
  gone: string;
  came: string;
}

export interface EmailChangeRequest {
  new_email: string;
}

export type EmailFailureReasonEnum = "daily_quota_exceeded" | "monthly_quota_exceeded" | "rate_limit_exceeded" | "service_unavailable" | "delivery_failed";

export interface EmailState {
  email: string;
  waits: string;
  until: string | null;
}

export interface EmailVerificationResendRequestRequest {
  email: string;
}

export interface Event {
  id: number;
  post: EventPost | null;
  /** Име на събитието. */
  title: string;
  /** Кога започва събитието. */
  start_datetime: string;
  /** Кога приключва събитието (ако е приложимо). */
  end_datetime: string | null;
  /** Къде ще се проведе събитието. */
  location: string;
  /** Тип на събитието. * `Academic` - Академично * `Sports` - Спортно * `Arts` - Изкуства * `Community` - Общностно * `Holiday` - Празник * `Other` - Друго */
  category: CategoryEnum;
  /** Подробно описание на събитието. */
  description: string;
  /** Кой може да присъства (напр. 'Всички ученици', '8-12 клас'). */
  attendees_text: string;
  /** Отбележете, за да се показва събитието на сайта. */
  published: boolean;
  /** Остава в календара като отменено и всички получават известие. */
  cancelled: boolean;
  /** Дата на създаване на записа за събитието. */
  created_at: string;
}

export interface EventPost {
  id: number;
  title: string;
}

export interface FormTaken {
  ok: boolean;
}

export interface GameCatalog {
  enabled: boolean;
  start_date: string | null;
  day: string;
  daily_cap: number;
  earned_today: number;
  games: Record<string, unknown>[];
}

export type GameEnum = "quiz" | "word" | "code" | "robot" | "memory" | "hunt";

export interface GamificationActivityRequest {
  action: ActionEnum;
  object_id?: number;
  engagement_seconds?: number;
}

export interface GamificationBadge {
  slug: string;
  title: string;
  description: string;
  /** Име на икона от lucide-react. */
  icon: string;
  rarity: BadgeRarity;
  hidden: boolean;
  points_reward: number;
  earned: boolean;
  awarded_at: string | null;
}

export interface GamificationCatalog {
  levels: GamificationLevel[];
  point_rules: PointRule[];
  badges: CatalogBadge[];
  rewards: CatalogReward[];
}

export interface GamificationLeaderboard {
  weekly: LeaderboardSection;
  monthly: LeaderboardSection;
  all_time: LeaderboardSection;
}

export interface GamificationLevel {
  number: number;
  title: string;
  /** Име на икона от lucide-react. */
  icon: string;
  minimum_points: number;
}

export interface GamificationProfileResponse {
  points: number;
  level: GamificationLevel | null;
  next_level: GamificationLevel | null;
  progress_percent: number;
  points_to_next: number;
  leaderboard_opt_in: boolean;
  badges: GamificationBadge[];
  recent_transactions: PointTransaction[];
  missions: Mission[];
  rewards: ShownReward[];
}

export interface GlobalSearchResponse {
  query: string;
  results: GlobalSearchResult[];
  exact: boolean;
}

export interface GlobalSearchResult {
  kind: "page" | "question" | "post" | "event" | "song" | "meme";
  id: number;
  title: string;
  description: string;
  url: string;
  image_url: string;
  meta: string;
}

export interface HeaderLogoNow {
  image_url: string;
  static_image_url: string | null;
  greeting: string;
  alt: string;
  effect: "none" | "snow" | "leaves" | "petals" | "hearts" | "confetti" | "stars" | "balloons" | "martenitsa" | "tricolor" | "bats" | "eggs" | "letters";
}

export type KeyEnum = "a" | "b" | "c" | "d";

export interface LeaderboardChoice {
  leaderboard_opt_in: boolean;
}

export interface LeaderboardEntry {
  rank: number;
  username: string;
  avatar_url: string | null;
  points: number;
  site_role: "administrator" | "contributor" | null;
  equipped_rewards: ShownReward[];
}

export interface LeaderboardSection {
  top: LeaderboardEntry[];
  current_user: LeaderboardEntry | null;
}

export interface Letter {
  status: string;
  letter: boolean;
}

export interface LetterResult {
  result: string;
}

export interface MemeOfWeek {
  id: number;
  title: string;
  image_url: string | null;
  user_username: string | null;
  user_hidden: boolean;
  /** Дата и час на качване на мемето. */
  created_at: string | null;
  /** Статус на мемето: изчакващо, одобрено или отхвърлено. * `pending` - Чакащо одобрение * `approved` - Одобрено * `rejected` - Отхвърлено */
  status: ReviewStatus;
  /** Вижда го само човекът, който го е пратил. */
  refusal: string;
  /** Брой на гласовете за мемето. */
  votes: number;
  has_voted: boolean;
  /** Понеделникът на седмицата, в която мемето участва. Попълва се автоматично при одобрение — мемето влиза в седмицата на одобрението. */
  week_start: string | null;
  is_current_week: boolean;
}

export interface MemeOfWeekRequest {
  title: string;
  image: string;
}

export interface MemeWeek {
  week_start: string;
  meme_count: number;
  winner: MemeOfWeek | null;
  winner_votes: number;
}

export interface MemeWeeks {
  current_week_start: string | null;
  voting_ends_at: string | null;
  results: MemeWeek[];
  has_more: boolean;
}

export interface MemeWinner {
  week_start?: string;
  winner_votes?: number;
  winner: MemeOfWeek | null;
}

export interface Mission {
  slug: string;
  title: string;
  description: string;
  start_date: string;
  end_date: string;
  reward_points: number;
  requirements: MissionRequirement[];
  progress_percent: number;
  completed_at: string | null;
  rewarded_at: string | null;
}

export interface MissionRequirement {
  key: string;
  label: string;
  current: number;
  target: number;
  complete: boolean;
}

export type ModeEnum = "daily" | "practice" | "replay";

export interface MyComment {
  id: number;
  post_id: number;
  username: string | null;
  user_hidden: boolean;
  avatar_url: string | null;
  site_role: SiteRole | null;
  equipped_rewards: ShownReward[];
  content: string;
  /** Дата и час на създаване на коментара. */
  created_at: string;
  edited_at: string | null;
  /** An empty place: the comment is gone, its answers are not. */
  is_deleted: boolean;
  parent_id: number | null;
  parent_username: string | null;
  parent_site_role: SiteRole | null;
  reply_count: number;
  post_title: string;
}

export interface NameFree {
  is_available: boolean;
  errors?: string[];
}

export interface Notification {
  id: number;
  /** Съдържанието на известието, което ще се показва на потребителите. */
  text: string;
  /** Отбележете, за да активирате и покажете известието на сайта. */
  enabled: boolean;
  /** Дата и час на създаване на известието. */
  created_at: string;
  html_text: string;
  category: string;
  action_url: string;
  is_gamification: boolean;
  is_read: boolean;
  read_at: string | null;
  /** Важните известия остават активни, докато не бъдат изключени или архивирани ръчно. */
  important: boolean;
  /** След тази дата известието се скрива от камбанката и се премества в архива. Оставете празно за автоматичен срок според категорията. */
  expires_at: string | null;
  is_archived: boolean;
  archived_at: string | null;
  is_auto_archived: boolean;
  can_restore: boolean;
}

export interface NotificationArchived {
  id: number;
  is_archived: boolean;
  archived_at: string | null;
}

export interface NotificationPreference {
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

export interface NotificationRead {
  id: number;
  read_at: string | null;
}

export interface NotificationTarget {
  available: boolean;
  action_url: string;
  detail: string;
}

export interface PageProgressRequest {
  token: string;
  seconds: number;
  read_percent?: number | null;
  stage?: number;
  load_ms?: number | null;
}

export interface PageViewCreateRequest {
  path: string;
  entry?: boolean;
  referrer?: string;
  campaign?: string;
  previous?: string;
}

export interface PaginatedPointTransactionList {
  count: number;
  next: string | null;
  previous: string | null;
  results: PointTransaction[];
}

export interface PasswordChangeRequest {
  new_password: string;
  new_password_confirm: string;
}

export interface PasswordChanged {
  status: string;
  access: string;
  refresh: string;
  user: CurrentUser;
}

export interface PasswordRight {
  is_valid: boolean;
  errors?: string[];
}

export interface PastPoll {
  id: number;
  /** Заглавието на анкетата. */
  title: string;
  /** Подзаглавие на анкетата (по избор). */
  subtitle: string | null;
  /** Текст на въпроса или описание на задачата. */
  task_description: string;
  image_url: string | null;
  options: PollOption[];
  /** Дата и час, до които анкетата е активна. */
  end_date: string;
  /** Вижда го всеки, след като отговори, и после в „Минали въпроси“. */
  explanation: string;
  correct: string | null;
  /** What this person has answered. */
  selected: string | null;
  answers: number;
  right_answers: number;
}

export interface PastPolls {
  results: PastPoll[];
  has_more: boolean;
}

export interface PatchedDigitalRewardSelectionRequest {
  selected?: boolean;
}

export interface PatchedLeaderboardPreferenceRequest {
  leaderboard_opt_in?: boolean;
}

export interface PatchedNotificationPreferenceRequest {
  general_enabled?: boolean;
  points_enabled?: boolean;
  levels_enabled?: boolean;
  badges_enabled?: boolean;
  missions_enabled?: boolean;
  rewards_enabled?: boolean;
  posts_enabled?: boolean;
  events_enabled?: boolean;
  polls_enabled?: boolean;
  memes_enabled?: boolean;
  changelog_enabled?: boolean;
  comment_replies_enabled?: boolean;
  submissions_enabled?: boolean;
  mission_available_enabled?: boolean;
  security_enabled?: boolean;
}

export interface PatchedPasswordChangeRequest {
  new_password?: string;
  new_password_confirm?: string;
}

export interface PatchedPublicProfileSettingsRequest {
  bio?: string;
  /** Позволява на останалите да отварят профилната страница. */
  public_profile_enabled?: boolean;
  /** Имейлът никога не е публичен без изрично включване. */
  show_email_on_profile?: boolean;
  /** Показва последните коментари към публични публикации. */
  show_comments_on_profile?: boolean;
}

export interface PatchedUsernameChangeRequest {
  current_password?: string;
  new_username?: string;
}

export interface PencilRights {
  content: boolean;
  page: boolean;
  post: boolean;
  post_waits: boolean;
}

export interface PencilSaved {
  value: unknown;
  version: string;
  waiting?: boolean;
}

export interface PersonalDataExportSchema {
  format_version: string;
  scope: string;
  generated_at: string;
  /** Профилни данни, роли и информация за свързан Google профил. */
  account: unknown;
  /** Публикации, коментари, предложения, мемета и контактни форми на потребителя. */
  created_content: unknown;
  /** Отговори на анкети и направени гласове. */
  activity: unknown;
  /** Записи за съгласие и история на сесиите в рамките на срока за съхранение. */
  privacy_and_security: unknown;
  excluded_for_security: string[];
  notes: string[];
}

export interface PointRule {
  action: string;
  title: string;
  points: number;
  daily_limit: number | null;
  active: boolean;
  note: string;
}

export interface PointTransaction {
  id: number;
  action: string;
  points: number;
  balance_after: number;
  description: string;
  source: SourceEnum;
  created_at: string;
}

export interface PollAnswerRequest {
  /** Въпросът, на който е отговорено. */
  question: number;
  /** Опцията, която потребителят е избрал. */
  selected_option: number;
}

export interface PollLeaderboardEntry {
  id: number;
  username: string;
  correct_answers: number;
  /** На колко въпроса е отговорил изобщо. */
  answers: number;
  avatar_url: string | null;
  /** Дали профилът му може да се отвори. */
  public_profile: boolean;
  site_role: SiteRole | null | null;
}

export interface PollMe {
  answers: number;
  correct_answers: number;
  /** Мястото по верни отговори сред всички; празно без отговори. */
  place: number | null;
  /** Колко души са отговаряли изобщо. */
  of: number;
  /** Верни отговори подред до най-новия въпрос. */
  streak: number;
  in_leaderboard: boolean;
}

export interface PollOption {
  id: number;
  /** Буквеният ключ за тази опция (a, b, c, d). * `a` - A * `b` - B * `c` - C * `d` - D */
  key: KeyEnum;
  /** Текстът на отговора. */
  text: string;
  image_url: string | null;
}

export interface PollQuestion {
  id: number;
  /** Заглавието на анкетата. */
  title: string;
  /** Подзаглавие на анкетата (по избор). */
  subtitle: string | null;
  /** Текст на въпроса или описание на задачата. */
  task_description: string;
  image_url: string | null;
  options: PollOption[];
}

export interface PollQuestionNumbers {
  id: number;
  title: string;
  answers: number;
  right_answers: number;
}

export interface PollResult {
  questionId: number;
  selected: string;
  correct: string | null;
  explanation: string;
}

export interface PollStatistics {
  total_participants: number;
  total_answers: number;
  correct_answers: number;
  /** Само хора, включили „Участва в класацията“. */
  leaderboard: PollLeaderboardEntry[];
  /** Последните започнали въпроси, от най-стария. */
  weeks: PollWeek[];
  /** Затвореният въпрос с най-малко познали. */
  hardest: PollQuestionNumbers | null;
  easiest: PollQuestionNumbers | null;
  /** Само за влезлия човек. */
  me: PollMe | null;
}

export interface PollWeek {
  id: number;
  title: string;
  start_date: string;
  end_date: string;
  answers: number;
  /** Празно, докато въпросът е отворен. */
  right_answers: number | null;
}

export interface Post {
  id: number;
  category_name: string | null;
  categories: PostCategory[];
  /** Авторът на публикацията. Полето се попълва автоматично. */
  author: number | null;
  author_username: string | null;
  author_avatar_url: string | null;
  author_site_role: SiteRole | null;
  author_equipped_rewards: ShownReward[];
  /** Заглавието на публикацията до 100 символа. */
  title: string;
  banner: string | null;
  /** Кратко въведение или 'кукичка', което да привлече вниманието на читателя до 100 символа. */
  hook: string;
  /** Удебеленото и заглавията се виждат още тук. От „Добави“ слагаш снимка, видео, бутон или цветно каре. */
  content: string;
  /** Записва се автоматично при първото създаване на публикацията. */
  created_at: string;
  /** Оставете празно за незабавно публикуване. Бъдеща дата пази статията скрита до зададения момент. */
  published_at: string | null;
  /** Включете, за да бъде публикацията публикувана веднага или на зададената дата. */
  published: boolean;
  /** Отбележете, за да одобрите публикацията за показване (за публикации, изискващи одобрение). */
  allowed: boolean;
  images: string[];
  gallery: PostImage[];
  documents: PostDocument[];
  videos: PostVideo[];
  views_this_month: number;
  ai_summary: string;
}

export interface PostCard {
  id: number;
  category_name: string | null;
  categories: PostCategory[];
  /** Авторът на публикацията. Полето се попълва автоматично. */
  author: number | null;
  author_username: string | null;
  author_site_role: SiteRole | null;
  /** Заглавието на публикацията до 100 символа. */
  title: string;
  banner: string | null;
  /** Кратко въведение или 'кукичка', което да привлече вниманието на читателя до 100 символа. */
  hook: string;
  /** Записва се автоматично при първото създаване на публикацията. */
  created_at: string;
  /** Оставете празно за незабавно публикуване. Бъдеща дата пази статията скрита до зададения момент. */
  published_at: string | null;
  /** Включете, за да бъде публикацията публикувана веднага или на зададената дата. */
  published: boolean;
  /** Отбележете, за да одобрите публикацията за показване (за публикации, изискващи одобрение). */
  allowed: boolean;
  gallery: PostImage[];
  photo_count: number;
  /** Minutes to read at 200 words per minute. */
  read_time: number;
  views_this_month: number;
}

export interface PostCategory {
  id: number;
  full_name: string;
  short_name: string;
}

export interface PostDocument {
  id: number;
  file_name: string;
  file_url: string;
  /** Дата и час на качване на документа. */
  uploaded_at: string;
}

export interface PostImage {
  id: number;
  image_url: string;
  display_url: string;
  thumbnail_url: string;
  /** Кратко видимо заглавие или описание под снимката. */
  title: string;
  /** Опишете какво има на снимката за екранни четци и търсачки. */
  alt_text: string;
  /** Редът на снимката в галерията. */
  position: number;
  /** Водещата снимка се показва по-голяма и първа в галерията. */
  is_featured: boolean;
  /** 0 е левият край, 50 е центърът, а 100 е десният край. */
  focus_x: number;
  /** 0 е горният край, 50 е центърът, а 100 е долният край. */
  focus_y: number;
}

export type PostInList = PostCard | Post;

export interface PostVideo {
  id: number;
  title: string;
  video_url: string;
  poster_url: string | null;
  duration: number;
  width: number;
  height: number;
}

export type PresetIdEnum = "atom" | "books" | "calculator" | "code" | "gamepad" | "geometry" | "idea" | "music" | "pencil" | "robot" | "rocket" | "terminal";

export interface Preview {
  kind: "post" | "page";
  expires_at: string;
  sent_by: string;
  post?: Post;
  page?: ShownPage;
  change?: boolean;
  approved?: boolean;
  can_approve?: boolean;
  version?: string;
}

export interface PrivacyPolicy {
  /** Пълният текст на Политиката за поверителност. */
  content: string;
  /** Дата на последната промяна. */
  date: string;
}

export interface ProfileAvatarUpdateRequest {
  avatar?: string;
  preset_id?: PresetIdEnum;
}

export interface ProgramSchedule {
  classes: string[];
  headers: string[];
  rows: Record<string, string>[];
  days: Record<string, SchoolDay>;
}

export interface PublicDigitalReward {
  key: string;
  title: string;
  kind: RewardKind;
  config: Record<string, unknown>;
  unlocked_at: string;
  selected: boolean;
}

export interface PublicEarnedBadge {
  slug: string;
  title: string;
  description: string;
  icon: string;
  rarity: BadgeRarity;
  awarded_at: string;
}

export interface PublicProfileComment {
  id: number;
  post_id: number;
  post_title: string;
  content: string;
  created_at: string;
}

export interface PublicProfileResponse {
  user: PublicUserSummary;
  is_owner: boolean;
  profile_is_public: boolean;
  email_is_public: boolean;
  comments_are_public: boolean;
  bio: string;
  level: GamificationLevel | null;
  points: number;
  badges: PublicEarnedBadge[];
  rewards: PublicDigitalReward[];
  stats: PublicProfileStats;
  recent_comments: PublicProfileComment[];
  comments_visible: boolean;
}

export interface PublicProfileSettings {
  bio: string;
  /** Позволява на останалите да отварят профилната страница. */
  public_profile_enabled: boolean;
  /** Имейлът никога не е публичен без изрично включване. */
  show_email_on_profile: boolean;
  /** Показва последните коментари към публични публикации. */
  show_comments_on_profile: boolean;
}

export interface PublicProfileStats {
  comments: number;
  approved_memes: number;
  approved_songs: number;
  poll_answers: number;
  badges: number;
  rewards: number;
}

export interface PublicUserSummary {
  id: number;
  username: string;
  avatar_url: string | null;
  email: string | null;
  member_since: string;
  site_role: SiteRole | null | null;
}

export interface PushConfig {
  enabled: boolean;
  public_key: string;
}

export interface PushDevicePreferences {
  general_enabled: boolean;
  posts_enabled: boolean;
  events_enabled: boolean;
  polls_enabled: boolean;
  memes_enabled: boolean;
  changelog_enabled: boolean;
}

export interface PushRemoved {
  subscribed: boolean;
  removed: boolean;
}

export interface PushSubscriptionRequest {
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

export interface PushSubscriptionStatus {
  subscribed: boolean;
  linked_to_account?: boolean;
  management_token?: string;
  preferences?: PushDevicePreferences;
}

export interface ReadCount {
  marked_read: number;
}

export interface RegisterRequest {
  username: string;
  password: string;
  password2: string;
  email: string;
  first_name: string;
  last_name: string;
  captcha_answer: string;
}

export interface RegistrationResponse {
  /** Съобщение с резултата или причината за грешката. */
  detail: string;
  username: string;
  email: string;
  verification_required: boolean;
  email_sent: boolean;
  auto_verified: boolean;
  email_failure_reason: EmailFailureReasonEnum | null | null;
}

export interface Returned {
  was_waiting: boolean;
}

export type ReviewStatus = "pending" | "approved" | "rejected";

export type RevokedReasonEnum = "logout" | "user" | "password_change" | "account_deactivated" | "admin";

export type RewardKind = "avatar_frame" | "profile_border" | "profile_theme" | "user_title" | "special_icon";

export type RoleEnum = "user" | "assistant";

export interface Said {
  detail: string;
}

export interface SchoolDay {
  date: string;
  off: string;
  next: string;
}

export interface Session {
  id: string;
  puzzle_id: string;
  game: string;
  mode: string;
  status: string;
  revision: number;
  expires_at: string;
  reward_eligible: boolean;
  points_awarded: number;
  score: number | null;
  earned_today: number;
  daily_cap: number;
  /** Visible game state only; discriminated by game and status. */
  state: unknown;
}

export type SessionStatus = "active" | "expired" | "revoked";

export interface SessionTokenRefresh {
  refresh: string;
  access: string;
}

export interface SessionTokenRefreshRequest {
  refresh: string;
}

export interface ShownPage {
  id: number;
  path: string;
  title: string;
  label: string;
  text: string;
  art: "newspaper" | "calendar" | "schedule" | "photos" | "bell" | "poll" | "meme" | "trophy" | "gamepad" | "help" | "envelope" | "laptop" | "scroll" | "star" | "box" | "pencil" | "map" | "lock" | "key" | "badge" | "comment" | "document" | "rocket" | "sun" | "cap" | "tree" | "magnifier" | "robot" | "person" | "house";
  picture: string;
  published: boolean;
  updated_at: string;
  blocks: Record<string, unknown>[];
}

export interface ShownReward {
  key: string;
  title: string;
  kind: "avatar_frame" | "profile_border" | "profile_theme" | "user_title" | "special_icon";
  config: Record<string, unknown>;
  unlocked_at: string;
  selected: boolean;
}

export interface SignedIn {
  access: string;
  refresh: string;
  user: CurrentUser;
  returned?: Returned | null;
}

export interface SiteActionRequest {
  kind: ActionKind;
  post?: number | null;
  detail?: string;
  value?: number | null;
}

export interface SiteContentChanges {
  version: string;
  changes: Record<string, Record<string, unknown>>;
  hidden?: string[];
  around?: string[];
}

export type SiteRole = "administrator" | "contributor";

export interface SiteSettings {
  /** Ако е активиран, сайтът ще показва страница за поддръжка на всички потребители, които не са администратори. */
  maintenance_mode: boolean;
  /** Позволява на потребителите да предлагат песни за училищния звънец. */
  enable_bell_suggestions: boolean;
  /** Адресът на качения регламент за звънеца или празно. */
  bell_rules: string;
  /** Активира/деактивира показването на седмичната анкета на сайта. */
  enable_weekly_poll: boolean;
  /** Позволява на потребителите да качват и гласуват за мемета. */
  enable_meme_of_the_week: boolean;
  /** Изключете, за да спрете писането на нови коментари. Старите остават видими. */
  enable_comments: boolean;
  /** Позволява на нови потребители да се регистрират в системата. */
  enable_user_registration: boolean;
  /** Показва или скрива страницата с учебната програма. */
  enable_program_page: boolean;
  /** Малкото прозорче „Не пропускайте важните новини“ на втората отворена страница. Известията се включват и от най-долу на сайта. */
  enable_push_prompt: boolean;
  /** Прозорчето „Инсталирайте приложението“ на телефони и компютри, които го позволяват. */
  enable_install_prompt: boolean;
  meme_max_mb: number;
  header_logo: HeaderLogoNow | null;
  ai_summaries_enabled: boolean;
  ai_assistant_enabled: boolean;
  /** Сменя се, щом някой промени текстовете на сайта. */
  content_version: string;
  /** Има ли днес часове: {date, off: защо няма или празно, next: следващият учебен ден}. */
  school_day: SchoolDay;
}

export type SlotEnum = "startClass" | "endClass" | "beforeLunch" | "afterLunch" | "morning" | "special";

export type SourceEnum = "activity" | "badge" | "admin" | "reversal";

export interface StartRequest {
  game: GameEnum;
  mode: ModeEnum;
  request_id: string;
  puzzle_id?: string;
}

export interface TeamBar {
  edit: TeamEditLink | null;
  statistics: string | null;
  pencil: PencilRights;
  new: TeamLink[];
  admin: string;
}

export interface TeamEditLink {
  label: string;
  title: string;
  url: string;
}

export interface TeamLink {
  title: string;
  url: string;
}

export interface TermsOfService {
  /** Пълният текст на Условията за ползване. */
  content: string;
  /** Дата на последната промяна. */
  date: string;
}

export interface UserPollStatus {
  is_locked: boolean;
  unlocks_at: string | null;
  last_result: PollResult | null;
  question: PollQuestion | null;
}

export interface Username {
  username: string;
}

export interface UsernameChangeRequest {
  current_password?: string;
  new_username: string;
}

export interface UsernameChanged {
  status: string;
  user: CurrentUser;
}

export interface VisitToken {
  token: string | null;
}

export interface WritingStop {
  until: string;
  reason: string;
}
