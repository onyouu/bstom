"""Phones and PCs are remembered by a cookie (no login), and their visits are counted for the developer view."""
import json

import pytest
from fastapi.testclient import TestClient

import bstom.app as appmod
from bstom.app import app, settings

SITE = "https://demo-share.trycloudflare.com"
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Version/17.0 Mobile/15E148 Safari/604.1"


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "share_code", "fake-share-code")
    monkeypatch.setattr(settings, "share_open", True)
    monkeypatch.setattr(settings, "dev_key", "fake-dev-key")
    monkeypatch.setattr(appmod, "shared_tables", 0)
    monkeypatch.setattr(appmod, "visitors", {})
    yield tmp_path


def browser():
    return TestClient(app, base_url=SITE, headers={"origin": SITE, "user-agent": PHONE})


def only_visitor():
    (who, seen), = appmod.visitors.items()
    return who, seen


def test_a_device_is_remembered_for_a_year_and_each_return_counts(server):
    with browser() as phone:
        first = phone.get("/")
        assert "max-age=31536000" in first.headers["set-cookie"].lower()
        phone.get("/api/config")
        who, seen = only_visitor()
        assert seen["visits"] == 1 and seen["real"]
        # Requests within half an hour are the same visit.
        phone.get("/api/config")
        assert seen["visits"] == 1
        # Coming back later is a new visit, and the cookie is renewed for another year.
        seen["last_seen"] -= 3600
        back = phone.get("/")
        assert seen["visits"] == 2 and "max-age=31536000" in back.headers["set-cookie"].lower()
        seen["last_day"] = "2000-01-01"
        phone.get("/api/config")
        assert seen["days"] == 2


def test_visit_counts_survive_a_restart_without_the_ip(server):
    with browser() as phone:
        phone.get("/"), phone.get("/api/config")
        who, seen = only_visitor()
        seen["last_seen"] -= 3600
        phone.get("/")
    saved = json.loads((server / "meta" / "visitors.json").read_text(encoding="utf-8"))
    assert saved[who]["visits"] == 2 and saved[who]["device"] == "iPhone · Safari"
    assert "ip" not in saved[who]
    appmod.visitors.clear()
    appmod.load_visitors()
    assert appmod.visitors[who]["visits"] == 2


def test_one_shot_requests_without_a_returned_cookie_are_not_visitors(server):
    for _ in range(3):
        with browser() as scanner:
            scanner.get("/")
    assert not any(seen["real"] for seen in appmod.visitors.values())
    saved = server / "meta" / "visitors.json"
    assert not saved.exists() or json.loads(saved.read_text(encoding="utf-8")) == {}


def test_developer_sees_return_stats_without_their_own_visits(server):
    with browser() as friend, browser() as dev:
        friend.get("/"), friend.get("/api/config")
        dev.get("/"), dev.post("/api/dev/login", json={"key": "fake-dev-key"}), dev.get("/api/config")
        mine = next(key for key, seen in appmod.visitors.items() if seen.get("developer"))
        theirs = next(key for key in appmod.visitors if key != mine)
        appmod.visitors[theirs]["last_seen"] -= 3600
        friend.get("/")
        view = dev.get("/api/dev/overview").json()
    assert view["stats"]["visitors"] == 1 and view["stats"]["returning"] == 1 and view["stats"]["return_rate"] == 1
    assert view["stats"]["visits"] == 2
    person = next(p for p in view["visitors"] if p["id"] == theirs)
    assert person["visits"] == 2 and person["days"] == 1
    assert next(p for p in view["visitors"] if p["id"] == mine)["developer"]


def test_a_returning_device_finds_its_saved_tables_and_only_its_own(server):
    with browser() as phone, browser() as other:
        phone.get("/"), other.get("/")
        made = phone.post("/api/sessions", json={"topic": "내 주제", "mode": "mock"}).json()
        phone.post(f"/api/sessions/{made['id']}/end")
        appmod.sessions.pop(made["id"], None)  # as after a server restart: only the saved record is left
        assert [row["id"] for row in phone.get("/api/sessions").json()] == [made["id"]]
        assert phone.get(f"/api/sessions/{made['id']}").json()["status"] == "archived"
        assert phone.post(f"/api/sessions/{made['id']}/result").status_code == 200
        assert other.get("/api/sessions").json() == []
        assert other.get(f"/api/sessions/{made['id']}").status_code == 404
        assert other.get(f"/api/sessions/{made['id']}/map").status_code == 404
        assert other.delete(f"/api/sessions/{made['id']}").status_code == 404
        assert phone.delete(f"/api/sessions/{made['id']}").status_code == 200
        assert (server / "trash" / f"{made['id']}.json").exists()
        assert phone.get("/api/sessions").json() == []


def test_agreeing_to_the_notice_is_kept_with_the_device(server):
    with browser() as phone, browser() as dev:
        phone.get("/")
        assert phone.post("/api/consent", json={"version": "2026-12-07"}).json() == {"ok": True}
        who, seen = next((k, v) for k, v in appmod.visitors.items())
        assert seen["consent"]["version"] == "2026-12-07" and seen["real"]
        saved = json.loads((server / "meta" / "visitors.json").read_text(encoding="utf-8"))
        assert saved[who]["consent"]["version"] == "2026-12-07"
        dev.get("/"), dev.post("/api/dev/login", json={"key": "fake-dev-key"})
        assert dev.get("/api/dev/overview").json()["stats"]["consented"] == 1
    # This PC itself has nothing to record.
    with TestClient(app) as local:
        assert local.post("/api/consent", json={"version": "x"}).json() == {"ok": True}


def test_the_notice_tells_what_happens_to_what_you_type():
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "src" / "prototype" / "components" / "Notice.tsx").read_text(encoding="utf-8")
    # Friendlier wording (2026-12-07b), same facts: storage, the AI provider, what the operator sees, the cookie,
    # visit counts, deleted tables kept on the server, and the advice to leave personal details out.
    for fact in ("서버에 저장", "OpenRouter", "대화 내용과 접속 기기 종류, IP 주소를 볼 수", "IP 주소는 따로 저장하지 않아요",
                 "이메일 주소와 구글 계정 번호를 저장",
                 "쿠키로 1년", "방문 횟수도 함께 세요", "서버 기록에는 남아 있을 수", "개인정보는 적지 않는 게 안전해요",
                 "시작하면 위 내용에 동의하는 거예요"):
        assert fact in text
