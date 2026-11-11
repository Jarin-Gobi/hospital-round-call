# Hospital Round Call - Stage 4 (웹 병실 관리)

이 버전은 **3단계의 기존 Neon PostgreSQL 테이블을 변경하지 않고** 웹 로그인, 병실/환자 조회, 회진 이벤트 저장과 이력 조회를 추가합니다.

> 테스트 프로젝트 전용. 실제 환자 데이터, 전화번호, 실 의료정보를 입력하지 마세요. 이번 단계는 **SMS / ESP32 / Arduino 전송을 하지 않습니다.** 이벤트 생성만 기록합니다.

## 1. GitHub에 업로드

기존 `hospital-round-call` 저장소의 파일을 **이 ZIP 안의 새 버전으로 교체**합니다.

- `app/main.py` 교체
- `app/security.py` 신규 추가
- `app/__init__.py`, `app/database.py`, `app/models.py`, `app/seed.py`는 포함되어 있으며 기존과 동일한 DB 모델
- `templates/login.html`, `templates/dashboard.html` 신규 추가
- `static/style.css`, `static/app.js` 신규 추가
- `requirements.txt` 교체
- `scripts/generate_secrets.py`, `tests/test_stage4.py`, `README.md` 추가
- `render.yaml`은 기존 서비스 설정 유지

폴더 구조 (저장소 최상위):

```
app/
  __init__.py
  database.py
  main.py
  models.py
  security.py
  seed.py
static/
  app.js
  style.css
templates/
  dashboard.html
  login.html
scripts/
  generate_secrets.py
tests/
  test_stage4.py
requirements.txt
render.yaml
.gitignore
README.md
```

## 2. Render 환경 변수

Render Dashboard → `hospital-round-call` → Environment → 다음 값을 등록합니다.

| Key | Value | 설명 |
|---|---|---|
| DATABASE_URL | 기존 Neon 연결 문자열 | 기존 값 유지, 비밀 |
| ADMIN_API_KEY | 기존 관리자 API 키 | 기존 값 유지, 기존 API 읽기 호환 |
| STAFF_USERNAME | `doctor` | 데모 로그인 아이디 (원하는 영문 아이디 가능) |
| STAFF_PASSWORD_HASH | 로컬에서 생성된 해시 | 실제 비밀번호를 직접 넣지 말 것 |
| SESSION_SECRET | 로컬에서 생성한 랜덤 문자열 | 32자 이상, 비밀 |
| AUTO_INIT_DEMO | `false` | 이미 30명 데이터를 만든 경우 false |
| COOKIE_SECURE | `true` 또는 생략 | HTTPS Render 서버에서 쿠키 보호 |

**비밀번호와 비밀키를 만드는 방법:** Windows PowerShell에서 Python 3가 설치되어 있다면 ZIP을 압축 해제한 폴더에서 다음 명령을 실행합니다.

```powershell
python scripts/generate_secrets.py
```

12자 이상 비밀번호를 입력하면 `STAFF_PASSWORD_HASH=...`와 `SESSION_SECRET=...`가 출력됩니다. **출력은 Render 환경변수에만 복사**합니다. `STAFF_USERNAME`은 `doctor`를 추천합니다. `STAFF_PASSWORD_HASH`에는 출력된 `pbkdf2_sha256$...` 전체 문자열을 입력합니다. 비밀번호 자체는 Render에 넣지 않습니다. `ADMIN_API_KEY`와 `SESSION_SECRET`을 혼동하지 마세요.

> Windows에 Python이 없다면 Render의 Shell은 무료 요금제에서 제공되지 않으므로, Windows에 Python 3를 설치하고 위 명령을 실행하는 것이 가장 간단합니다. 이 스크립트는 추가 라이브러리가 필요하지 않습니다.

## 3. Render 배포

기존 서비스의 Build/Start 명령은 그대로 유지합니다.

Build Command: `pip install -r requirements.txt`

Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

GitHub 업로드 후 자동 재배포가 이루어집니다. 환경변수는 **GitHub 업로드 전에 먼저** 설정해야 합니다. `SESSION_SECRET`이 없으면 서버 시작을 거부하도록 설계했습니다.

## 4. 확인 순서

1. `https://hospital-round-call.onrender.com/health` → `"status":"ok"`
2. `https://hospital-round-call.onrender.com/health/db` → `"database":"connected"`
3. `https://hospital-round-call.onrender.com/login` → 로그인 화면
4. 아이디: STAFF_USERNAME, 비밀번호: 해시 생성 스크립트에 입력했던 원래 비밀번호
5. 대시보드에서 병실 5개 / 환자 30명 / 장치 1개 확인
6. 301호 선택 → P301001 카드 → **회진 알림 생성** → 확인
7. 최근 이력에 301호/1번침상/P301001 이벤트와 **미연동** 상태 표시
8. 새로고침 후에도 이력이 남아 있는지 확인 (PostgreSQL 저장 검증)

## 5. 오류 해결

- `RuntimeError: SESSION_SECRET...` → 환경변수가 없거나 32자보다 짧음
- `500 Internal Server Error` → Render Logs 확인, `DATABASE_URL` 확인
- 로그인 실패 → STAFF_USERNAME, STAFF_PASSWORD_HASH, 해시 생성 당시 비밀번호 확인
- `/api/rooms`에서 401 → 로그인 후 대시보드에서 사용하거나 X-Admin-Key 헤더 사용
- `/health/db` 503 → Neon DB 주소/SSL 확인
- 알림 생성 시 403 → 기존 로그인 세션을 종료 후 다시 로그인, 새로고침
- 병실 데이터 0개 → `AUTO_INIT_DEMO=true`로 한 번 재배포하고 확인 후 `false`로 복귀
- Render 무료 서비스는 15분 유휴 시 잠들고 다시 접속할 때 지연될 수 있습니다.

## 6. 테스트

로컬 테스트:

```bash
python -m pip install -r requirements.txt
python -m pip install httpx
python -m unittest discover -s tests -p 'test_stage4.py'
```

SQLite 임시 파일을 사용하여 Neon 비밀번호 없이 로컬에서 API를 검증합니다.

## 7. 범위와 보안

- `ADMIN_API_KEY`를 사용하는 기존 `/api/summary`, `/api/rooms` 읽기 테스트는 유지합니다.
- 신규 POST `/api/notifications`는 로그인 세션 + CSRF 토큰 필수이며, 중복 `event_id`는 중복 생성하지 않습니다.
- 세션은 8시간 후 만료되고 HTTPS 쿠키가 기본값입니다.
- 인증은 데모용 단일 관리자 계정이며, 실제 병원용 사용자별 권한·감사로그·로그인 시도 제한·비밀번호 회수·접근 통제는 **추가 구현이 필요합니다**.
- 실제 SMS 발송, ESP32 전달, Arduino ACK는 **구현되지 않았고 상태는 `not_connected`**입니다. 다음 단계에서 구현합니다.
