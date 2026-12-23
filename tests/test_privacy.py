"""The privacy page is readable by anyone, and visitor addresses stay out of the server's log."""
import logging
from pathlib import Path

from fastapi.testclient import TestClient

import bstom.app as appmod
from bstom.app import app, settings

ROOT = Path(__file__).resolve().parent.parent


def test_anyone_can_read_the_policy_and_gets_no_cookie(tmp_path, monkeypatch):
    for closed in ({"share_open": False, "share_code": "a-code"}, {"share_open": False, "share_code": ""},
                   {"share_open": True, "share_code": ""}):
        for key, value in {"data_dir": str(tmp_path), "dev_email": "", **closed}.items():
            monkeypatch.setattr(settings, key, value)
        page = TestClient(app, base_url="https://demo-share.trycloudflare.com")
        for path in ("/privacy", "/static/privacy.css"):
            answer = page.get(path)
            assert answer.status_code == 200 and "set-cookie" not in answer.headers
        assert "개인정보처리방침" in page.get("/privacy").text


def test_the_policy_says_what_the_code_stores():
    text = (ROOT / "static" / "privacy.html").read_text(encoding="utf-8")
    for fact in ("이메일 주소, 구글 계정 번호", "파일로 저장하지 않아요", "OpenRouter", "일본 오사카", "14일", "최근 60개",
                 "AI 서비스로 보내지 않아요", "서버 기록에는 남아 있을 수", "your e-mail address, your Google account number"):
        assert fact in text
    for name in ("Notice.tsx", "Account.tsx"):
        assert 'href="/privacy"' in (ROOT / "src" / "prototype" / "components" / name).read_text(encoding="utf-8")


def test_live_connections_do_not_leave_addresses_in_the_log(caplog):
    log = logging.getLogger("uvicorn.error")
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        log.info('%s - "WebSocket %s" [accepted]', "203.0.113.7:0", "/ws/x")
        log.info("Application startup complete.")
    assert [r.getMessage() for r in caplog.records] == ["Application startup complete."]
    assert "--no-access-log" in (ROOT / "Dockerfile").read_text(encoding="utf-8")
