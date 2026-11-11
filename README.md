# Hospital Round Call — 5단계: SMS 테스트 모드 + 장치 Polling API

## 변경된 기능

기존 4단계 로그인, 병실 목록, 환자 고유번호 검색, 회진 알림 생성, 알림 이력을 유지합니다.

- 회진 알림 생성 시 기존 `notifications`와 함께 `notification_deliveries`에 `ESP32-001` 대상 대기 레코드를 생성합니다.
- `sms_deliveries`에는 **테스트 모드** 상태만 기록합니다. 실제 문자 발송, SMS API 호출, 휴대전화 수신은 하지 않습니다.
- ESP32가 서버에서 주기적으로 알림을 가져갈 수 있도록 장치 인증 HTTPS API를 추가합니다.
- ESP32 수신 ACK와 Arduino 수신 ACK를 구분합니다. 서버에서 보냈거나 API를 조회했다는 사실만으로 최종 수신 완료라고 표시하지 않습니다.
- 사용자가 삭제를 요청한 개발 단계 안내 배너, 측면의 가상 환자 안내, 바닥글을 웹 화면에서 제거했습니다. 다만 알림 이력에는 실제로 수행된 상태만 표시합니다.

**개발 및 시험용 코드입니다. 환자 실명/연락처/의료정보를 입력하지 마세요. 의료현장 실사용용 인증·감사·가용성 요건을 충족하지 않습니다.**

## GitHub 업로드

압축을 풀고 **내용물**을 기존 GitHub `hospital-round-call` 저장소 최상위에 업로드하여 **동일 경로의 파일을 교체**합니다.

```
app/__init__.py
app/main.py                  # 교체
app/database.py
app/models.py
app/seed.py
app/security.py
templates/dashboard.html     # 교체
templates/login.html
static/app.js                # 교체
static/style.css
scripts/generate_secrets.py
scripts/check_device_queue.py  # 신규
tests/test_stage5.py          # 신규
requirements.txt
render.yaml
README.md
```

기존 `app/` 폴더는 유지합니다. `database.py`, `models.py` 등이 루트에 새로 생성되지 않도록 주의하세요.

## Render 환경변수

기존 `DATABASE_URL`, `ADMIN_API_KEY`, `STAFF_USERNAME`, `STAFF_PASSWORD_HASH`, `SESSION_SECRET`, `COOKIE_SECURE=true`는 그대로 둡니다.

- `AUTO_INIT_DEMO=false` 유지
- **신규** `DEVICE_API_KEY`: 32자 이상의 랜덤 문자열. Render의 Generate 기능을 이용하거나 Python `python -c "import secrets; print(secrets.token_urlsafe(48))"`로 생성할 수 있습니다.

`DEVICE_API_KEY`는 **ESP32용 비밀값**이며 의료진 비밀번호, `ADMIN_API_KEY`와 다른 값을 사용합니다. GitHub, 화면 캡처, 채팅에 공개하지 마세요.

Render → Environment → Add Environment Variable → Save and deploy. GitHub 커밋 이후 Live를 확인합니다.

### 확인 순서

1. `https://hospital-round-call.onrender.com/health` → `status: ok`
2. `https://hospital-round-call.onrender.com/health/db` → `database: connected`
3. `/login` 의료진 로그인 → 301호 P301001 환자 선택 → **회진 알림 요청**.
4. 알림 이력의 SMS는 `테스트 모드`, ESP32/Arduino는 `대기`로 표시됩니다.
5. 장치 API 테스트는 Windows PowerShell에서 아래와 같이 진행합니다. 비밀키를 커맨드 인자로 직접 입력하지 않으므로 셸 히스토리에 값이 남을 가능성을 줄입니다.

```powershell
$env:DEVICE_API_KEY = Read-Host "Render DEVICE_API_KEY를 입력하세요"
python scripts/check_device_queue.py
Remove-Item Env:DEVICE_API_KEY
```

명령을 실행하는 위치는 ZIP을 압축 해제한 프로젝트 폴더입니다. 결과 예시:

```json
{
  "event": "ROUND_CALL",
  "event_id": "CALL_...",
  "patient_id": "P301001",
  "room_number": "301",
  "bed_number": 1,
  "message": "301호 환자분, 의사 선생님께서 회진을 위해 방문하십니다.",
  "timestamp": "..."
}
```

해당 테스트 도구는 **조회만 수행하고 ACK를 보내지 않습니다.** 알림이 조회되었다고 해서 ESP32나 Arduino가 실제 수신한 것은 아닙니다. 여러 이벤트가 있으면 가장 먼저 대기 중인 하나만 반환됩니다. 나중에 ESP32는 `event_id`로 중복 처리를 막아야 합니다.

## 장치용 API 계약

### GET `/api/device/notifications?device_id=ESP32-001`

헤더: `Authorization: Bearer <DEVICE_API_KEY>`

대기 이벤트가 없으면 `{ "event": null }`, 있으면 ROUND_CALL JSON을 반환합니다. 기존 이벤트는 Arduino ACK 전까지 재조회될 수 있습니다. Render 무료 서비스는 잠든 뒤 재시작할 수 있으므로 요청 타임아웃과 재시도를 처리해야 합니다.

### POST `/api/device/ack`

헤더: `Authorization: Bearer <DEVICE_API_KEY>`, `Content-Type: application/json`

**ESP32가 JSON 파싱·검증을 끝냈을 때만** 다음을 전송합니다.

```json
{"device_id":"ESP32-001","event_id":"CALL_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","stage":"esp32_received"}
```

**Arduino에서 동일 이벤트 ID의 ACK를 실제로 받아 검증한 뒤에만** 다음을 전송합니다.

```json
{"device_id":"ESP32-001","event_id":"CALL_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","stage":"arduino_received"}
```

`event_id`는 실제 서버에서 받은 ID로 교체합니다. ACK는 성공 시 `200 {"ok":true,...}`이며, 순서가 잘못된 Arduino ACK는 409입니다. API 호출을 직접 시험 목적으로 사용해 성공 응답을 받더라도, 그것을 실제 하드웨어 수신 검증으로 해석하지 마세요.

## 기존 DB 호환성

기존 3·4단계 DB 테이블 정의는 변경하지 않습니다. 테이블 삭제/재생성/초기화 불필요합니다. **이번 배포 이후 새로 생성한 이벤트부터** device delivery 큐가 추가됩니다. 과거 단계의 이벤트는 자동으로 장치로 보내지지 않습니다.

## 테스트

`python -m unittest discover -s tests -p test_stage5.py -v` (Python 환경에 `fastapi`, `httpx`, `sqlalchemy`, `psycopg`, `jinja2`, `itsdangerous` 등 설치 필요)

로컬 SQLite 기반 자동 테스트는 DB/보안/장치 API 동작 검증용입니다. 실제 Render·Neon 및 ESP32 UART 연결 시험은 별도입니다.

## 향후

1. ESP32 펌웨어에서 Wi-Fi + HTTPS 요청 + JSON 검증 + `esp32_received` ACK
2. ESP32–ESP8266 D1 R1 UART 연결 후 실제 `arduino_received` ACK
3. 외부 문자 서비스의 계정/발신번호 등록 완료 후 SMS API 연결 및 발송 결과 기록
