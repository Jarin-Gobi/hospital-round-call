import logging
import hashlib
import hmac
import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Form, Header, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware
from starlette.templating import Jinja2Templates

from .database import Base, SessionLocal, engine
from .models import BedAssignment, Device, Notification, NotificationDelivery, SmsDelivery, Patient, Room
from . import models  # register all SQLAlchemy tables
from .security import check_password, ensure_csrf, require_staff, start_session
from .seed import seed_demo_data

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('hospital-round')
ROOT = Path(__file__).resolve().parents[1]

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema from stage 3 is unchanged; this is safe for its existing tables.
    if os.getenv('AUTO_INIT_DEMO', 'false').lower() == 'true':
        try:
            Base.metadata.create_all(bind=engine)
            with SessionLocal() as db:
                seed_demo_data(db)
            logger.info('Demo database initialization successful')
        except Exception:
            logger.exception('Demo database initialization failed')
    yield
    engine.dispose()

app = FastAPI(title='Hospital Round Call - Stage 5', version='0.5.0', docs_url=None, redoc_url=None, lifespan=lifespan)
# Render terminates HTTPS at its proxy. The public site always uses HTTPS.
secret = os.getenv('SESSION_SECRET', '')
if len(secret) < 32:
    raise RuntimeError('SESSION_SECRET must be set to a random value of at least 32 characters')
app.add_middleware(SessionMiddleware, secret_key=secret, same_site='lax', https_only=os.getenv('COOKIE_SECURE', 'true').lower() != 'false', max_age=8 * 3600)
app.mount('/static', StaticFiles(directory=str(ROOT / 'static')), name='static')
templates = Jinja2Templates(directory=str(ROOT / 'templates'))

def db_session():
    with SessionLocal() as db:
        yield db


def serialize_notification(note: Notification):
    return {
        'event_id': note.event_id, 'patient_id': note.patient_id,
        'room_number': note.room_number_snapshot,
        'bed_number': note.bed_number_snapshot,
        'message': note.message,
        'created_at': note.created_at.isoformat(),
        'sms_status': note.sms_status,
        'esp32_status': note.esp32_status,
        'arduino_status': note.arduino_status,
    }

@app.get('/')
def root(request: Request):
    return RedirectResponse('/dashboard' if request.session.get('staff') else '/login', status_code=303)

@app.get('/health')
def health():
    return {'service': 'hospital-round-call', 'status': 'ok', 'timestamp': datetime.now(timezone.utc).isoformat()}

@app.get('/health/db')
def health_db():
    try:
        with SessionLocal() as db:
            db.execute(text('SELECT 1'))
        return {'database': 'connected'}
    except Exception:
        logger.exception('DB health failed')
        raise HTTPException(503, 'Database connection failed; see Render logs')

@app.get('/login', response_class=HTMLResponse)
def login_form(request: Request):
    if request.session.get('staff'):
        return RedirectResponse('/dashboard', status_code=303)
    return templates.TemplateResponse(request, 'login.html', {'error': None})

@app.post('/login')
async def login(request: Request):
    from urllib.parse import parse_qs
    # Small form body; no python-multipart dependency needed for URL-encoded forms.
    body = (await request.body()).decode('utf-8')
    fields = parse_qs(body, keep_blank_values=True)
    username = (fields.get('username') or [''])[0]
    password = (fields.get('password') or [''])[0]
    expected_name = os.getenv('STAFF_USERNAME', 'admin')
    if username != expected_name or not check_password(password):
        logger.warning('Staff login rejected')
        return templates.TemplateResponse(request, 'login.html', {'error': '아이디 또는 비밀번호가 올바르지 않습니다.'}, status_code=401)
    start_session(request, username)
    return RedirectResponse('/dashboard', status_code=303)

@app.post('/logout')
def logout(request: Request, x_csrf_token: str | None = Header(default=None, alias='X-CSRF-Token')):
    ensure_csrf(request, x_csrf_token)
    request.session.clear()
    return {'ok': True}

@app.get('/dashboard', response_class=HTMLResponse)
def dashboard(request: Request):
    if not request.session.get('staff'):
        return RedirectResponse('/login', status_code=303)
    return templates.TemplateResponse(request, 'dashboard.html', {
        'username': request.session['staff'],
        'csrf_token': request.session.get('csrf', ''),
    })

@app.get('/api/summary')
def summary(_: str = Depends(require_staff), db: Session = Depends(db_session)):
    return {
        'rooms': db.scalar(select(func.count()).select_from(Room)),
        'patients': db.scalar(select(func.count()).select_from(Patient)),
