"""The idea map (bstom/ideamap.py) and what a new visitor sees."""
from fastapi.testclient import TestClient

from bstom.app import app, settings
from bstom.ideamap import idea_graph
from bstom.outcome import Ledger

def lines_of(texts, user="동네 카페 손님 늘리는 방법"):
    names = [("naru", "민트"), ("sol", "보라"), ("mio", "핑크")]
    rows = [{"id": "u1", "speaker": "user", "name": "나", "text": user}]
    for i, text in enumerate(texts):
        speaker, name = names[i % 3]
        rows.append({"id": f"m{i}", "speaker": speaker, "name": name, "text": text})
    return rows


def test_idea_map_merges_repeats_and_keeps_relations():
    rows = lines_of(["카페 창가에 손글씨 메뉴판을 걸어 보자",
                     "손글씨 메뉴판은 좋은데 매주 바꾸는 조건으로 하자",
                     "카페 창가에 손글씨 메뉴판을 걸어 보자 진짜로",
                     "전혀 다른 얘기인데 강아지 동반 좌석은 어때"])
    graph = idea_graph(Ledger(rows, topic="카페"), "카페")
    by_line = {line["id"]: node for node in graph["nodes"] for line in node["lines"]}
    assert graph["nodes"][0]["kind"] == "root" and graph["topic"] == "카페"
    assert by_line["u1"]["kind"] == "question" and by_line["u1"]["parent"] == "root"
    assert by_line["m2"] is by_line["m0"] and by_line["m0"]["weight"] >= 2  # said again → same node
    assert by_line["m1"]["parent"] == by_line["m0"]["id"] and by_line["m1"]["relation"] in ("extend", "revise", "object")
    assert by_line["m3"]["id"] != by_line["m0"]["id"]


def test_map_endpoint_returns_idea_graph(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    with TestClient(app) as client:
        sid = client.post("/api/sessions", json={"topic": "카페", "mode": "mock"}).json()["id"]
        graph = client.get(f"/api/sessions/{sid}/map").json()
        assert graph["nodes"][0]["kind"] == "root" and "links" in graph
        client.post(f"/api/sessions/{sid}/end")


def test_new_visitor_sees_no_other_tables(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "share_code", "test-code")
    with TestClient(app) as local:
        local.post("/api/sessions", json={"topic": "이 PC의 대화", "mode": "mock"})
    tunnel = "https://demo-share.trycloudflare.com"
    with TestClient(app, base_url=tunnel) as visitor:
        assert visitor.post("/share", data={"code": "test-code"}, headers={"origin": tunnel},
                            follow_redirects=False).status_code == 303
        assert visitor.get("/api/sessions").json() == []
