# Hospital Round Call — Stage 2

Render 배포를 위한 최소 FastAPI 서버입니다. 실제 환자 정보나 인증키를 사용하지 않습니다.

## GitHub 업로드
1. GitHub에서 `hospital-round-call` 저장소(Private)를 생성합니다.
2. 이 폴더에 있는 파일과 `app/` 폴더를 저장소 루트에 업로드합니다.
3. Render에 로그인한 다음 `New` → `Web Service` → GitHub 저장소를 연결합니다.
4. Runtime: Python 3 / Plan: Free
5. Build Command: `pip install -r requirements.txt`
6. Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
7. Health Check Path: `/health`
8. 배포가 완료되면 `https://<서비스주소>.onrender.com/health`를 엽니다.

## 로컬 실행 (선택)
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## 현재 범위
- `/` 기본 응답
- `/health` 상태 확인
- 아직 PostgreSQL, 인증, 환자 목록, 문자, 장치 API를 구현하지 않았습니다. 다음 단계에서 순차적으로 추가합니다.

## 보안
- 인증이 구현될 때까지 환자 데이터나 기기 토큰을 등록하지 마세요.
- `.env` 파일을 GitHub에 올리지 마세요.
