"""Open the server for this exact checkout, or launch it on a free local port."""
import hashlib
import json
import socket
import threading
import webbrowser
import urllib.request
from pathlib import Path
import os
import uvicorn
from bstom.config import APP_REVISION

ROOT = Path(__file__).resolve().parent
WORKSPACE_ID = hashlib.sha256(str(ROOT).casefold().encode("utf-8")).hexdigest()[:16]
PORTS = range(8898, 8920)


def is_this_workspace(url):
    try:
        with urllib.request.urlopen(url + '/api/config', timeout=.3) as response:
            config = json.load(response)
            return (config.get('name') == 'Bstom'
                    and config.get('workspace_id') == WORKSPACE_ID
                    and config.get('revision') == APP_REVISION)
    except (OSError, ValueError):
        return False


def find_running():
    return next((f'http://127.0.0.1:{port}' for port in PORTS
                 if is_this_workspace(f'http://127.0.0.1:{port}')), None)

if __name__ == '__main__':
    os.chdir(ROOT)
    running = find_running()
    if running:
        print(f'Bstom is already running: {running}', flush=True)
        webbrowser.open(running)
        raise SystemExit(0)
    for port in PORTS:
        with socket.socket() as probe:
            try:
                probe.bind(('127.0.0.1', port))
            except OSError:
                continue
        break
    else:
        raise SystemExit('No free Bstom port from 8898 to 8919.')
    url = f'http://127.0.0.1:{port}'
    print(f'Bstom frontend: {url}', flush=True)
    def open_when_ready():
        import time
        for _ in range(60):
            if is_this_workspace(url):
                webbrowser.open(url)
                return
            time.sleep(.5)
    threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run('bstom.app:app', host='127.0.0.1', port=port)
