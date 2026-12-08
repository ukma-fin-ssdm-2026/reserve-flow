"""Лише HTTPS (SEC-001): перенаправлення http → https і заголовок HSTS.

На Render TLS завершується на проксі, а до застосунку запит приходить уже по http
із заголовком `X-Forwarded-Proto`, де записано справжню схему запиту клієнта.
Тому рішення приймаємо за цим заголовком:

* `X-Forwarded-Proto: http` → `308 Permanent Redirect` на ту саму адресу з `https://`
  (308 зберігає метод і тіло, тож POST/PATCH не перетворяться на GET);
* `X-Forwarded-Proto: https` або запит одразу по https → відповідь із заголовком
  `Strict-Transport-Security`: браузер наступні рік звертається лише по https.

Без проксі (локальний запуск, тести) заголовка немає і нічого не змінюється: HSTS по
http не надсилаємо, бо браузер його все одно ігнорує, а локальний http не має ламатися.
Перевірку стану (`/api/v1/health`) не перенаправляємо: її викликає сам Render.
"""

from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

HSTS_HEADER = "Strict-Transport-Security"
HSTS_VALUE = "max-age=31536000; includeSubDomains"
EXEMPT_PATHS = frozenset({"/api/v1/health"})


def client_scheme(request: Request) -> str | None:
    """Схема запиту клієнта з `X-Forwarded-Proto` (перше значення), інакше — схема з'єднання.

    Повертає None, якщо проксі заголовка не передав і з'єднання не по https: тоді
    застосунок працює без проксі, і перенаправляти нікуди.
    """
    forwarded = request.headers.get("x-forwarded-proto")
    if forwarded:
        return forwarded.split(",")[0].strip().lower()
    return "https" if request.url.scheme == "https" else None


def https_redirect(request: Request) -> Response | None:
    """Відповідь-перенаправлення на https, якщо клієнт прийшов по http через проксі."""
    if client_scheme(request) != "http" or request.url.path in EXEMPT_PATHS:
        return None
    return RedirectResponse(str(request.url.replace(scheme="https")), status_code=308)


def add_hsts(request: Request, response: Response) -> Response:
    """Додає HSTS до відповіді, отриманої по https."""
    if client_scheme(request) == "https":
        response.headers[HSTS_HEADER] = HSTS_VALUE
    return response


# Використання ШІ: модуль написано за допомогою ШІ Claude.
