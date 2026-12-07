# Фінальний звіт — Reserve Flow (Team 3)

**Команда:** Анастасія Покормяк (@zarizanakulbabka), Анастасія Лавришин (@magicteamwinx), Марія Ромах (@regjine), Іван Балабанов (@Ivan-Balabanov)
**Версія:** `1.1.0` ([CHANGELOG](../CHANGELOG.md), тег `v1.1.0`) · **Стан:** `main` на 08.12.2026

**Reserve Flow** — система бронювання приміщень НаУКМА. Вона складається з REST API (FastAPI + PostgreSQL) і вебінтерфейсу (React + Vite). Клієнт шукає вільний слот і бронює його, постачальник підтверджує або відхиляє заявку, а система не дає двічі забронювати один слот.

---

## 1. Що зроблено

Вимоги: [FR/NFR](../docs/requirements/requirements.md), [історії](../docs/requirements/user-stories.md), [варіанти використання](../docs/requirements/use-cases.md). Стан кожної вимоги та тести до неї ведуться в [RTM](../docs/requirements/rtm.md), а в CI її перевіряє `scripts/check_traceability.py`.

**Реалізовано й перевірено тестами:**
- **US-007 / FR-003 — пошук вільних слотів:** фільтри за датою, часом, місткістю, корпусом, проєктором і укриттям, PERF-001.
- **UC-001 / FR-005, FR-006, FR-016 — бронювання:** транзакційне блокування від подвійного бронювання, заборона перетину з власними бронюваннями (`409 CLIENT_SCHEDULE_CONFLICT`) і слотів, що вже почались.
- **US-006 / FR-007 — скасування** клієнтом не пізніше ніж за 2 год, слот при цьому звільняється.
- **US-004 / FR-010 — постачальник підтверджує або відхиляє** заявку з обов'язковою причиною.
- **US-003 / FR-008, FR-009 — постачальник закриває або відкриває слот** з причиною. Якщо на слоті є активне бронювання, потрібне додаткове підтвердження.
- **FR-001, FR-002 — вхід з JWT і RBAC** для трьох ролей. Чужі дані повертають `403`/`404`.
- **FR-013 — журнал дій:** кожна зміна статусу пишеться в `AuditLog`.
- **Вебінтерфейс:** вхід, пошук і бронювання, списки бронювань за роллю з діями, адаптивна верстка для телефона.
- **FR-004 — інтерфейс українською й англійською** з перемикачем мови (#529).

Частково зроблені й не зроблені вимоги, з причинами, описано в розділі 4.

---

## 2. Як запустити і перевірити

| Що | Де |
|---|---|
| Вебінтерфейс (GitHub Pages → API на Render) | https://ukma-fin-ssdm-2026.github.io/reserve-flow/app/ |
| Swagger UI розгорнутого API (Render) | https://reserve-flow.onrender.com/api-docs |
| Перевірка стану з перевіркою БД | https://reserve-flow.onrender.com/api/v1/health |
| Документація OpenAPI | https://ukma-fin-ssdm-2026.github.io/reserve-flow/ |
| Локальний запуск API і UI | [README → «Запуск API»](../README.md), [web/README.md](../web/README.md) |

**Тестові акаунти:** `client@ukma.edu.ua` (клієнт), `provider@ukma.edu.ua` (постачальник), `admin@ukma.edu.ua` (адміністратор). Пароль задає змінна `SEED_USER_PASSWORD` (секрет у Render). Для демо його надаємо викладачеві на захисті, а локально це ваше значення з `.env`. Під час старту `seed.py` додає майбутні слоти на 14 днів, тож у демо завжди є що забронювати (#523).

**Сценарій демо:** клієнт знаходить слот → бронює з метою → постачальник бачить заявку з часом і аудиторією → підтверджує → клієнт бачить статус «Підтверджено» і може скасувати бронювання.

Перший запит після простою може тривати до хвилини, поки «прокидається» безкоштовний інстанс Render.

---

## 3. Докази якості

- **CI:** [запуск `CI` на коміті тегу `v1.1.0`](https://github.com/ukma-fin-ssdm-2026/reserve-flow/actions/runs/47903449358) (`f162eff`). Обов'язкові перевірки гілки `main`:
  - тести на PostgreSQL з покриттям;
  - лінтери й безпека;
  - актуальність OpenAPI;
  - UML;
  - тести продуктивності;
  - `web` (Vitest і збірка UI).
- **Тести й покриття:** 381 тест pytest і 19 тестів Vitest. Покриття API **98 %** за рядками й гілками, у CI діє поріг ≥ 80 % для кожного файлу. Звіт `htmlcov` зберігається як артефакт кожного запуску. Деталі — у [стратегії](../docs/testing/testing-strategy.md) і [плані тестування](../docs/validation/test-plan.md).
- **Статичний аналіз:** у [static-analysis.md](../docs/code-quality/static-analysis.md) описано знайдену й виправлену вразливість (CORS `*` разом із credentials). Огляд коду, згенерованого ШІ, — у [review-log.md](../docs/validation/review-log.md).
- **SonarQube Cloud до і після рефакторингу:** [sonarcloud-report.md](../docs/refactoring/sonarcloud-report.md). Наприклад, Cognitive Complexity у `search_slots` знизилась з 19 до 3, а в `check_traceability.py` — з 23 до 1. Quality Gate — Passed.
- **SemVer і CHANGELOG:** `1.0.0` → `1.0.1` (рефакторинг) → `1.1.0` (надійність, UI, багатомовність). Версії `1.0.1` і `1.1.0` мають теги, усі три мають записи в [CHANGELOG](../CHANGELOG.md).
- **Надійність:** [звіт про надійність](../docs/reliability/reliability-report.md) і [пошук ризиків](../docs/reliability/scavenger-hunt.md), тести в [`tests/reliability/`](../tests/reliability/). Відкритих знахідок не лишилось: останню (№5) закрито в #530. Застосовані механізми:
  - тайм-аути до БД з `503` і `Retry-After`;
  - атомарні транзакції;
  - compare-and-set для статусів;
  - перевірка конфігурації на старті;
  - health check з запитом до БД.
- **CI/CD і DORA:** [dora-summary.md](../docs/ci-cd/dora-summary.md): 31 розгортання на тиждень, частка збоїв змін 5,8 %, медіана відновлення 25 хв.
- **Архітектура:**
  - [HLD](../docs/architecture/high-level-design.md);
  - [модель даних](../docs/architecture/data-model.md);
  - [ADR](../docs/architecture/decisions/);
  - [модель загроз](../docs/architecture/threat-model.md).

---

## 4. Відомі обмеження

Ми свідомо зосередились на основному сценарії бронювання й довели його до стану «протестовано, трасовано, розгорнуто». Решту вимог з [міні-ТЗ](../Project-Description.md) не зроблено або зроблено частково:

| Чого бракує | Вимога | Стан |
|---|---|---|
| Реєстрація клієнта (є лише вхід за тестовими акаунтами) | FR-001 | частково |
| Відправка нагадувань email / push з повторними спробами | FR-014, FR-015, REL-002 | частково: запис `Notification` створюється, але сервісу доставки немає |
| Створення, редагування й видалення слотів постачальником; скасування бронювання постачальником | міні-ТЗ, функції 4 і 6 | немає: є закриття / відкриття слота й відхилення заявки |
| Додавання й редагування кімнат з модерацією адміністратора | FR-011 | немає |
| Адмін-панель: блокування користувачів і ресурсів, редагування довідника | FR-012 | частково: заблокований користувач не входить, але заблокувати його через API не можна |
| Перегляд і фільтрація журналу дій адміністратором | FR-013 | частково: журнал пишеться, але ендпоінта для перегляду немає |

**Відомі дефекти й ризики:**
- Зауваження SonarQube Cloud до ланцюга постачання CI (S8541/S8544: встановлення без lock-файлу з хешами) прийнято, план виправлення описано в [sonarcloud-report.md](../docs/refactoring/sonarcloud-report.md).
- Безкоштовний Render засинає після простою.

**Що зробили б далі:**
1. Реєстрацію і блокування користувачів.
2. CRUD слотів і модерацію кімнат.
3. Перегляд журналу адміністратором.
4. Сервіс доставки нагадувань.

У процесі: швидший огляд PR (88 % часу виконання змін — це очікування злиття) і тестовий дублер часу замість прив'язки тестів до дат.

---

## 5. Хто що зробив

> Кожен перевіряє свій рядок. Ролі — у [статуті, §2](../TeamCharter.md), а нотатки «Використання ШІ» — у [статуті, §9](../TeamCharter.md) і в артефактах кожної лаби.

- **Анастасія Покормяк** — Documentation Lead, Release Manager, Test Strategist. Вебінтерфейс React ([#522](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/522)), час і аудиторія в бронюваннях ([#524](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/524)), демо-слоти ([#523](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/523)), журнал дій ([#236](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/236)), нагадування через TDD ([#276](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/276), [#443](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/443)), перевірка конфігурації на старті ([#471](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/471)). Стратегія і план тестування ([#298](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/298), [#359](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/359)), звіт про надійність ([#472](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/472)), реліз 1.1.0 ([#520](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/520)), UML і ADR-001.
- **Анастасія Лавришин** — керівниця трекера, Traceability та Integration Lead, аналітик відмов і даних CI/CD. Автентифікація JWT ([#162](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/162), [#237](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/237)) і MCP-сервер ([#187](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/187)); CI: перевірка OpenAPI і GitHub Pages ([#177](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/177)), тести на PostgreSQL з покриттям ([#284](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/284)), поріг покриття для кожного файлу ([#302](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/302)), простежуваність «вимога ↔ тест» ([#351](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/351)); RTM; безпека: CORS ([#220](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/220)), pre-commit і detect-secrets ([#221](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/221)); рефакторинг із характеризаційними тестами ([#430](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/430), [#432](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/432)); надійність ([#437](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/437), [#474](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/474), [#475](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/475), [#476](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/476)); дані DORA і докази ([#488](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/488), [#510](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/510)).
- **Марія Ромах** — Quality та Testing Lead. Модель даних і загроз ([#105](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/105)), кімнати й слоти на БД ([#163](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/163), [#238](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/238)), лінтери в CI ([#214](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/214)), тест продуктивності PT-001 ([#347](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/347)), тести надійності в CI ([#483](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/483)), `paths-ignore` і `concurrency` ([#513](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/513)), пошук слотів у SQL — остання знахідка надійності ([#530](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/530)), перемикач мови UA / EN ([#529](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/529)).
- **Іван Балабанов** — Requirements та Backend Lead, супровід CI. Функціональні вимоги ([#51](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/51)), HLD ([#102](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/102)), обробка помилок ([#157](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/157)), правило скасування ([#277](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/277)), звіт SonarQube Cloud ([#378](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/378)), валідація ([#478](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/478)), рефакторинг `update_booking` ([#492](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/492)), аналіз DORA ([#516](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/516)).

---

*Використання ШІ: чернетку звіту зібрано за допомогою Claude Code з артефактів, історії PR і комітів репозиторію. Числа звірено з CI і локальним запуском тестів. Кожен учасник перевіряє рядок про свій внесок.*
