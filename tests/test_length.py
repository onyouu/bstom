"""Was the talk too short, right or too long? The answer kept after a round ends."""
import json

from fastapi.testclient import TestClient

from bstom import app as web
from bstom.app import app, length_summary, sessions, settings
from bstom.engine import Session
from bstom.models import Message


def table(tmp_path, friends=3, concluded="cooled"):
    s = Session("부스 정하기", None, settings.model_copy(update={"data_dir": str(tmp_path)}))
    s.messages = [Message("user", "나", "비밀 주제", id="u")] + [Message("naru", "민트", f"말 {i}", id=f"m{i}") for i in range(friends)]
    s.status, s.concluded, s.awaiting_user = "running", concluded, bool(concluded)
    sessions[s.id] = s
    return s


def test_the_answer_keeps_numbers_and_never_the_words(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    with TestClient(app) as client:
        s = table(tmp_path)
        url = f"/api/sessions/{s.id}/length"
        assert client.post(url, json={"answer": "great"}).status_code == 422
        assert client.post(url, json={"answer": "short"}).status_code == 201
        assert client.post(url, json={"answer": "right"}).status_code == 201  # a change of mind
        saved = (tmp_path / "length.jsonl").read_text(encoding="utf-8")
        row = json.loads(saved.splitlines()[-1])
        assert (row["lines"], row["total"], row["cause"], row["ended_by"]) == (3, 3, "cooled", "friends")
        assert "비밀" not in saved and "말 " not in saved and "visitor" not in row
        view = client.get("/api/dev/length").json()
        assert view["friends"] == {"short": 0, "right": 1, "long": 0}  # only the last answer counts
        assert view["modes"][s.drift]["right"] == {"count": 1, "lines": 3.0}
        sessions.pop(s.id)


def test_a_table_still_talking_or_someone_elses_cannot_be_rated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    with TestClient(app) as client:
        s = table(tmp_path, concluded=None)
        url = f"/api/sessions/{s.id}/length"
        assert client.post(url, json={"answer": "long"}).status_code == 409
        s.concluded = "cooled"
        monkeypatch.setattr(web, "visitor", lambda request: "someone-else")
        assert client.post(url, json={"answer": "long"}).status_code == 404
        assert not (tmp_path / "length.jsonl").exists()
        sessions.pop(s.id)


def test_a_saved_table_the_user_ended_is_counted_apart(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    with TestClient(app) as client:
        s = table(tmp_path, concluded=None)
        s.status, s.end_reason = "ended", "user"
        s.save()
        sessions.pop(s.id)  # as after a restart
        assert client.post(f"/api/sessions/{s.id}/length", json={"answer": "long"}).status_code == 201
        view = client.get("/api/dev/length").json()
        assert view["user"]["long"] == 1 and view["friends"]["long"] == 0 and view["modes"] == {}


def test_a_later_round_of_one_table_is_its_own_answer():
    row = {"session": "a", "answer": "short", "ended_by": "friends", "lines": 10, "total": 10, "drift": "deep"}
    view = length_summary([row, {**row, "answer": "long", "lines": 14, "total": 24}])
    assert view["friends"] == {"short": 1, "right": 0, "long": 1}
    assert view["modes"]["deep"]["long"] == {"count": 1, "lines": 14.0}
