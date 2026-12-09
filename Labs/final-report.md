# Фінальний звіт — Reserve Flow (Team 3)

**Команда:** Анастасія Покормяк (@zarizanakulbabka), Анастасія Лавришин (@magicteamwinx), Марія Ромах (@regjine), Іван Балабанов (@Ivan-Balabanov)
**Версія:** `1.2.0` ([CHANGELOG](../CHANGELOG.md), тег `v1.2.0`) · **Стан:** `main` на 08.12.2026

**Reserve Flow** — система бронювання приміщень НаУКМА. Вона складається з REST API (FastAPI + PostgreSQL) і вебінтерфейсу (React + Vite). Клієнт шукає вільний слот і бронює його, постачальник підтверджує або відхиляє заявку, а система не дає двічі забронювати один слот. Адміністратор модерує приміщення, блокує користувачів і переглядає журнал дій. За добу до бронювання клієнт отримує нагадування.

---

## 1. Що зроблено

Вимоги: [FR/NFR](../docs/requirements/requirements.md), [історії](../docs/requirements/user-stories.md), [варіанти використання](../docs/requirements/use-cases.md). Стан кожної вимоги та тести до неї ведуться в [RTM](../docs/requirements/rtm.md), а в CI її перевіряє `scripts/check_traceability.py`.

**Реалізовано й перевірено тестами:**
- **US-007 / FR-003 — пошук вільних слотів:** фільтри за датою, часом, місткістю, корпусом, проєктором і укриттям, PERF-001.
- **UC-001 / FR-005, FR-006, FR-016 — бронювання:** транзакційне блокування від подвійного бронювання, заборона перетину з власними бронюваннями (`409 CLIENT_SCHEDULE_CONFLICT`) і слотів, що вже почались.
- **US-006 / FR-007 — скасування** клієнтом не пізніше ніж за 2 год, слот при цьому звільняється.
- **US-004 / FR-010 — постачальник підтверджує або відхиляє** заявку з обов'язковою причиною.
- **US-003 / FR-008, FR-009 — постачальник закриває або відкриває слот** з причиною. Якщо на слоті є активне бронювання, без додаткового підтвердження API повертає `409`; з підтвердженням (`confirm_cancel_bookings`) слот закривається, а бронювання скасовується з причиною й сповіщенням клієнту. У вебінтерфейсі — попередження й окрема кнопка «Закрити й скасувати бронювання».
- **FR-001, FR-002 — обліковий запис, вхід з JWT і RBAC** для трьох ролей. Вхід через Microsoft Entra ID НаУКМА з перевіркою підписаного токена ([#537](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/537)): застосунок зареєстровано в тенанті НаУКМА, на розгорнутому сервісі вхід увімкнено, пошту й ПІБ підтверджує університет. Перший вхід створює клієнта, а роль постачальника чи адміністратора призначає адміністратор у вкладці «Користувачі» із записом у журнал дій ([#546](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/546)). Самостійну реєстрацію з паролем ([#534](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/534), [#536](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/536), [#538](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/538)) у #546 прибрано, бо вона дозволяла вигадану адресу й самостійний вибір ролі постачальника. Вхід з паролем лишився для тестових акаунтів. Чужі дані повертають `403`/`404`.
- **FR-017 / US-009 — «Мій акаунт»:** зміна імені, налаштувань нагадувань і пароля ([#534](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/534)). Після зміни пароля всі раніше видані токени одразу перестають діяти ([#544](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/544)).
- **FR-011 — модерація приміщень:** постачальник подає запит на нове приміщення або зміну, адміністратор погоджує чи відхиляє з причиною ([#535](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/535)).
- **FR-012 / US-008 — блокування користувачів** адміністратором. Заблокований одразу втрачає доступ навіть з уже виданим токеном ([#539](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/539)). Приміщення заблокованого постачальника заморожуються: їх немає в пошуку, заявки `Pending` у них автоматично відхиляються зі сповіщенням клієнта, а адміністратор може призначити приміщенню іншого постачальника ([#547](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/547)).
- **SEC-001 — лише HTTPS:** запит по http на розгорнутому сервісі отримує `308` на https, відповіді по https містять заголовок HSTS ([#548](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/548)).
- **FR-013 — журнал дій:** кожна зміна пишеться в `AuditLog`, адміністратор переглядає й фільтрує журнал ([#533](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/533)).
- **FR-014, FR-015 / US-005, PERF-002, REL-002 — сповіщення й нагадування:** email і сповіщення у вебінтерфейсі про рішення щодо бронювання ([#541](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/541)). Фоновий планувальник надсилає нагадування за 24 год ([#542](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/542)). Невдалу відправку повторюємо до 3 разів із затримкою 1, 2, 4 хв ([#543](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/543)).
- **Вебінтерфейс:** вхід (з паролем і через Microsoft), пошук і бронювання, бронювання за роллю з діями, «Мої приміщення» постачальника, модерація, користувачі й журнал дій адміністратора, сповіщення, адаптивна верстка для телефона ([#522](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/522)).
- **FR-004 — інтерфейс українською й англійською** з перемикачем мови ([#529](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/529)).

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

**Сценарій демо:**
1. Учасник входить через Microsoft своєю поштою `@ukma.edu.ua` і стає клієнтом, а адміністратор у вкладці «Користувачі» може зробити його постачальником. Клієнт знаходить слот і бронює його з метою.
2. Постачальник бачить заявку з часом і аудиторією та підтверджує її.
3. Клієнт бачить статус «Підтверджено» і сповіщення, може скасувати бронювання.
4. Постачальник подає запит на нове приміщення, адміністратор його погоджує.
5. Адміністратор блокує користувача і бачить усі дії в журналі, зокрема зміну ролі.

Перший запит після простою може тривати до хвилини, поки «прокидається» безкоштовний інстанс Render.

---

## 3. Докази якості

- **CI:** [запуски `CI` на `main`](https://github.com/ukma-fin-ssdm-2026/reserve-flow/actions/workflows/ci.yml?query=branch%3Amain), зокрема на коміті тегу `v1.2.0`. Обов'язкові перевірки гілки `main`:
  - тести на PostgreSQL з покриттям;
  - лінтери й безпека;
  - актуальність OpenAPI;
  - UML;
  - тести продуктивності;
  - `web` (Vitest і збірка UI).
- **Тести й покриття:** 522 тести pytest і 50 тестів Vitest. Покриття API **97 %** за рядками й гілками, у CI діє поріг ≥ 80 % для кожного файлу. Звіт `htmlcov` зберігається як артефакт кожного запуску. Деталі — у [стратегії](../docs/testing/testing-strategy.md) і [плані тестування](../docs/validation/test-plan.md).
- **Статичний аналіз:** у [static-analysis.md](../docs/code-quality/static-analysis.md) описано знайдену й виправлену вразливість (CORS `*` разом із credentials). Огляд коду, згенерованого ШІ, — у [review-log.md](../docs/validation/review-log.md).
- **SonarQube Cloud до і після рефакторингу:** [sonarcloud-report.md](../docs/refactoring/sonarcloud-report.md). Наприклад, Cognitive Complexity у `search_slots` знизилась з 19 до 3, а в `check_traceability.py` — з 23 до 1. Quality Gate — Passed. Після #537 Sonar знайшов, що сесію зберігали в `sessionStorage` (S8475). Виправлено в #540: сесія тепер лише в пам'яті сторінки.
- **SemVer і CHANGELOG:** `1.0.0` → `1.0.1` (рефакторинг) → `1.1.0` (надійність, UI, багатомовність) → `1.2.0` (вхід через Microsoft і ролі від адміністратора, адміністрування, сповіщення). Нові можливості додано без зміни наявних контрактів API, тому версії MINOR. Версії від `1.0.1` мають теги, усі мають записи в [CHANGELOG](../CHANGELOG.md).
- **Надійність:** [звіт про надійність](../docs/reliability/reliability-report.md) і [пошук ризиків](../docs/reliability/scavenger-hunt.md), тести в [`tests/reliability/`](../tests/reliability/). Відкритих знахідок не лишилось: останню (№5) закрито в #530. Застосовані механізми:
  - тайм-аути до БД з `503` і `Retry-After`;
  - атомарні транзакції;
  - compare-and-set для статусів;
  - перевірка конфігурації на старті;
  - health check з запитом до БД.
- **CI/CD і DORA:** [dora-summary.md](../docs/ci-cd/dora-summary.md): 31 розгортання на тиждень, частка збоїв змін 5,8 %, медіана відновлення 25 хв. Ці метрики також рахує скрипт `scripts/dora_metrics.py` за GitHub API ([#545](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/545)); його результати збігаються з ручним підрахунком у межах 1–2 %.
- **Архітектура:**
  - [HLD](../docs/architecture/high-level-design.md);
  - [модель даних](../docs/architecture/data-model.md);
  - [ADR](../docs/architecture/decisions/);
  - [модель загроз](../docs/architecture/threat-model.md).

---

## 4. Відомі обмеження

Основні сценарії з [міні-ТЗ](../Project-Description.md) реалізовано і протестовано. Не зроблено або зроблено частково:

| Чого бракує | Вимога | Стан |
|---|---|---|
| Створення, редагування й видалення слотів постачальником; скасування бронювання постачальником | міні-ТЗ, функції 4 і 6 | немає: є закриття / відкриття слота й відхилення заявки |
| Ручне редагування довідника приміщень адміністратором | FR-012 | частково: є блокування користувачів, перегляд усіх бронювань і зміна постачальника приміщення (#547) |

**Відомі дефекти й ризики:**
- Листи надсилаються лише тоді, коли задано `RESEND_API_KEY` або SMTP. Без них лист лише записується в лог, а сповіщення у вебінтерфейсі працюють.
- Сесія живе лише в пам'яті сторінки (#540): після оновлення сторінки треба увійти знову.
- Зауваження SonarQube Cloud до ланцюга постачання CI (S8541/S8544: встановлення без lock-файлу з хешами) прийнято, план виправлення описано в [sonarcloud-report.md](../docs/refactoring/sonarcloud-report.md).
- SEC-001 виконано частково: HTTPS увімкнено в коді (#548), а шифрування персональних даних at rest покладається лише на шифрування диска провайдера БД; шифрування полів (pgcrypto), заплановане в HLD, не зроблено.
- Безкоштовний Render засинає після простою.

**Що зробили б далі:**
1. CRUD слотів постачальником і скасування бронювання постачальником.
2. Редагування довідника приміщень адміністратором.
3. Вимкнути вхід з паролем на розгорнутому сервісі після захисту й лишити тестові акаунти лише локально: реальні користувачі вже входять через Microsoft.

У процесі: швидший огляд PR (88 % часу виконання змін — це очікування злиття) і тестовий дублер часу замість прив'язки тестів до дат.

---

## 5. Хто що зробив

> Кожен перевіряє свій рядок. Ролі — у [статуті, §2](../TeamCharter.md), а нотатки «Використання ШІ» — у [статуті, §9](../TeamCharter.md) і в артефактах кожної лаби.

- **Анастасія Покормяк** — Documentation Lead, Release Manager, Test Strategist. Вхід через Microsoft Entra ID ([#537](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/537)), призначення ролей адміністратором замість самостійної реєстрації ([#546](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/546)), лише HTTPS і HSTS ([#548](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/548)), автоматичний підрахунок DORA разом з Іваном ([#545](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/545)), повторні спроби нагадувань ([#543](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/543)), сесія в пам'яті замість `sessionStorage` для Sonar ([#540](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/540)), вебінтерфейс React ([#522](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/522)), час і аудиторія в бронюваннях ([#524](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/524)), демо-слоти ([#523](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/523)), журнал дій ([#236](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/236)), нагадування через TDD ([#276](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/276), [#443](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/443)), перевірка конфігурації на старті ([#471](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/471)). Стратегія і план тестування ([#298](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/298), [#359](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/359)), звіт про надійність ([#472](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/472)), релізи 1.1.0 і 1.2.0 ([#520](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/520)), фінальний звіт, UML і ADR-001.
- **Анастасія Лавришин** — керівниця трекера, Traceability та Integration Lead, аналітик відмов і даних CI/CD. Реєстрація і «Мій акаунт» ([#534](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/534)), анулювання токенів після зміни пароля ([#544](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/544)), заморожування приміщень заблокованого постачальника і зміна постачальника приміщення ([#547](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/547)), редизайн вебінтерфейсу ([#551](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/551)), автентифікація JWT ([#162](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/162), [#237](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/237)) і MCP-сервер ([#187](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/187)); CI: перевірка OpenAPI і GitHub Pages ([#177](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/177)), тести на PostgreSQL з покриттям ([#284](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/284)), поріг покриття для кожного файлу ([#302](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/302)), простежуваність «вимога ↔ тест» ([#351](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/351)); RTM; безпека: CORS ([#220](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/220)), pre-commit і detect-secrets ([#221](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/221)); рефакторинг із характеризаційними тестами ([#430](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/430), [#432](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/432)); надійність ([#437](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/437), [#474](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/474), [#475](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/475), [#476](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/476)); дані DORA і докази ([#488](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/488), [#510](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/510)).
- **Марія Ромах** — Quality та Testing Lead, супроводжувач репозиторію. Модель даних і загроз ([#105](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/105)), кімнати й слоти на БД ([#163](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/163), [#238](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/238)), лінтери в CI ([#214](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/214)), тест продуктивності PT-001 ([#347](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/347)), тести надійності в CI ([#483](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/483)), `paths-ignore` і `concurrency` ([#513](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/513)), пошук слотів у SQL — остання знахідка надійності ([#530](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/530)), перемикач мови UA / EN ([#529](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/529)), журнал дій для адміністратора ([#533](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/533)), модерація приміщень ([#535](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/535)), реєстрація лише з `@ukma.edu.ua` ([#536](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/536), [#538](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/538)), блокування користувачів ([#539](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/539)), сповіщення email і у вебінтерфейсі ([#541](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/541)), фонові нагадування ([#542](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/542)), підняття сервісу на Render.
- **Іван Балабанов** — Requirements та Backend Lead, супровід CI. Функціональні вимоги ([#51](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/51)), HLD ([#102](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/102)), обробка помилок ([#157](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/157)), правило скасування ([#277](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/277)), звіт SonarQube Cloud ([#378](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/378)), валідація ([#478](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/478)), рефакторинг `update_booking` ([#492](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/492)), аналіз DORA ([#516](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/516)), скрипт автоматичного підрахунку DORA (почато в [#518](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/518), доопрацьовано й злито в [#545](https://github.com/ukma-fin-ssdm-2026/reserve-flow/pull/545)).

---

*Використання ШІ: чернетку звіту зібрано за допомогою Claude Code з артефактів, історії PR і комітів репозиторію. Числа звірено з CI і локальним запуском тестів. Кожен учасник перевіряє рядок про свій внесок.*
