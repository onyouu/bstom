# 공개 서버 운영

2026-12-07부터 BSTOM을 오라클 클라우드 무료 VM에서 24시간 운영한다.
이 문서에는 비밀값(API 키, 입장 코드, 구글 보안 비밀번호)을 적지 않는다. 비밀값은 서버의 `.env.local`과 `/etc/bstom/bstom.env`에만 있다.

## 서버

| 항목 | 값 |
|---|---|
| 주소 | https://161-33-13-97.sslip.io |
| 클라우드 | Oracle Cloud, 오사카(ap-osaka-1), 인스턴스 `bstom-server` |
| 사양 | VM.Standard.E2.1.Micro (메모리 1GB + 스왑 2GB), Ubuntu 24.04 |
| 공인 IP | 161.33.13.97 |
| HTTPS | Caddy가 Let's Encrypt 인증서를 자동 갱신 |
| 열린 포트 | 22, 80, 443 (VCN `bstom-vcn` 보안 목록 + 서버 iptables) |
| workspace_id | `4596ede98ee2f431` |

접속 (이 PC에서):

```powershell
ssh -i ~/.ssh/bstom_oci_ed25519 ubuntu@161.33.13.97
```

## 서버 안의 구성

- 앱: `/home/ubuntu/bstom` (`.venv`, `.env.local` 권한 600, `data/`)
- 서비스: systemd `bstom` → uvicorn `127.0.0.1:8000`, Caddy가 443에서 넘겨준다.
- 환경 변수: `/etc/bstom/bstom.env`
  - `SHARE_OPEN=true`: 입장 코드 없이 들어온다.
  - `SHARE_CODE`: 입장 코드. 2026-12-15부터 쿠키 서명에는 쓰지 않는다(친구에게 주는 코드로 아무 방문자, 특히 이 PC 권한을 만들 수 있었다).
  - `VISITOR_KEY`(선택): 방문자 쿠키 서명 키. 비우면 `data/meta/visitor_key`(권한 600)에 무작위 키를 만든다. 예전 입장 코드 서명 쿠키는 한 번 받아 새 키로 다시 발급한다.
  - `DEV_EMAIL`: 이 메일의 구글 계정으로 로그인한 사람만 개발자 모드를 연다. 공개 저장소에는 적지 않는다.
  - `SHARE_MAX_TABLES=50`, `PUBLIC_HOST`
- 발언과 판단 연결: JEV 판단 + OpenRouter 발언(`google/gemini-3.8-flash`). 키는 서버 `.env.local`에 있다.
- OpenRouter 사용 한도는 OpenRouter 계정에서 직접 바꾼다. 남은 한도는 개발자 모드에서 볼 수 있다.

## 배포 (코드 업데이트)

서버의 `data/`, `.env.local`은 건드리지 않는다. `bstom/`, `static/`, `requirements*.txt`만 보낸다.

1. 이 PC에서 확인
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -q
   npm run check
   npm run build
   ```
   화면을 바꿨으면 `static/index.html`의 캐시 태그(`ui-YYYYMMDDx`)를 올린다. 안 올리면 브라우저가 예전 `app.js`를 쓴다.
2. 묶어서 보내고 재시작 (Git Bash)
   ```bash
   T=/tmp/bstom_deploy.tar.gz
   tar --force-local -czf "$T" --exclude='__pycache__' bstom static requirements*.txt
   scp -i ~/.ssh/bstom_oci_ed25519 "$T" ubuntu@161.33.13.97:/tmp/bstom_deploy.tar.gz
   ssh -i ~/.ssh/bstom_oci_ed25519 ubuntu@161.33.13.97 \
     'cd ~/bstom && tar -xzf /tmp/bstom_deploy.tar.gz && rm /tmp/bstom_deploy.tar.gz && sudo systemctl restart bstom'
   ```
   의존성이 바뀌었으면 재시작 전에 서버에서 `~/bstom/.venv/bin/pip install -r requirements.txt`.
3. 확인
   - `systemctl is-active bstom`이 `active`
   - `journalctl -u bstom --since "5 min ago"`에 에러 없음
   - `curl -s https://161-33-13-97.sslip.io/ | grep "app.js?v="`가 새 캐시 태그
   - `curl -s https://161-33-13-97.sslip.io/api/config`의 `workspace_id`가 위 값

열린 탭은 다시 보일 때와 5분마다 새 버전을 확인하고 새로고침을 권한다.

## 백업

- **서버:** systemd `bstom-backup.timer`가 매일 18:00 UTC(한국 03:00)에 `/usr/local/bin/bstom-backup`을 실행한다.
  `~/backups/data-*.tar.gz`에 14일치를 남긴다.
- **이 PC:** Windows 작업 스케줄러 "BSTOM server backup"이 매일 09:00에 `C:\Users\PC\BSTOM-server-backups\pull.ps1`을 실행해 최신 백업을 가져온다.
  PC가 꺼져 있었으면 켜질 때 따라잡는다. 60개까지 남기고, 기록은 `pull.log`.
- 서버 `data/`와 이 PC의 `data/`는 별개다. 서로 동기화하지 않는다.

## 개발자 모드

- 운영자 구글 계정(`DEV_EMAIL`)으로 로그인하면 `#dev` 페이지가 열린다.
- 볼 수 있는 것: 방문자(기기, IP — 메모리에만 있고 재시작하면 사라짐), 재방문 통계, 동의 여부, 모든 테이블과 실시간 대화,
  친구별 관점, OpenRouter 사용 금액, 받은 의견함.

## 방문자 데이터

- 방문자는 1년짜리 서명 쿠키로 구분하고 자기 테이블만 본다.
- 방문 횟수와 날짜는 `data/meta`에 저장한다. IP는 저장하지 않는다.
- 의견은 `data/feedback.jsonl`, 처리 표시는 `data/feedback_done.json`.
- 방문자 기록은 디버깅에만 쓰고 저장소나 외부로 옮기지 않는다.
