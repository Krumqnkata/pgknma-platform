# ПГКНМА Блог

[![CI](https://github.com/Krumqnkata/pgknma-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Krumqnkata/pgknma-platform/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Krumqnkata/pgknma-platform/actions/workflows/codeql.yml/badge.svg)](https://github.com/Krumqnkata/pgknma-platform/actions/workflows/codeql.yml)
[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue.svg)](LICENSE)

Дигиталната платформа на Професионална гимназия по компютърни науки и математически анализи
„Проф. Минко Балкански“: <https://pgknma.space>.

| Папка | Какво има |
| --- | --- |
| [frontend/](frontend/README.md) | Сайтът: React, TypeScript, Vite |
| [backend/](backend/README.md) | API и админ панел: Django, MySQL |
| [deploy/](deploy/README.md) | Автоматичното качване на истинския сайт |

## Бърз старт

```bash
# бекенд на http://127.0.0.1:8000
cd backend
python -m venv .venv          # Windows: .\.venv\Scripts\Activate.ps1, Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py example_data # измислени новини, събития, хора и посещения; накрая пише с какво се влиза
python manage.py runserver 8000

# сайт на http://127.0.0.1:5173, в друг терминал
cd frontend
cp .env.example .env
npm ci
npm run dev
```

`example_data` работи само на твоя компютър и само в празна база. За ново начало изтрий `backend/db.sqlite3`.

## Как се работи

1. Нов клон от `main` и pull request. Тестовете тръгват сами.
2. **Сливането в `main` качва промяната на истинския сайт** след няколко минути.

Правилата, които пазят сайта подреден, са в [CONTRIBUTING.md](CONTRIBUTING.md). Прочети ги преди първата промяна.

До декември 2026 двете части бяха в отделни репота (`PGKNMA-Blog` и `pgknma-blog-backend`). Цялата им
история е тук; номерата `#…` в старите съобщения са от тях.

## Сигурност, автори и лиценз

Уязвимости се съобщават според [SECURITY.md](SECURITY.md), не в публичен issue.

Кодът е © 2025–2026 [Krumqnkata](https://github.com/Krumqnkata), [ythef0](https://github.com/ythef0) и
[lkbonev72](https://github.com/lkbonev72), с лиценз [GNU AGPL v3.0 или по-нова версия](LICENSE). Името,
логата, снимките и документите на училището не са част от него: виж NOTICE.md в [frontend](frontend/NOTICE.md)
и [backend](backend/NOTICE.md).
