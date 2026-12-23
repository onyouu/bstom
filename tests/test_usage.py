"""Developer mode shows what the server's OpenRouter key has spent, without ever showing the key."""
import httpx
import pytest
from fastapi.testclient import TestClient

import bstom.app as appmod
from developer import sign_in_developer
from bstom.app import app, settings

SITE = "https://demo-share.trycloudflare.com"
KEY_REPLY = {"data": {"label": "sk-or-v1-abc...xyz", "limit": 100, "usage": 78.97, "limit_remaining": 21.03,
                      "limit_reset": None, "usage_daily": 1.13, "usage_weekly": 1.13, "usage_monthly": 77.72}}


@pytest.fixture
def openrouter(tmp_path, monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=KEY_REPLY)

    monkeypatch.setattr(appmod, "usage_transport", httpx.MockTransport(handler))
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "openrouter_api_key", "fake-openrouter-key")
    monkeypatch.setattr(settings, "share_open", True)
    monkeypatch.setattr(settings, "share_code", "fake-share-code")
    monkeypatch.setattr(settings, "dev_email", "dev@example.com")
    monkeypatch.setattr(appmod, "usage_cache", {"at": 0.0, "data": None})
    monkeypatch.setattr(appmod, "visitors", {})
    return seen


def test_usage_is_for_the_developer_only_and_never_shows_the_key(openrouter):
    with TestClient(app, base_url=SITE, headers={"origin": SITE}) as guest:
        guest.get("/")
        assert guest.get("/api/dev/usage").status_code == 403
        assert not openrouter
        sign_in_developer(guest)
        reply = guest.get("/api/dev/usage")
    body = reply.json()
    assert body["available"] and body["limit"] == 100 and body["used"] == 78.97 and body["remaining"] == 21.03
    assert body["today"] == 1.13 and body["month"] == 77.72
    assert "fake-openrouter-key" not in reply.text and "sk-or" not in reply.text
    assert openrouter[0].headers["authorization"] == "Bearer fake-openrouter-key"


def test_usage_is_cached_unless_asked_fresh(openrouter):
    with TestClient(app) as local:
        local.get("/api/dev/usage"), local.get("/api/dev/usage")
        assert len(openrouter) == 1
        local.get("/api/dev/usage?fresh=true")
        assert len(openrouter) == 2


def test_usage_says_why_it_is_missing(openrouter, monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    with TestClient(app) as local:
        assert local.get("/api/dev/usage").json()["reason"] == "no_key"
    monkeypatch.setattr(settings, "openrouter_api_key", "fake-openrouter-key")

    def down(request):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(appmod, "usage_transport", httpx.MockTransport(down))
    with TestClient(app) as local:
        body = local.get("/api/dev/usage?fresh=true").json()
    assert not body["available"] and body["reason"] == "unreachable"
