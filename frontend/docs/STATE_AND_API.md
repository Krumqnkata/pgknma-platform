# State, authentication и API интеграция

## Видове state

| Вид | Място | Примери |
| --- | --- | --- |
| Server state | TanStack Query | Posts, events, notifications, profile, settings. |
| Auth state | `AuthContext` | `user`, access token, loading, login dialog. |
| Site state | `SettingsContext` | Feature flags, maintenance status. |
| Accessibility state | `AccessibilityProvider` | Font size, contrast, motion, filters, reading guide. |
| Local browser state | `localStorage`/cookies | JWTs, cached user, theme/accessibility/push preferences, consent. |
| Form state | React Hook Form + Zod | Contact, auth, settings, submissions. |

Не слагай API response в повече от едно custom context, ако React Query вече
е source of truth. Използвай query invalidation след mutation вместо ръчно
дублиране на списъци.

## API client

`src/lib/api.tsx` съдържа typed API functions/interfaces за pages/components.
`src/lib/api_auth.ts` е shared low-level transport:

1. `apiUrl()` решава `VITE_API_BASE_URL` или same-origin URL.
2. `apiRequest()` извиква `authFetch()`.
3. `authFetch()` добавя Bearer access token и JSON content type при JSON body.
4. При 401 само един refresh request изпълнява `/api/auth/token/refresh/`.
5. Едновременните failed requests чакат обща refresh queue, после се retry-ват.
6. При failed refresh local auth се изчиства и се dispatch-ва session-ended
   event за `AuthProvider`.

Не използвай raw `fetch('/api/...')` за authenticated data, освен ако има
конкретна причина и същите auth/error правила са приложени.

„Меме на седмицата“: `getMemes()` връща само текущата седмица, `getMemes(week)` — минала
седмица (без гласуване, `is_current_week: false`); `getMemeWeeks(before?)` дава архива с победителите, а
`getMemeWinner()` — последния победител за началната страница и ТВ екрана (`null`, ако няма).

ИИ полета и endpoint-и:

- `Post.ai_summary?: string` — резюмето „Накратко“; `withResolvedPostMedia`
  го нормализира до `''`, ако backend-ът не го връща.
- `SiteStatus.ai_summaries_enabled?` и `ai_assistant_enabled?` — по подразбиране
  `false` в `SAFE_DEFAULT_SETTINGS`.
- `askAssistant()` → `POST /api/ai/assistant/` с `conversation_id` (влезли) или
  `history` (анонимни). Връща `answer`, `sources`, `answer_source`
  (`rule` / `ai` / `none`) и `conversation_id`. Хвърля `ApiResponseError` с
  `code` (`turnstile_required`, `turnstile_failed`, `ai_disabled`). Изчерпан
  дневен лимит или недостъпен ИИ идват като обикновен отговор с
  `answer_source: 'none'`. Отговорът се показва като обикновен текст, не като
  HTML/Markdown.
- `getAssistantConversations()`, `getAssistantConversation(id)`,
  `deleteAssistantConversation(id)` → `/api/ai/conversations/…` — историята на
  влезлия потребител (само собствените разговори).
- Анонимните разговори се пазят в localStorage под `ANONYMOUS_CHAT_KEY`
  (`pgknma-ai-chat-v1`, до 40 съобщения, с `try/catch`).

## Authentication lifecycle

1. Login/register/Google result се пази като `accessToken`, `refreshToken` и
   minimal `user` cache в localStorage.
2. Без токен, но с отворен админ панел, `AuthProvider` взима токени от `/api/auth/from-admin/`
   (един вход). Иначе при startup извиква `getCurrentProfile()` за authoritative
   server sync. Local cached user е само временно UI удобство.
   След нова парола `renew(access, refresh, user)` сменя токените, без да отписва човека.
3. Login/logout/session-ended invalidира relevant React Query notification/
   user queries и sync-ва/откача browser push subscription.
4. `ProtectedRoute` изчаква initial auth loading, след което не допуска
   unauthenticated user до profile route.

### Последствия за security

JWT в localStorage изисква много внимателно XSS отношение. Не добавяй unsafe
HTML, arbitrary script injection, token в URL или third-party script без
privacy/security review. Backend остава единствената authority за роли и
permissions; `user.can_access_admin` е само UI hint.

## React Query правила

- Query keys трябва да включват параметрите, които променят response-а.
- Mutation success invalidира точния query key/keys.
- Показвай `isLoading`, `isFetching`, error и empty state според UX контекста.
- Не retry-вай безкрайно mutation с destructive effect.
- За TV ползвай `use-resilient-tv-query`: cached/fallback content е по-добър
  от бял екран.
- При navigation/async effect ползвай cancellation/ignore flag, когато стар
  response би могъл да запише stale state.

## Типове и contract промени

Типовете на отговорите са в `src/lib/api-types.ts` и се пишат от самия сървър: `python manage.py describe_api`
в `backend/`. Не се пипат на ръка. `api.tsx` им дава имената, с които сайтът ги знае, и добавя само каквото сървърът
не може да каже (`Meme` е с пълен адрес на картинката, `SitePage` знае вида на блоковете си).

При промяна в отговор:

1. промени serializer-а или формата в `backend/blog/api_shapes.py` и пусни `describe_api`;
2. `npm run typecheck` показва всяко място в сайта, което вече не отговаря на новото;
3. добави или обнови unit test.

TypeScript е строг (`strict` в `tsconfig.app.json`): `null` се проверява, а неизползваното е грешка. Избягвай
`as SomeType` и `!`; където ги има, до тях пише защо са сигурни.

## Push integration

`src/lib/push-notifications.ts`:

- проверява service worker, PushManager и Notification support;
- взима public VAPID key от `/api/push/config/`;
- subscribe-ва само след user gesture/permission;
- изпраща endpoint/keys към `/api/push/subscription/`;
- пази management token за anonymous device management;
- при auth state change attach/detach-ва current device.

UI: `BrowserPushSettings`, `DevicePushSettingsDialog`, `PushOptInPrompt`.
Не показвай native permission popup автоматично; потребителят трябва да натисне
изричен бутон. Не показвай opt-in prompt на TV route или вече subscribed device.
