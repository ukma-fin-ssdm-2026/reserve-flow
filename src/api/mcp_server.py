"""MCP-сервер Reserve Flow: обгортка FastAPI над інструментами агента.

Генерує інструменти з OpenAPI-схеми FastAPI (рішення FastMCP.from_fastapi):
кожна кінцева точка API стає інструментом агента без дублювання логіки.

Запуск у терміналі (з кореня репо):
    python src/api/mcp_server.py

Перевірка в MCP Inspector:
    npx @modelcontextprotocol/inspector python src/api/mcp_server.py
"""

import os
import sys
from pathlib import Path

# Імпортуємо модулі API так само, як uvicorn (через sys.path)
API_DIR = Path(__file__).resolve().parent
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

try:
    from fastmcp import FastMCP
except ImportError:
    sys.exit("fastmcp не встановлено. Запустіть: pip install -r requirements-mcp.txt")

from main import app  # noqa: E402
from mocks import USER_ADMIN_ID, USER_CLIENT_ID, USER_PROVIDER_ID  # noqa: E402
from security import create_access_token  # noqa: E402

# Користувач за замовчуванням — клієнт. Щоб агент діяв як постачальник
# або адмін: RESERVE_FLOW_ROLE=provider python src/api/mcp_server.py
AGENT_USERS = {
    "client": (USER_CLIENT_ID, "Client"),
    "provider": (USER_PROVIDER_ID, "Provider"),
    "admin": (USER_ADMIN_ID, "Admin"),
}
AGENT_ROLE = os.environ.get("RESERVE_FLOW_ROLE", "client").lower()
if AGENT_ROLE not in AGENT_USERS:
    sys.exit(f"RESERVE_FLOW_ROLE має бути одним із: {', '.join(AGENT_USERS)}")


def _add_token(request):
    """httpx auth-хук: додає свіжий JWT до кожного запиту агента."""
    token = os.environ.get("RESERVE_FLOW_TOKEN") or create_access_token(*AGENT_USERS[AGENT_ROLE])
    request.headers["Authorization"] = f"Bearer {token}"
    return request


# Короткі назви інструментів замість автоматичних operationId FastAPI
# (напр. search_slots_api_v1_slots_get): агенту легше обрати потрібний.
# Ключ — operationId з app.openapi(); кожна операція API має рівно одну назву
# (tests/test_mcp_server.py).
TOOL_NAMES = {
    "health_check_api_v1_health_get": "check_health",
    # bandit B105 — хибне спрацювання: ключ містить «token», а значення — назва інструмента
    "issue_token_api_v1_auth_token_post": "issue_token",  # nosec B105
    "read_me_api_v1_auth_me_get": "who_am_i",
    "patch_me_api_v1_auth_me_patch": "update_my_profile",
    "post_my_password_api_v1_auth_me_password_post": (  # pragma: allowlist secret
        "change_my_password"
    ),
    "microsoft_config_api_v1_auth_microsoft_config_get": "microsoft_login_config",
    "microsoft_login_api_v1_auth_microsoft_post": "microsoft_login",
    "search_slots_api_v1_slots_get": "search_slots",
    "patch_slot_api_v1_slots__slot_id__patch": "update_slot_availability",
    "list_rooms_api_v1_rooms_get": "list_rooms",
    "create_room_request_api_v1_rooms_post": "submit_room_request",
    "edit_room_request_api_v1_rooms__room_id__patch": "edit_room_request",
    "get_room_api_v1_rooms__room_id__get": "get_room",
    "create_booking_api_v1_bookings_post": "create_booking",
    "get_bookings_api_v1_bookings_get": "list_bookings",
    "get_booking_api_v1_bookings__booking_id__get": "get_booking",
    "update_booking_api_v1_bookings__booking_id__patch": "change_booking_status",
    "list_notifications_api_v1_notifications_get": "list_notifications",
    "mark_notification_read_api_v1_notifications__notification_id__patch": "mark_notification_read",
    "list_audit_logs_api_v1_admin_audit_logs_get": "list_audit_logs",
    "list_admin_rooms_api_v1_admin_rooms_get": "list_rooms_for_moderation",
    "moderate_room_request_api_v1_admin_rooms__room_id__patch": "moderate_room",
    "reassign_room_provider_request_api_v1_admin_rooms__room_id__provider_patch": (
        "reassign_room_provider"
    ),
    "list_admin_users_api_v1_admin_users_get": "list_users",
    "update_admin_user_block_api_v1_admin_users__user_id__patch": "set_user_blocked",
    "update_admin_user_role_api_v1_admin_users__user_id__role_patch": "set_user_role",
}

mcp = FastMCP.from_fastapi(
    app=app,
    name="Reserve Flow",
    mcp_names=TOOL_NAMES,
    # Кожен виклик інструмента йде з JWT тестового користувача
    httpx_client_kwargs={"auth": _add_token},
)


if __name__ == "__main__":
    # fastmcp run бере назву об'єкта або запускає stdio-транспорт напряму
    mcp.run()

# Використання ШІ: при написанні коду використано допомогу ШІ Claude
# на основі прикладу курсу (FastMCP.from_fastapi). Код перевірено учасниками команди.
# Лаб 8 (#413): видалено мертвий ключ get_health_api_v1_health_get (операції з таким operationId
# немає: роутер routes/health.py не підключено) після характеризаційних тестів; ШІ — Claude Code.
