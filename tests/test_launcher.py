import io
import json

import start
from bstom.config import APP_REVISION


def test_launcher_reuses_only_the_current_workspace_and_revision(monkeypatch):
    config = {'name':'Bstom', 'workspace_id':start.WORKSPACE_ID, 'revision':APP_REVISION}
    monkeypatch.setattr(start.urllib.request, 'urlopen',
                        lambda *args, **kwargs: io.BytesIO(json.dumps(config).encode()))
    assert start.is_this_workspace('http://127.0.0.1:8898')
    config['revision'] = 'rive-v1'
    assert not start.is_this_workspace('http://127.0.0.1:8898')
    config['revision'], config['workspace_id'] = APP_REVISION, 'other-workspace'
    assert not start.is_this_workspace('http://127.0.0.1:8898')


def test_launcher_skips_an_older_running_server(monkeypatch):
    def response(url, **kwargs):
        config = {'name':'Bstom', 'workspace_id':start.WORKSPACE_ID,
                  'revision':'rive-v1' if ':8898/' in url else APP_REVISION}
        return io.BytesIO(json.dumps(config).encode())
    monkeypatch.setattr(start.urllib.request, 'urlopen', response)
    assert start.find_running() == 'http://127.0.0.1:8899'
