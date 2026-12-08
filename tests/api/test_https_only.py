"""Лише HTTPS (SEC-001): перенаправлення http → https за проксі і заголовок HSTS.

На Render справжню схему клієнта передає проксі в `X-Forwarded-Proto`; тут цей
заголовок задається вручну, як його поставив би проксі.
"""

import pytest
from fastapi.testclient import TestClient

from conftest import auth
from https_only import HSTS_VALUE
from main import app

pytestmark = pytest.mark.req("SEC-001")

HTTP = {"X-Forwarded-Proto": "http"}
HTTPS = {"X-Forwarded-Proto": "https"}


@pytest.mark.parametrize("method", ["GET", "POST", "PATCH"])
def test_http_behind_proxy_redirects_to_https_keeping_method(client, method):
    r = client.request(
        method,
        "/api/v1/slots?page=2",
        headers=HTTP,
        follow_redirects=False,
    )

    # 308, а не 301/302: метод і тіло запиту зберігаються
    assert r.status_code == 308
    assert r.headers["location"] == "https://testserver/api/v1/slots?page=2"


def test_redirect_happens_before_auth_so_token_never_travels_over_http(client):
    r = client.get("/api/v1/auth/me", headers={**HTTP, **auth("client")}, follow_redirects=False)

    assert r.status_code == 308


def test_https_behind_proxy_gets_hsts(client):
    r = client.get("/api/v1/auth/me", headers={**HTTPS, **auth("client")})

    assert r.status_code == 200
    assert r.headers["strict-transport-security"] == HSTS_VALUE


def test_first_value_of_forwarded_proto_wins(client):
    r = client.get("/", headers={"X-Forwarded-Proto": "HTTP, https"}, follow_redirects=False)

    assert r.status_code == 308


def test_direct_https_connection_gets_hsts(override_session):
    r = TestClient(app, base_url="https://testserver").get("/")

    assert r.headers["strict-transport-security"] == HSTS_VALUE


def test_local_http_without_proxy_is_untouched(client):
    r = client.get("/", follow_redirects=False)

    assert r.status_code == 200
    assert "strict-transport-security" not in r.headers


def test_health_check_is_not_redirected(client):
    r = client.get("/api/v1/health", headers=HTTP, follow_redirects=False)

    assert r.status_code != 308
    assert "strict-transport-security" not in r.headers


# Використання ШІ: тести написано за допомогою ШІ Claude.
