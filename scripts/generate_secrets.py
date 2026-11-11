"""Run locally: python scripts/generate_secrets.py (do not upload generated output)."""
import getpass
import hashlib
import secrets

password = getpass.getpass('의료진 테스트 로그인 비밀번호 (12자 이상): ')
if len(password) < 12:
    raise SystemExit('오류: 12자 이상의 비밀번호를 사용하세요.')
salt = secrets.token_bytes(16)
iterations = 600_000
hashed = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iterations)
print('\nRender 환경변수에 다음 두 값을 입력하세요. 절대 GitHub에 저장하지 마세요.\n')
print(f'STAFF_PASSWORD_HASH=pbkdf2_sha256${iterations}${salt.hex()}${hashed.hex()}')
print(f'SESSION_SECRET={secrets.token_urlsafe(48)}')
