# Журнал змін

Усі помітні зміни проєкту Reserve Flow записуються в цей файл.

Формат — [Keep a Changelog](https://keepachangelog.com/uk/1.1.0/), версії — за [семантичним версіонуванням](https://semver.org/lang/uk/). Номер версії однаковий у `pyproject.toml`, `src/api/config.py` (`API_VERSION`, він же `info.version` в OpenAPI), цьому файлі й git-тегі `vX.Y.Z`.

## [Unreleased]

## [1.1.0] - 2026-12-04

Реліз надійності (Лаб 9), аналітики CI/CD (Лаб 10) і вебінтерфейсу для фінального захисту. Нові можливості, перевірки й коди помилок додано без зміни наявних контрактів API, тож версія — **MINOR**.

### Added

- Вебінтерфейс `web/` (React + Vite): вхід, пошук вільних слотів з фільтрами й групуванням за днями, бронювання з метою (клієнт), закриття слота з причиною (постачальник), список бронювань з діями за роллю (скасувати / підтвердити / відхилити), адаптивна верстка для телефона. CI-джоба `web` (тести Vitest і збірка); UI публікується на GitHub Pages разом з документацією API (`/reserve-flow/app/`) і працює з API на Render (#522).
- `BookingOut.slot`: час початку й кінця слота та кімната (назва, корпус, номер аудиторії) у відповідях `GET /api/v1/bookings` і `GET /api/v1/bookings/{id}` — два запити `IN` на сторінку, без N+1. Поле додано, наявні поля не змінились (#524).
- Демо-слоти: `seed.py` додає майбутні слоти на 14 днів (будні, 5 пар, обидві тестові кімнати) з детермінованими ID, лише відсутні — на Render завжди є що забронювати для живого демо (#523).

- Перевірка конфігурації на старті (`src/api/config_check.py`): `JWT_SECRET` ≥ 32 символи, `ACCESS_TOKEN_EXPIRE_MINUTES` — ціле число 5–1440, задано `DATABASE_URL` або `POSTGRES_PASSWORD`. Якщо щось не так, сервер не стартує і пише в лог `CRITICAL` з назвами змінних, без значень секретів — швидка відмова замість «здорового» сервера, що дає `500`/`401` на кожен запит (#471, знахідка №8).
- Заборона бронювати слот, що вже почався: `409 SLOT_ALREADY_STARTED` з логуванням (#478, знахідка №9a).
- Валідація вхідних полів: `purpose` обрізається від пробілів і має бути 3–200 символів, `reason` — до 500 символів; порушення → `422 VALIDATION_ERROR` (#478, #515, знахідка №13).
- CI: окремий крок «Reliability tests (tests/reliability)» в обов'язковій перевірці «Tests with coverage» (#483); `paths-ignore` для змін лише в документації на `main` і `concurrency` зі скасуванням застарілих запусків PR (#513).

### Changed

- `routes/bookings.py::update_booking` розбито на менші функції (перевірка переходу, звільнення слота, збереження статусу) без зміни поведінки (#492, #404).
- Тести не залежать від дати запуску: фіксований «зараз» для сервісу бронювання (#492).
- Dependabot групує оновлення в один PR на екосистему (#446); згенерований `htmlcov/` прибрано з git, звіт покриття — артефакт CI (#444).

### Fixed

- Нагадування про бронювання плануються через `compute_reminder_time`: для слота, що починається менш ніж за 24 год, нагадування більше не потрапляє в минуле, а для слота, що вже почався, не створюється (#443, #421; знахідка R-06 з `docs/reliability/scavenger-hunt.md`).
- Заголовок `X-Correlation-ID` від клієнта перевіряється: приймається лише `[A-Za-z0-9-]{1,64}`, інакше генерується новий UUID, а в лог іде попередження без «сирого» значення — захист від підробки ID і log injection (#468, знахідка №11).
- `GET /api/v1/bookings`: фільтр доступу за роллю, підрахунок і пагінація виконуються в БД (`JOIN`, `COUNT`, `ORDER BY created_at, id`, `OFFSET`/`LIMIT`) замість завантаження всієї таблиці й фільтрації в Python; прибрано N+1 запитів для постачальника — 3 SQL-запити на сторінку незалежно від розміру БД. Формат відповіді не змінився (#467, знахідка №5).
- `GET /api/v1/health` перевіряє БД (`SELECT 1`): `200 {"status": "healthy", "db": "ok"}` або `503 {"status": "unhealthy", "db": "unavailable"}` без внутрішніх деталей — Render (`healthCheckPath`) бачить реальний стан сервісу. Маршрут перенесено в `routes/health.py` (раніше — мертвий модуль); `operationId` і шлях `/health` без змін (#458, знахідка №7).
- Експорт OpenAPI на старті (`main.py::_export_openapi_on_startup`) можна вимкнути через `EXPORT_OPENAPI=0` (прописано в `Dockerfile` та `render.yaml`), помилка імпорту `yaml` більше не маскується як «модуль export_openapi не знайдено», а помилки файлової системи логуються зі стеком через `logging.exception` (знахідка №10).
- `services/bookings.py::create_booking` перехоплює `except Exception:` замість `BaseException`: системні сигнали завершення (`SystemExit`, `KeyboardInterrupt`) більше не викликають мережевий `session.rollback()` і не затримують graceful shutdown воркера (знахідка №12).
- `StarletteHTTPException` із кодом 4xx поза 401/403/404/405 тепер отримує `code = "BAD_REQUEST"` замість `"INTERNAL_ERROR"`, а `"INTERNAL_ERROR"` залишається лише для 5xx — помилки клієнта не маскуються під збої сервера (знахідка №14).

## [1.0.1] - 2026-11-09

Реліз рефакторингу (Лаб 8). Зовнішня поведінка API не змінилась: усі тести, що були до рефакторингу, зелені (235 → 258 passed, 0 failed). Метрики до/після — у [`docs/refactoring/sonarcloud-report.md`](docs/refactoring/sonarcloud-report.md).

### Refactoring

- `scripts/check_traceability.py`: **Extract Method** + **Decompose Conditional** — `main` і `scan_tests` розбито на малі функції, вкладену `visit` винесено на рівень модуля; Cognitive Complexity функцій 23 / 20 → 1 / 1, файлу 57 → 40 (#430, #402). Виконано з ШІ-агентом; спершу додано 4 тести на непокриті гілки.
- `src/api/routes/slots.py`: **Extract Method** + **Decompose Conditional** — з `search_slots` винесено `_validate_time_range`, `_build_slots_query`, `_matches_slot_filter`; Cognitive Complexity функції 19 → 3 (#438, #403).
- `src/api/services/notifications.py`, `src/api/services/bookings.py`: **Replace Magic Number with Constant** — одна константа `REMINDER_LEAD` замість двох копій `timedelta(hours=24)` (#423, #405).
- `src/api/mcp_server.py`: **Remove Dead Code** — прибрано ключ `get_health_api_v1_health_get` з `TOOL_NAMES` (такої операції в API немає); перед цим додано 9 характеризаційних тестів (#432, #413).

### Fixed

Виправлення надійності з Лаб 9, злиті в `main` між 1.0.0 і 1.0.1 (#437, `docs/reliability/scavenger-hunt.md`):

- Тайм-аути до бази даних (з'єднання, пул, запит, блокування `FOR UPDATE`); перевищення → `503 SERVICE_UNAVAILABLE` з `Retry-After` замість «зависання» API.
- Обробники з синхронною сесією БД більше не блокують цикл подій (`def` замість `async def`).
- Бронювання, нагадування й запис аудиту зберігаються в одній транзакції.
- Зміна статусу бронювання захищена від гонки (умовний `UPDATE … WHERE status = …`): конфлікт → `409` замість хибного `200`.

## [1.0.0] - 2026-11-05

Стан до Лаб 8 — гілка [`pre-refactor`](https://github.com/ukma-fin-ssdm-2026/reserve-flow/tree/pre-refactor) (`3cbd8ae`). REST API `/api/v1` на FastAPI + PostgreSQL: вхід з JWT і ролями (клієнт, постачальник, адмін), пошук вільних слотів з фільтрами, закриття слотів постачальником, повний цикл бронювання в БД (створення з транзакційним блокуванням, перегляд, підтвердження, скасування не пізніше ніж за 2 години), аудит змін статусу. Номер `1.0.0` раніше був лише в `API_VERSION`; git-тегу для нього немає.

[Unreleased]: https://github.com/ukma-fin-ssdm-2026/reserve-flow/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/ukma-fin-ssdm-2026/reserve-flow/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/ukma-fin-ssdm-2026/reserve-flow/compare/3cbd8ae...v1.0.1
[1.0.0]: https://github.com/ukma-fin-ssdm-2026/reserve-flow/tree/pre-refactor

---

Використання ШІ: журнал змін підготовано за допомогою Claude (Anthropic) на основі описів PR #423, #430, #432, #437, #438, #443, #444, #446, #471, #474–#478, #481, #483, #492, #513, #515; перевірено учасниками
команди.
