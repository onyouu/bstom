"""What Reddit, KakaoTalk and search engines read from the front page. No paid calls."""
import re
from html import unescape

import pytest
from fastapi.testclient import TestClient

from bstom.app import SHARE_CARD, app, settings

SITE = "https://demo-share.trycloudflare.com"


@pytest.fixture
def site(tmp_path, monkeypatch):
    for key, value in {"data_dir": str(tmp_path), "share_code": "", "share_open": True}.items():
        monkeypatch.setattr(settings, key, value)
    with TestClient(app, base_url=SITE, client=("8.8.8.8", 50000)) as page:
        yield page


def tags(html):
    return {name: unescape(value) for name, value in re.findall(r'<meta (?:name|property)="([^"]+)" content="([^"]*)">', html)}


def test_a_preview_without_a_language_is_english_and_complete(site):
    answer = site.get("/", headers={"accept-language": "", "user-agent": "redditbot/1.0"})
    seen = tags(answer.text)
    assert seen["og:title"] == "BSTOM · A round table where ideas grow" and "three AI friends" in seen["og:description"]
    assert seen["description"] == seen["og:description"] and not re.search("[가-힣]", " ".join(seen.values()))
    assert seen["og:url"] == SITE + "/" and seen["og:image"] == SITE + SHARE_CARD
    assert answer.text.count("<title>") == 1 and 'src="/static/prototype/app.js?v=' in answer.text
    picture = site.get(SHARE_CARD)
    assert picture.status_code == 200 and picture.headers["content-type"] == "image/jpeg"
    assert len(picture.content) < 300_000


@pytest.mark.parametrize("headers", [{"accept-language": "ko-KR,ko;q=0.9,en;q=0.8"},
                                     {"accept-language": "", "user-agent": "facebookexternalhit/1.1; kakaotalk-scrap/1.0"}])
def test_korean_readers_get_korean(site, headers):
    html = site.get("/", headers=headers).text
    assert tags(html)["og:title"] == "BSTOM · 생각이 자라는 원탁" and '<html lang="ko">' in html


def test_head_is_answered(site):
    answer = site.head("/")
    assert answer.status_code == 200 and not answer.content


def test_the_host_cannot_add_markup(site):
    answer = site.get("/", headers={"host": 'demo-share.trycloudflare.com:"><script>x</script>'})
    assert "<script>x" not in answer.text
