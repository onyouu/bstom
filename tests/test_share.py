import pytest
from fastapi.testclient import TestClient

import bstom.app as appmod
from bstom.app import app, settings

TUNNEL = "https://demo-share.trycloudflare.com"


@pytest.fixture
def shared(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "share_code", "fake-share-code")
    monkeypatch.setattr(settings, "share_max_tables", 2)
    monkeypatch.setattr(appmod, "shared_tables", 0)
    (tmp_path / "00000000-0000-0000-0000-000000000001.json").write_text(
        '{"id":"00000000-0000-0000-0000-000000000001","topic":"내 비밀 주제","mode":"mock","messages":[]}', encoding="utf-8")
    with TestClient(app) as local, TestClient(app, base_url=TUNNEL) as friend, TestClient(app, base_url=TUNNEL) as other:
        yield local, friend, other


def enter(client, code="fake-share-code"):
    return client.post("/share", data={"code": code}, headers={"origin": TUNNEL}, follow_redirects=False)


def test_tunnel_visitors_need_the_code(shared):
    _, friend, _ = shared
    assert friend.get("/", follow_redirects=False).headers["location"] == "/share"
    assert friend.get("/api/config").status_code == 401
    assert enter(friend, "wrong").status_code == 403
    assert enter(friend).status_code == 303
    assert friend.get("/").status_code == 200
    assert friend.get("/api/config").status_code == 200


def test_tunnel_is_closed_without_a_share_code(shared, monkeypatch):
    _, friend, _ = shared
    monkeypatch.setattr(settings, "share_code", "")
    assert friend.get("/").status_code == 403
    assert enter(friend).status_code == 403


def test_friends_see_only_their_own_tables(shared):
    local, friend, other = shared
    enter(friend), enter(other)
    mine = local.post("/api/sessions", json={"topic": "내 테이블", "mode": "mock", "replace_active": True}).json()["id"]
    theirs = friend.post("/api/sessions", json={"topic": "친구 테이블", "mode": "mock", "replace_active": True},
                         headers={"origin": TUNNEL}).json()["id"]
    # A friend replacing their table leaves this PC's table running, and the reverse.
    assert local.get(f"/api/sessions/{mine}").json()["status"] != "ended"
    assert [row["id"] for row in friend.get("/api/sessions").json()] == [theirs]
    assert {row["topic"] for row in local.get("/api/sessions").json()} >= {"내 테이블", "친구 테이블", "내 비밀 주제"}
    assert friend.get(f"/api/sessions/{mine}").status_code == 404
    assert friend.get("/api/sessions/00000000-0000-0000-0000-000000000001").status_code == 404
    assert other.post(f"/api/sessions/{theirs}/end", headers={"origin": TUNNEL}).status_code == 404
    assert other.get("/api/sessions").json() == []


def test_shared_table_count_is_capped(shared):
    _, friend, _ = shared
    enter(friend)
    for expected in (201, 201, 429):
        assert friend.post("/api/sessions", json={"topic": "주제", "mode": "mock"}, headers={"origin": TUNNEL}).status_code == expected


def test_no_table_cap_by_default(shared, monkeypatch):
    # 0 means no visitor-wide table cap; each visitor is limited by credits instead.
    monkeypatch.setattr(settings, "share_max_tables", 0)
    _, friend, _ = shared
    enter(friend)
    for _ in range(4):
        assert friend.post("/api/sessions", json={"topic": "주제", "mode": "mock", "replace_active": True},
                           headers={"origin": TUNNEL}).status_code == 201


def test_many_friends_can_hold_tables_at_once(shared, monkeypatch):
    # The UI always replaces the caller's own table, so friends never hit the old 4-table cap together.
    monkeypatch.setattr(settings, "share_max_tables", 50)
    ids = []
    for _ in range(6):
        with TestClient(app, base_url=TUNNEL) as guest:
            enter(guest)
            reply = guest.post("/api/sessions", json={"topic": "주제", "mode": "mock", "replace_active": True},
                               headers={"origin": TUNNEL})
            assert reply.status_code == 201
            ids.append(reply.json()["id"])
    assert len(set(ids)) == 6


def test_ngrok_addresses_go_through_the_same_gate(shared):
    ngrok = "https://calm-bstom.ngrok-free.app"
    with TestClient(app, base_url=ngrok) as guest:
        assert guest.get("/", follow_redirects=False).headers["location"] == "/share"
        assert guest.post("/share", data={"code": "fake-share-code"}, headers={"origin": ngrok},
                          follow_redirects=False).status_code == 303
        assert guest.get("/api/config").status_code == 200
    with TestClient(app, base_url="https://evil.example.com") as stranger:
        assert stranger.get("/").status_code == 400


def test_share_link_tables_are_marked_in_the_saved_record(shared, tmp_path):
    import json
    local, friend, _ = shared
    enter(friend)
    mine = local.post("/api/sessions", json={"topic": "내 테이블", "mode": "mock"}).json()["id"]
    theirs = friend.post("/api/sessions", json={"topic": "친구 테이블", "mode": "mock"}, headers={"origin": TUNNEL}).json()["id"]
    saved_mine = json.loads((tmp_path / f"{mine}.json").read_text(encoding="utf-8"))
    saved_theirs = json.loads((tmp_path / f"{theirs}.json").read_text(encoding="utf-8"))
    assert saved_mine["source"] == "local" and saved_mine["visitor"] is None
    assert saved_theirs["source"] == "share" and len(saved_theirs["visitor"]) == 16


def test_static_files_are_cached_and_compressed_but_pages_and_api_are_not(shared):
    local, _, _ = shared
    bundle = local.get("/static/prototype/app.js?v=test", headers={"accept-encoding": "gzip"})
    assert "immutable" in bundle.headers["cache-control"] and bundle.headers.get("content-encoding") == "gzip"
    assert "max-age=86400" in local.get("/static/assets/pastel/characters/mint.png").headers["cache-control"]
    assert local.get("/").headers["cache-control"] == "no-store"
    assert local.get("/api/config").headers["cache-control"] == "no-store"


def test_open_server_needs_no_code_and_keeps_visitors_apart(shared, monkeypatch):
    local, friend, other = shared
    monkeypatch.setattr(settings, "share_open", True)
    assert friend.get("/share", follow_redirects=False).headers["location"] == "/"
    assert friend.get("/").status_code == 200
    assert friend.get("/api/config").status_code == 200
    theirs = friend.post("/api/sessions", json={"topic": "친구 테이블", "mode": "mock", "replace_active": True},
                         headers={"origin": TUNNEL}).json()["id"]
    # The same browser keeps its id; a different browser gets its own and sees nothing of the first.
    assert [row["id"] for row in friend.get("/api/sessions").json()] == [theirs]
    assert other.get("/api/sessions").json() == []
    assert other.get(f"/api/sessions/{theirs}").status_code == 404
    assert friend.get("/api/sessions/00000000-0000-0000-0000-000000000001").status_code == 404
    # The table cap and the origin check still hold.
    assert friend.post("/api/sessions", json={"topic": "주제", "mode": "mock"}, headers={"origin": TUNNEL}).status_code == 201
    assert friend.post("/api/sessions", json={"topic": "주제", "mode": "mock"}, headers={"origin": TUNNEL}).status_code == 429
    assert other.post("/api/sessions", json={"topic": "주제", "mode": "mock"},
                      headers={"origin": "https://evil.example.com"}).status_code == 403


def test_open_server_works_without_any_share_code(shared, monkeypatch):
    _, friend, _ = shared
    monkeypatch.setattr(settings, "share_open", True)
    monkeypatch.setattr(settings, "share_code", "")
    assert friend.get("/").status_code == 200
    made = friend.post("/api/sessions", json={"topic": "주제", "mode": "mock"}, headers={"origin": TUNNEL})
    assert made.status_code == 201
    assert [row["id"] for row in friend.get("/api/sessions").json()] == [made.json()["id"]]


def _signed(visitor, key):
    import hashlib
    import hmac
    return f"{visitor}.{hmac.new(key, visitor.encode(), hashlib.sha256).hexdigest()}"


def test_the_share_code_cannot_mint_this_pc_or_any_visitor(shared, monkeypatch):
    local, friend, _ = shared
    local.post("/api/sessions", json={"topic": "내 테이블", "mode": "mock", "replace_active": True})
    forged = {"cookie": f"bstom_share={_signed('local', b'fake-share-code')}"}
    assert friend.get("/api/sessions", headers=forged).status_code == 401
    monkeypatch.setattr(settings, "share_open", True)
    monkeypatch.setattr(settings, "dev_email", "dev@example.com")
    assert friend.get("/api/dev/overview", headers=forged).status_code == 403
    assert [row["topic"] for row in friend.get("/api/sessions", headers=forged).json()] == []
    # A well-formed id is still refused when it is signed with anything but the server's own key.
    assert friend.get("/api/sessions", headers={"cookie": f"bstom_share={_signed('local', appmod.visitor_key())}"}).json() == []


def test_visitor_cookies_are_signed_with_a_kept_server_key_not_the_share_code(shared, tmp_path):
    _, friend, _ = shared
    response = enter(friend)
    visitor, _, signature = response.cookies["bstom_share"].partition(".")
    assert _signed(visitor, appmod.visitor_key()) == f"{visitor}.{signature}"
    assert _signed(visitor, b"fake-share-code") != f"{visitor}.{signature}"
    kept = (tmp_path / "meta" / "visitor_key").read_text(encoding="ascii")
    appmod.visitor_keys.clear()  # a restart reads the same key back
    assert appmod.visitor_key().hex() == kept


def test_an_old_share_code_cookie_is_accepted_once_and_re_signed(shared):
    _, friend, _ = shared
    old = _signed("0123456789abcdef", b"fake-share-code")
    response = friend.get("/api/sessions", headers={"cookie": f"bstom_share={old}"})
    assert response.status_code == 200
    assert response.cookies["bstom_share"] == _signed("0123456789abcdef", appmod.visitor_key())


def test_a_faked_localhost_host_from_another_machine_is_not_this_pc(shared):
    # Behind a published port (Docker, a school server) a client can send "Host: localhost" itself.
    with TestClient(app, client=("10.0.0.9", 50000)) as outsider:
        assert outsider.get("/api/config").status_code == 401
        assert outsider.get("/api/sessions").status_code == 401
    local, _, _ = shared
    assert local.get("/api/config").status_code == 200
