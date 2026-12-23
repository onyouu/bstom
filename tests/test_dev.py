import pytest
from fastapi.testclient import TestClient

import bstom.app as appmod
from developer import sign_in_developer
from bstom.app import app, device_of, settings

SITE = "https://demo-share.trycloudflare.com"
PHONE = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/25.0 Chrome/121 Mobile Safari/537.36"


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "share_code", "fake-share-code")
    monkeypatch.setattr(settings, "share_open", True)
    monkeypatch.setattr(settings, "share_max_tables", 10)
    monkeypatch.setattr(settings, "dev_email", "dev@example.com")
    monkeypatch.setattr(appmod, "shared_tables", 0)
    monkeypatch.setattr(appmod, "visitors", {})
    monkeypatch.setattr(appmod, "account_books", {})
    (tmp_path / "00000000-0000-0000-0000-000000000001.json").write_text(
        '{"id":"00000000-0000-0000-0000-000000000001","topic":"지난 주제","mode":"mock","source":"share",'
        '"visitor":"abcdabcdabcdabcd","user_name":"하늘","messages":[{"speaker":"user","name":"나","text":"안녕","timestamp":1}]}',
        encoding="utf-8")
    with TestClient(app, base_url=SITE, headers={"origin": SITE}) as dev, \
            TestClient(app, base_url=SITE, headers={"origin": SITE, "user-agent": PHONE}) as guest:
        yield dev, guest


def test_only_the_operators_google_address_opens_the_developer_view(server, monkeypatch):
    dev, guest = server
    guest.get("/")
    assert guest.get("/api/dev/overview").status_code == 403
    assert guest.get("/api/dev/sessions/00000000-0000-0000-0000-000000000001").status_code == 403
    # Naming yourself "개발자" is not enough, nor is signing in with another address, nor the old key.
    guest.post("/api/sessions", json={"topic": "주제", "mode": "mock", "user_name": "개발자"})
    sign_in_developer(guest, "someone@example.com")
    assert guest.get("/api/dev/overview").status_code == 403 and guest.get("/api/account").json()["developer"] is False
    assert guest.post("/api/dev/login", json={"key": "fake-dev-key"}).status_code in (404, 405)
    sign_in_developer(dev, "Dev@Example.com")
    assert dev.get("/api/dev/overview").status_code == 200 and dev.get("/api/account").json()["developer"] is True
    # Forgetting the Google account closes it at once.
    assert dev.post("/api/account/unlink", json={}).status_code == 200
    assert dev.get("/api/dev/overview").status_code == 403


def test_the_developer_view_is_closed_when_no_address_is_set(server, monkeypatch):
    dev, _ = server
    sign_in_developer(dev, "")
    monkeypatch.setattr(settings, "dev_email", " ")
    assert dev.get("/api/dev/overview").status_code == 403


def test_a_cookie_signed_with_the_entry_code_is_never_the_developer(server):
    dev, _ = server
    who = sign_in_developer(dev)
    with TestClient(app, base_url=SITE, headers={"origin": SITE}) as friend:
        friend.cookies.set("bstom_share", f"{who}.{appmod.share_sign(who, b'fake-share-code')}")
        assert friend.get("/api/dev/overview").status_code == 403


def test_developer_sees_who_is_on_and_what_they_talk_about(server):
    dev, guest = server
    guest.get("/")
    made = guest.post("/api/sessions", json={"topic": "축제 아이디어", "mode": "mock", "user_name": "민지"}).json()
    guest.post(f"/api/sessions/{made['id']}/message", json={"text": "부스를 열고 싶어"})
    sign_in_developer(dev)
    view = dev.get("/api/dev/overview").json()
    person = next(item for item in view["visitors"] if item["id"] == made["visitor"])
    assert person["name"] == "민지" and person["device"] == "Android · 삼성 인터넷" and person["online"]
    assert person["ip"]
    table = next(item for item in view["tables"] if item["id"] == made["id"])
    assert table["visitor"] == made["visitor"] and table["user_name"] == "민지" and table["user_lines"] == 1
    past = next(item for item in view["tables"] if item["id"] == "00000000-0000-0000-0000-000000000001")
    assert past["status"] == "archived" and past["user_name"] == "하늘"
    talk = dev.get(f"/api/dev/sessions/{made['id']}").json()
    assert any(m["text"] == "부스를 열고 싶어" for m in talk["messages"])
    assert dev.get("/api/dev/sessions/00000000-0000-0000-0000-000000000001").json()["topic"] == "지난 주제"
    assert dev.get("/api/dev/sessions/../secret").status_code == 404
    # The guest still sees only their own table.
    assert [row["id"] for row in guest.get("/api/sessions").json()] == [made["id"]]


def test_visitor_list_stays_bounded(server, monkeypatch):
    _, guest = server
    monkeypatch.setattr(appmod, "MAX_VISITORS", 3)
    for _ in range(6):
        with TestClient(app, base_url=SITE) as stranger:
            stranger.get("/api/config")
    assert len(appmod.visitors) <= 3


def test_device_labels():
    assert device_of(PHONE) == "Android · 삼성 인터넷"
    assert device_of("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Version/17.0 Mobile/15E148 Safari/604.1") == "iPhone · Safari"
    assert device_of("Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0 Safari/537.36 Edg/120.0") == "Windows · Edge"
    assert device_of("") == "알 수 없음"
