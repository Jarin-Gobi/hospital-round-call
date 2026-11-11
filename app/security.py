import hashlib
import hmac
import os
import secrets
from fastapi import Header, HTTPException, Request
from starlette.status import HTTP_401_UNAUTHORIZED, HTTP_403_FORBIDDEN


def check_password(value: str) -> bool:
    encoded = os.getenv('STAFF_PASSWORD_HASH', '')
    try:
        algorithm, iterations, salt_hex, digest_hex = encoded.split('$')
        if algorithm != 'pbkdf2_sha256':
            return False
        iterations = int(iterations)
        if iterations < 200_000 or iterations > 2_000_000:
            return False
        expected = bytes.fromhex(digest_hex)
        salt = bytes.fromhex(salt_hex)
        actual = hashlib.pbkdf2_hmac('sha256', value.encode(), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def require_staff(request: Request, x_admin_key: str | None = Header(default=None, alias='X-Admin-Key')) -> str:
    if request.session.get('staff') == os.environ.get('STAFF_USERNAME', 'admin') and request.session.get('staff'):
        return request.session['staff']
    key = os.getenv('ADMIN_API_KEY', '')
    if key and x_admin_key and hmac.compare_digest(x_admin_key, key):
        return 'api-admin'
    raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail='로그인이 필요합니다.')


def ensure_csrf(request: Request, token: str | None) -> None:
    expected = request.session.get('csrf')
    if not expected or not token or not hmac.compare_digest(str(expected), str(token)):
        raise HTTPException(status_code=HTTP_403_FORBIDDEN, detail='보안 토큰이 올바르지 않습니다.')
    # CSRF tokens prevent forged requests. Origin validation offers an additional layer.
    origin = request.headers.get('origin')
    if origin:
        from urllib.parse import urlsplit
        site = urlsplit(str(request.base_url))
        source = urlsplit(origin)
        if source.scheme != site.scheme or source.netloc != site.netloc:
            raise HTTPException(status_code=HTTP_403_FORBIDDEN, detail='요청 출처가 올바르지 않습니다.')


def start_session(request: Request, username: str):
    request.session.clear()
    request.session['staff'] = username
    request.session['csrf'] = secrets.token_urlsafe(32)
