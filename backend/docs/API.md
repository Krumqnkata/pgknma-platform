# REST API карта

Base path: `/api/`. Всички отговори са JSON. Default DRF policy е
authenticated; конкретните public endpoints изрично използват `AllowAny`.
Swagger/OpenAPI: `/api/schema/`, `/api/docs/`, `/api/redoc/` — само active
superuser, защото endpoint картата не е публична документация.

Точните полета на всеки отговор са в [schema.yml](../schema.yml), а за сайта – в `frontend/src/lib/api-types.ts`.
Двата файла се пишат от самия код с `python manage.py describe_api` и не се пипат на ръка. Тук са само целта и
правилата, които не личат от полетата.

## Authentication

| Метод и път | Цел |
| --- | --- |
| `POST /api/auth/token/` | Login с потребителско име или имейл (`username`); връща access/refresh и current user payload. |
| `POST /api/auth/token/refresh/` | Ротира/опреснява refresh session. |
| `POST /api/auth/logout/` | Blacklist/revoke на текущата refresh session. |
| `POST /api/auth/register/` | Регистрация с validation/Turnstile, когато feature е включен. |
| `POST /api/auth/google/` | Google OAuth credential login/registration. |
| `POST /api/auth/google/link/` | Свързване на Google account към logged-in profile. |
| `POST /api/auth/verify-email/` | Потвърждение на email token. |
| `POST /api/auth/verify-email/resend/` | Controlled resend. |

Authenticated request използва `Authorization: Bearer <access>`. Не поставяй
токени в query parameters, logs или screenshots. Access token е кратък;
frontend `api_auth.ts` управлява refresh rotation.

## Публикации и коментари

| Метод и път | Достъп | Бележка |
| --- | --- | --- |
| `GET /api/posts/` | public | Публични публикации с пълния им текст. |
| `GET /api/posts/?view=cards` | public | Лекият списък за сайта: без текст, документи и видеа, само заглавната снимка, `photo_count` и `read_time`. |
| `GET /api/posts/?search=…` | public | Същото търсене като `/api/search/`, само в публикациите; работи и с `view=cards`. |
| `GET /api/posts/<id>/` | public според visibility | Detail, с `videos` (само готовите). |
| `GET /api/posts/<id>/share-preview/` | public | Картинката и текстът, които се виждат при споделяне. |
| `POST/PATCH/DELETE /api/posts/...` | permission-based | ViewSet/admin role policy. |
| `GET /api/posts/<post_pk>/comments/` | public | Списък с видими comments. Изтрит коментар с отговори остава с `is_deleted`, без текст и име; `edited_at` е за поправен. |
| `POST /api/posts/<post_pk>/comments/add/` | authenticated | Създава comment; reply може да генерира personal notification. |

Ползвай `PostViewSet` и `PostSerializer` като източник за точни fields и
filters; не разчитай на frontend тип само като server validation.

## Профил, sessions и personal data

| Метод и път | Цел |
| --- | --- |
| `GET /api/profile/` | Current user + profile payload. |
| `PATCH /api/profile/public-settings/` | Public profile visibility/preferences. |
| `GET /api/users/<username>/profile/` | Public profile, ако owner го допуска. |
| `GET /api/gamification/profile/` | Level, points, badges, rewards, missions. |
| `GET /api/gamification/transactions/` | Paginated points history. |
| `GET /api/gamification/activity/` | Activity snapshot. |
| `POST /api/gamification/rewards/<key>/select/` | Equip/select reward. |
| `PATCH /api/gamification/preferences/` | Leaderboard preference. |
| `GET /api/gamification/leaderboard/` | Public/filtered leaderboard. |
| `GET /api/gamification/catalog/` | Нива, правила за точките, значки и награди; публично. |
| `GET /api/auth/check-username/?username=` | Свободно ли е името; при отказ и защо. |
| `POST /api/auth/validate-password/` | Става ли паролата, преди да се изпрати формата. |
| `POST /api/profile/avatar/` | Upload/select/reset avatar according to payload. |
| `GET /api/profile/sessions/` | Current account device sessions. |
| `POST /api/profile/sessions/<uuid>/revoke/` | Revoke one session. |
| `POST /api/profile/sessions/revoke-others/` | Revoke other sessions. |
| `GET /api/profile/export/` | Personal-data export. |
| `POST /api/auth/profile/change-password/` | Нова парола с `current_password`, а за профил само с Google с `google_credential`. Отписва другите устройства и връща нови `access`, `refresh` и `user`. |
| `POST /api/auth/profile/change-username/` | Ново име; връща `user`, човекът остава влязъл. |
| `GET/POST/DELETE /api/auth/profile/email/` | Сегашният имейл и този, който чака писмото си (`waits`, `until`); нов имейл; отказване. |
| `POST /api/auth/profile/email/letter/` | Кодът от писмото, без вход: `new` сменя имейла, `old` връща стария. `{result: changed, returned, taken или invalid}`. |
| `POST /api/auth/profile/deactivate/` | Спира профила (`current_password`; без нея за профил само с Google). Връща го обикновен вход. |
| `GET /api/auth/profile/delete/` | Какво изчезва и какво остава без име, може ли човекът да се изтрие сам (`may`). |
| `POST /api/auth/profile/delete/` | Скрива профила и го изтрива след 30 дни (`current_password` или `word: "ИЗТРИЙ"`). |
| `POST /api/auth/profile/return/` | Връща профила с кода от писмото „Не бях аз“ (`token`), без вход. |

Вход, който е върнал спрян профил, има `returned: {was_waiting}`. Докато писането на някого е спряно, `user.writing_stopped`
е `{until, reason}`, а коментари, мемета и песни отговарят с 403 и причината. Името на скрит или изтрит профил е `null`;
`user_hidden` казва, че е само скрит. Правилата са в `blog/accounts.py`.

## User content and engagement

| Метод и път | Цел |
| --- | --- |
| `GET /api/my-content/songs/` | Собствени предложения за песен. |
| `DELETE /api/my-content/songs/<id>/delete/` | Собствена песен, също и одобрена; точките за одобрението се отнемат. |
| `GET /api/my-content/memes/` | Собствени memes. |
| `DELETE /api/my-content/memes/<id>/delete/` | Собствено меме, също и одобрено. |
| `GET /api/my-content/comments/` | Собствени comments. |
| `PATCH /api/my-content/comments/<id>/` | Поправя собствен comment (`content`). |
| `DELETE /api/my-content/comments/<id>/delete/` | Собствен comment; ако има отговори, мястото му остава. |
| `POST /api/bell-song-suggestions/submit/` | Ново song suggestion; throttled. Песен, която чака или е одобрена, се отказва с грешка за `link`. |
| `GET /api/approved-songs/` | Публичен approved list; `playing_since` е за песента, която звучи сега. |
| `POST /api/songs/<id>/vote/` | Vote; throttled. |
| `GET/POST /api/memes/`, `GET /api/memes/<id>/` | Одобрените мемета от тази седмица; ново меме. |
| `GET /api/memes/weeks/?before=` | Минали седмици с победителите: `{results, has_more, voting_ends_at}`. |
| `GET /api/memes/winner/` | Последният победител, или `{winner: null}`. |
| `POST /api/memes/<id>/vote/` | Meme vote. |
| `GET /api/poll/status/` | Въпросът на седмицата, също и за гости. Верният отговор и `explanation` идват само след собствен отговор. |
| `GET /api/poll/history/?page=` | Приключилите въпроси с верния отговор: `{results, has_more}`. |
| `POST /api/poll/submit/` | Отговор; веднъж на въпрос. |
| `GET /api/poll/statistics/` | Общи числа и класация. |
| `POST /api/ai/assistant/` | Въпрос към помощника (виж [AI.md](AI.md)). |
| `GET /api/ai/conversations/`, `GET/DELETE /api/ai/conversations/<id>/` | Собствените разговори с него. |

## Notifications и Push

| Метод и път | Цел |
| --- | --- |
| `GET /api/notifications/` | Notification feed; channel/filter според UI. |
| `GET /api/notifications/<id>/target/` | Проверява target преди redirect/open. |
| `POST /api/notifications/<id>/read/` | Mark one read. |
| `POST /api/notifications/read-all/` | Mark all applicable read. |
| `POST /api/notifications/<id>/archive/` | Archive one. |
| `POST /api/notifications/archive-read/` | Archive read items in channel. |
| `GET/PATCH /api/notifications/preferences/` | User category preferences. |
| `GET /api/push/config/` | Public VAPID public key + enabled state. |
| `GET/POST/DELETE /api/push/subscription/` | Device subscription, preferences, detach/manage token. |

Push management token е capability за anonymous device ownership. Никога не го
показвай, логвай или споделяй. Backend-ът приема само allowlisted public push
providers; виж `SECURITY_AND_DATA.md`.

## Public site data

| Метод и път | Цел |
| --- | --- |
| `GET /api/events/` | Публикувани събития, с `cancelled` и `post` (новината за него). |
| `GET /api/events/<id>/calendar.ics` | Едно събитие за календара на телефона. |
| `GET /api/events/calendar.ics` | Всички публикувани събития от последната година нататък, за абонамент (`webcal://`). Отмененото остава като отменено. |
| `GET /api/program/` | Учебна програма и `days`: има ли днес часове всеки випуск (`date`, `off`, `next`). |
| `GET /api/changelog/` | Активни changelog записи. |
| `GET /api/terms-of-service/` | Активен текст на условията. |
| `GET /api/privacy-policy/` | Активна политика. |
| `POST /api/consent/` | Cookie consent record; throttled. |
| `GET /api/site-status/` | Maintenance/feature flags, `content_version` и `school_day`: има ли днес часове училището. |
| `GET /api/site-content/` | Променените текстове и менюта на сайта. |
| `GET /api/code-activity/` | Приетите промени и дните с работа, прочетени от GitHub. Празно, ако са спрени. |
| `GET /api/pages/<slug>/` | Публикувана страница от блокове. |
| `POST /api/pages/<slug>/form/<key>/` | Записване през форма от страница. |
| `GET /api/team-bar/?path=` | Какво може човек от екипа да направи с отворената страница. |
| `GET /api/preview/<key>/` | Чернова по таен линк, или промяна, която чака (`change`). `POST {version}` я одобрява (`can_allow_posts`); 400, ако е сменена междувременно. |
| `POST /api/pencil/` | Сменя един текст от страницата (екип). `waiting: true` значи, че промяната чака редактор. |
| `GET /api/pencil/?target=…&path=[…]` | Предишните текстове на същото място (екип). |
| `POST /api/auth/from-admin/` | Токени за човек, който вече е в админ панела (сесия + CSRF). |
| `GET /api/search/?q=` | Публикации, събития, страници, въпроси, песни и мемета: `{query, results, exact}`. `exact: false` е само най-близкото. |
| `POST /api/analytics/page-view/`, `…/progress/`, `…/action/` | Anonymized page-view metric, докъде е стигнал човекът и какво е направил. |
| `POST /api/contact/` | Contact form; `AllowAny`, throttled. |
| `GET /api/memes/<id>/image/` | Permission-aware meme binary. |

## API change правила

Миниигрите използват `/api/games/`, `/api/games/sessions/`,
`/api/games/sessions/{uuid}/` и `/api/games/sessions/{uuid}/actions/`. Каталогът е публичен, играенето
изисква вход и собствена сесия. Пълният договор е в [GAMES.md](GAMES.md#api).

1. Не променяй response shape на използван endpoint без frontend промяна и
   regression tests.
2. Добавяй optional field вместо да преименуваш/премахваш field, когато има
   deployed frontend.
3. Backend винаги валидира независимо от Zod/form validation във frontend.
4. Нов или променен endpoint казва какво взима и връща: със serializer във view-то, или с форма в
   `blog/api_shapes.py` и ред в `blog/api_description.py`. После `python manage.py describe_api` записва `schema.yml`
   и типовете на сайта, а тук се добавя редът за целта му. Забравеното не минава: всеки отговор, който тестовете
   получават, се сверява с описанието (`cms/described_answers.py`), и `test_api_description.py` гледа дали двата
   файла са нови.
5. За destructive action използвай explicit POST/DELETE route, owner check,
   throttle при нужда и audit/notification effects.

## Съобщения за грешки

Всичко, което може да види човек, е на български и казва какво да се направи.

- Текстовете на Django, REST Framework и JWT са в `locale/bg/LC_MESSAGES/django.po`
  (раздел „Errors“). След промяна: `python manage.py compile_admin_translations`.
- `blog/api_errors.py` оправя тези, които не могат да се преведат там
  („твърде много опити“, липсващ запис).
- Страниците 400, 403, 404 и 500 на самия сървър са в `templates/` и ползват
  `error_page.html`, което работи и без база и статични файлове.
- Сайтът добавя името на полето на български (`FIELD_LABELS` в `src/lib/api.tsx`), а
  при липса на интернет — свой текст (`siteFetch` в `src/lib/api_auth.ts`).
- `blog/test_error_messages.py` пада, ако нова версия на библиотека донесе текст без
  превод.
