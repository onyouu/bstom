import asyncio
import json
import struct
import time
import os
from uuid import uuid4
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from bstom.app import app, settings
from bstom.config import Settings
from bstom.engine import Session
from bstom.llm import CallGate, CompatibleLLM, ProviderError


def test_selection_theme_and_validation(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'data_dir', str(tmp_path))
    with TestClient(app) as client:
        for ids in [[], ['unknown'], ['naru'] * 4]:
            assert client.post('/api/sessions', json={'topic':'test', 'agent_ids':ids}).status_code == 422
        result = client.post('/api/sessions', json={'topic':'식물 탐구', 'agent_ids':['mio'], 'theme':'purple'})
        assert result.status_code == 201
        session = result.json()
        assert [a['id'] for a in session['agents']] == ['mio']
        assert session['theme'] == 'purple'
        assert client.post(f"/api/sessions/{session['id']}/pause").json()['status'] == 'paused'
        assert client.post(f"/api/sessions/{session['id']}/message", json={'text':'기다리는 동안 내 생각'}).status_code == 200
        client.post(f"/api/sessions/{session['id']}/end")


@pytest.mark.asyncio
async def test_wait_survives_snapshot_and_controls_cancel_wait(tmp_path):
    cfg=Settings(_env_file=None, data_dir=str(tmp_path), llm_provider='compatible', llm_api_key='test')
    gate=CallGate(cfg); provider=CompatibleLLM(cfg,gate)
    gate.blocked_until=time.monotonic()+300
    session=Session('waiting',provider,cfg,agent_ids=['naru'])
    await session.start()
    await asyncio.sleep(.05)
    assert session.snapshot()['provider_wait']['seconds'] > 299
    await asyncio.wait_for(session.user_message('내 생각은 바로 저장'),1)
    await asyncio.wait_for(session.pause(),1)
    assert session.status == 'paused'
    assert session.messages[-1].text == '내 생각은 바로 저장'
    await session.end(); await provider.close()


@pytest.mark.asyncio
async def test_retry_after_date_honored_and_fallback_grows(tmp_path):
    cfg=Settings(_env_file=None, data_dir=str(tmp_path));gate=CallGate(cfg);provider=CompatibleLLM(cfg,gate)
    delays=[]
    for _ in range(3):
        with pytest.raises(ProviderError) as caught:
            provider.check(httpx.Response(429))
        delays.append(caught.value.retry_after)
    assert 15 <= delays[0] < 17 and 30 <= delays[1] < 32 and 60 <= delays[2] < 62
    future=format_datetime(datetime.now(timezone.utc)+timedelta(seconds=600),usegmt=True)
    with pytest.raises(ProviderError) as caught:
        provider.check(httpx.Response(429,headers={'retry-after':future}))
    assert 598 < caught.value.retry_after <= 600
    gate.blocked_until=0;provider.check(httpx.Response(200));assert gate.rate_limit_failures==0
    await provider.close()


def test_gltf_assets_have_matching_geometry_and_eye_nodes():
    assets=Path(__file__).resolve().parents[1]/'static'/'assets'
    for name in ['naru','sol','mio','user']:
        data=(assets/f'{name}.glb').read_bytes()
        magic,version,length=struct.unpack_from('<4sII',data)
        assert magic==b'glTF' and version==2 and length==len(data)
        n,kind=struct.unpack_from('<I4s',data,12);assert kind==b'JSON'
        model=json.loads(data[20:20+n])
        body=model['accessors'][0]
        assert body['min'][1] == 0 and abs(body['max'][1]-1.52)<1e-8
        assert {'Body','FacePatch','Eye_L','Eye_R','Mouth','Hand_L','Hand_R'} <= {n['name'] for n in model['nodes']}


def test_recent_sessions_are_sorted_by_activity_without_rewriting_archives(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'data_dir', str(tmp_path))
    originals = {}
    for stamp in [100, 300, 200]:
        session_id = str(uuid4())
        path = tmp_path / f'{session_id}.json'
        body = {'id': session_id, 'topic': f'topic-{stamp}', 'mode': 'mock', 'messages': []}
        path.write_text(json.dumps(body), encoding='utf-8')
        os.utime(path, (stamp, stamp))
        originals[path] = path.read_bytes()
    with TestClient(app) as client:
        rows = client.get('/api/sessions').json()
        archived = [r for r in rows if r['id'] in {p.stem for p in originals}]
        assert [r['updated_at'] for r in archived] == [300, 200, 100]
        live = client.post('/api/sessions', json={'topic':'newest', 'mode':'mock'}).json()
        rows = client.get('/api/sessions').json()
        assert rows[0]['id'] == live['id']
        client.post(f"/api/sessions/{live['id']}/end")
        assert all(path.read_bytes() == content for path, content in originals.items())
