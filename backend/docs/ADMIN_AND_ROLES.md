# Django admin, роли и екипен чат

## Admin UI

`/admin/` използва Django Unfold. Sidebar-ът не е статичен: `blog/admin_navigation.py`
показва item само ако активен staff user има поне един изискан Django permission
и съответният `ModelAdmin` допуска достъп. Това предотвратява меню с линкове,
които водят до 403.

Admin access не е равно на superuser. Superuser има всички права; останалите
staff users получават права чрез Django Groups и explicit permissions.

### Какво е наше и какво е на Unfold

Unfold остава отдолу: правата, формите и списъците са обикновени `ModelAdmin`. Изгледът е наш:

| Част | Къде е |
| --- | --- |
| Меню, горна лента, заглавие, „⋯“ | `templates/admin/nav_sidebar.html`, `templates/unfold/helpers/header.html`, `templatetags/admin_screens.py` |
| Бутонът „Запази“, предупреждението за незаписано, Ctrl+S | `templates/admin/submit_line.html`, `static/admin/js/admin_forms.js` |
| Дата и час в едно поле | `static/admin/js/date_field.js` (върху полетата на Django, които остават скрити) |
| Форма със сайта до нея | `PreviewFormMixin` в `blog/admin_forms.py`; рисува я `frontend/src/components/preview/RecordPreview.tsx` |
| Значки, мисии, награди като витрина | `blog/admin_game.py`; рисунките са в `blog/game_icons.json`, нова се добавя с `frontend/scripts/game-icon.mjs` |
| „Преглед един по един“ и картата на коментар, песен, меме и писмо | `blog/admin_review.py`, `static/admin/js/review.js` |
| Страницата на човек | `blog/admin_person.py` |
| Журналът като лента | `blog/admin_journal.py` |
| Бутони при отметнати редове, панел отстрани, нови редове от само себе си | `templates/admin/actions.html`, `static/admin/js/admin_lists.js` |
| „Върни“ | `static/admin/js/admin_undo.js` |

**„Върни“** не връща нищо на сървъра. Решението чака 6 секунди в браузъра и чак тогава се изпраща (по-рано, ако
страницата се затвори или се вземе следващо решение). Причината: одобрението дава точки и праща известие веднага.

Ново масово действие: напиши го с `@admin.action`, а късото му име, иконата и думите за „Върни“ сложи в `BULK`
(`templatetags/admin_screens.py`). Тест пада, ако липсва. Само действия, които стават веднага и връщат `None`,
имат думи за „Върни“.

Панелът отстрани е `iframe` със същата форма, затова `X_FRAME_OPTIONS` е `SAMEORIGIN`. Форма, на която ѝ трябва
целият екран, слага `whole_page = True` в своя `ModelAdmin`.

При обновяване на Unfold сравни шаблоните ни в `templates/unfold/helpers/` и `templates/admin/` с новите: в
коментара на всеки пише от коя версия е.

### Триене

Django иска право и за всичко, което виси на записа. Има части, които никой не трие на ръка (кой е прочел известие,
точките на човек), и заради тях самият запис също не можеше да се изтрие. Те се изброяват в `goes_with` на неговия
ModelAdmin (`blog/admin_delete.py`) и си отиват заедно с него. `test_admin_delete.py` минава през всички видове и роли и
пада, ако нов вид остане забравен.

## Състояние на системата

Началната страница показва на хората с право `change_sitesettings` дали работят
сайтът, сървърът, базата, кешът, таймерите, видеата, ИИ и съобщенията
(`blog/system_status.py`). Проверките са местни и бързи: страницата не вика ИИ или
друга услуга, а показва кога последно са отговорили. Нова проверка е функция, която
връща `row(...)`, добавена в `GROUPS`.

**Тревога в екипния чат** (`site_alerts.system_troubles`): проверките от `WATCHED` се гледат и от двата таймера на 5 минути,
за да забележи единият, ако другият спре. Казва се веднъж, след 10 минути, и пак, когато се оправи или след седмица.
В чата са само нашите думи, защото го чете целият екип, а проверката може да повтаря отговор на друга услуга.
Докъде е стигнало се пази в `SystemTrouble`. Ако спре целият сървър, никой не пише: за това трябва наблюдение отвън.

## Стандартни роли

`blog/admin_roles.py` дефинира baseline групи. `sync_admin_roles` ги създава
след migration и може да се пусне ръчно.

| Роля | Основни възможности |
| --- | --- |
| Автори | Създават/редактират собствени публикации и техните файлове и видеа. |
| Редактори | Публикации, категории, календар, програма, официални известия, changelog и политики. |
| Модератори | Comments, poll answers, песни, memes и контактни формуляри. |
| Мениджъри на геймификацията | Levels, badges, missions, point rules, rewards и свързани read-only записи. |
| Мениджъри на Валентинки | Valentine кампании, профили, сигнали и архив. |
| Достъп до Valentine кодове | Допълнителна чувствителна роля за кодове. |
| Управление на сайта | Страници, менюта и текстове на сайта, медийна библиотека, site settings, ИИ доставчици и модели, policy текстове, consent, sessions, push records и admin log. |

### Синхронизация

```bash
python manage.py sync_admin_roles
python manage.py sync_admin_roles --help
```

Normal sync добавя само липсващи стандартни групи и запазва последващи custom
permission промени. Режимът `--reset` възстановява точно baseline набора и
може да премахне ръчни промени — използвай го само след преглед и backup.

При нов модел, който трябва да се вижда от дадена роля:

1. добави model permissions към правилната константа в `admin_roles.py`;
2. добави navigation item с `_permissions(...)` в `admin_navigation.py`;
3. прегледай custom `ModelAdmin.has_*_permission` overrides;
4. migration + `sync_admin_roles` в staging;
5. тествай с реален non-superuser account.

## Content workflow

### Новини

- Автор създава post и свързани images/documents.
- Редактор може да управлява publish/allow state и официалното представяне.
- Public API връща само allowed/published/due content.
- Промяна в одобрена публикация от човек без `can_allow_posts` не я сваля от сайта (`blog/post_changes.py`). Текстовете чакат в
  `PostChange`, а новите снимки, файлове и видеа са до старите с `waiting=True`. Публичните заявки ги пропускат; нов начин да се
  покаже файл на публикация също трябва да го прави. Което само маха нещо, става веднага.
- Всеки нов начин да се запише публикация минава през `post_changes.must_wait()` и `keep()`. Сега това са формата, бързата промяна,
  моливът и списъците „Снимки“ и „Видеа“.
- `decide_post` одобрява само това, което редакторът е видял: `post_version` брои и чакащата промяна, иначе отговорът е 409.
- При първо публикуване notification service маркира `publication_notified_at`;
  редакцията не трябва да спами с duplicate notification.

### Community content

- Песни и memes минават през moderation status и owner actions.
- Причината при отказ (`refusal`, готовите са в `SiteSettings`) се пази до песента или мемето и е в известието.
- `BellSongSuggestion.playing_since` е песента, която звучи сега: по една за `slot` (`blog/bell_songs.py`).
- `Comments.objects` са само живите коментари; `with_deleted` дава и местата на изтритите. Трие се с `remove()`, не с `delete()`:
  коментар с отговори остава празен, за да не изчезнат и те.
- Vote routes са throttled; game point/activity effects минават през services.
- Изтриването/скриването на content може да промени публичната видимост, но
  lifetime gamification counters пазят историческата earned activity.
- „Спри писането“ (`admin:auth_user_writing`) оставя човек само да чете за 3, 7 или 30 дни. Правото е `delete_comments`; екипът се
  спира само от superuser. Проверява го `accounts.MayWrite`: нов начин за писане трябва да го има в `permission_classes`.

### Policies и feature flags

- `TermsOfService` и `PrivacyPolicy` са versioned content модели, управлявани
  от редактор/site-manager permissions.
- `SiteSettings` управлява maintenance, feature switches, лимитите за
  посетителите и регламента за звънеца (`bell_rules`). Frontend read-ва site
  status и не трябва да предполага, че feature винаги е включен. Връзка към
  изключена страница се маха от менютата (`use-shown-links.ts`).

## Team chat

Маршрути: `/admin/team-chat/` и subordinate admin views от `cms/urls.py`.
Достъпът е `is_active && is_staff`; sensitive discussion access е допълнително
проверен от `blog/team_chat.py`.

Функции:

- general staff chat;
- private discussions с explicit members/allowed staff;
- replies, mentions, edit history, soft-delete;
- pin до зададения лимит;
- reactions;
- protected image attachments и thumbnails;
- unread markers;
- споделяне на разрешени admin objects към chat или discussion.

### Важни security свойства

- Attachments живеят в `TEAM_CHAT_PROTECTED_ROOT`, не в публичния media
  directory.
- Сервират се от `admin.site.admin_view`, след staff/discussion permission
  проверка.
- Share link-овете използват Django signed token, ограничен по възраст; при
  share се проверява всеки object permission отново.
- Не добавяй model към `SHAREABLE_ADMIN_MODELS`, преди да провериш дали всяка
  роля, която може да го избере, действително има право да го вижда.

## Административни проверки

Преди production change:

1. Тествай с superuser, с user от само една роля и с user без role.
2. Провери sidebar, директен URL и POST action — sidebar hidden не е security.
3. Провери audit log за destructive/moderation actions.
4. За team chat провери general chat, private discussion и attachment access
   през два различни staff user-а.
5. Изпълни `python manage.py test` и приложи migration-и в staging.
