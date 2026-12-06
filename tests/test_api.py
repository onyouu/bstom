from fastapi.testclient import TestClient

from bstom.app import app, settings


def test_rest_ws_controls_and_history(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'data_dir', str(tmp_path))
    with TestClient(app) as client:
        assert client.get('/').status_code == 200
        config = client.get('/api/config').json()
        assert config['name'] == 'Bstom'
        assert 'llm_api_key' not in config
        assert 'gemini_api_key' not in config
        assert config['provider'] in ('gemini', 'compatible', 'ollama', 'openrouter')
        assert 'openrouter_api_key' not in config
        assert client.post('/api/sessions', json={'topic':' ', 'mode':'mock'}).status_code == 422
        created = client.post('/api/sessions', json={'topic':'작은 실험', 'mode':'mock'})
        assert created.status_code == 201
        session_id = created.json()['id']
        with client.websocket_connect(f'/ws/{session_id}') as ws:
            assert ws.receive_json()['type'] == 'snapshot'
            result = client.post(f'/api/sessions/{session_id}/message', json={'text':'식물이 먼저 말을 걸면?'})
            assert result.status_code == 200
            for _ in range(30):
                event = ws.receive_json()
                assert {'type','session_id','agent_id','timestamp','seq','data'} <= event.keys()
                if event['type'] == 'user_spoke':
                    break
            else:
                raise AssertionError('user event missing')
        assert client.post(f'/api/sessions/{session_id}/pause').json()['status'] == 'paused'
        assert client.post(f'/api/sessions/{session_id}/resume').json()['status'] == 'running'
        assert client.post(f'/api/sessions/{session_id}/end').json()['status'] == 'ended'
        assert any(m['speaker']=='user' for m in client.get(f'/api/sessions/{session_id}').json()['messages'])
        assert client.post(f'/api/sessions/{session_id}/message', json={'text':'hi'}).status_code == 409
        assert client.post('/api/sessions', json={'topic':'x'}, headers={'origin':'https://evil.example'}).status_code == 403
        with client.websocket_connect(f'/ws/{session_id}', headers={'origin':'http://testserver'}) as ws:
            assert ws.receive_json()['data']['status'] == 'ended'


def test_delete_moves_record_to_trash(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'data_dir', str(tmp_path))
    with TestClient(app) as client:
        session_id = client.post('/api/sessions', json={'topic':'지울 대화', 'mode':'mock'}).json()['id']
        client.post(f'/api/sessions/{session_id}/end')
        assert (tmp_path / f'{session_id}.json').exists()
        assert client.delete(f'/api/sessions/{session_id}').json() == {'ok': True}
        assert not (tmp_path / f'{session_id}.json').exists()
        assert (tmp_path / 'trash' / f'{session_id}.json').exists()
        assert all(row['id'] != session_id for row in client.get('/api/sessions').json())
        assert client.get(f'/api/sessions/{session_id}').status_code == 404
        assert client.delete('/api/sessions/not-a-uuid').status_code == 404
        assert client.delete(f'/api/sessions/{session_id}', headers={'origin':'https://evil.example'}).status_code == 403


def test_unknown_and_malformed_session():
    with TestClient(app) as client:
        assert client.get('/api/sessions/not-a-uuid').status_code == 404
        assert client.post('/api/sessions/missing/end').status_code == 404


def test_mind_map_tree_from_links(tmp_path, monkeypatch):
    from bstom.outcome import Ledger, idea_map
    lines = [{"id": "u1", "speaker": "user", "name": "나", "text": "동네 카페 손님 늘리는 방법"},
             {"id": "a", "speaker": "naru", "name": "민트", "text": "카페 창가에 손글씨 메뉴판을 걸어 보자"},
             {"id": "b", "speaker": "sol", "name": "보라", "text": "손글씨 메뉴판은 좋은데 매주 바꾸는 조건으로 하자"},
             {"id": "c", "speaker": "mio", "name": "핑크", "text": "전혀 다른 얘기인데 강아지 동반 좌석은 어때"}]
    tree = idea_map(Ledger(lines, topic="카페"), "카페")
    by = {n["id"]: n for n in tree["nodes"]}
    assert tree["topic"] == "카페"
    assert by["u1"]["parent"] == 0
    assert by["b"]["parent"] == by["a"]["turn"] and by["b"]["relation"] in ("extend", "revise", "object")
    assert by["c"]["parent"] in (by["u1"]["turn"], by["b"]["turn"], by["a"]["turn"])
    monkeypatch.setattr(settings, 'data_dir', str(tmp_path))
    with TestClient(app) as client:
        session_id = client.post('/api/sessions', json={'topic':'지도', 'mode':'mock'}).json()['id']
        result = client.get(f'/api/sessions/{session_id}/map').json()
        assert result['topic'] == '지도' and isinstance(result['nodes'], list)
        assert client.get('/api/sessions/not-a-uuid/map').status_code == 404


def test_unwatched_table_pauses_and_resumes_on_return(tmp_path, monkeypatch):
    import time
    monkeypatch.setattr(settings, 'data_dir', str(tmp_path))
    monkeypatch.setattr(settings, 'unwatched_pause_seconds', 0.3)
    with TestClient(app) as client:
        session_id = client.post('/api/sessions', json={'topic':'아무도 안 보는 탁자', 'mode':'mock'}).json()['id']
        assert client.post(f'/api/sessions/{session_id}/message', json={'text':'시작해 줘'}).status_code == 200
        for _ in range(50):
            if client.get(f'/api/sessions/{session_id}').json()['status'] == 'paused':
                break
            time.sleep(0.1)
        else:
            raise AssertionError('table kept running with nobody watching')
        events = [e for e in map(__import__('json').loads, (tmp_path / f'{session_id}.jsonl').read_text(encoding='utf-8').splitlines())
                  if e['type'] == 'session_paused']
        assert events[-1]['data'].get('reason') == 'no_viewer'
        # Opening the table again picks the conversation back up.
        with client.websocket_connect(f'/ws/{session_id}') as ws:
            assert ws.receive_json()['data']['status'] == 'running'
            # A pause the user chose is not undone by reconnecting.
            assert client.post(f'/api/sessions/{session_id}/pause').json()['status'] == 'paused'
        with client.websocket_connect(f'/ws/{session_id}') as ws:
            assert ws.receive_json()['data']['status'] == 'paused'
        client.post(f'/api/sessions/{session_id}/end')
