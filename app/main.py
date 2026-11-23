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

app = FastAPI(title='Hospital Round Call', version='0.6.0', docs_url=None, redoc_url=None, lifespan=lifespan)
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
        'bed_assignments': db.scalar(select(func.count()).select_from(BedAssignment)),
        'devices': db.scalar(select(func.count()).select_from(Device)),
    }

@app.get('/api/rooms')
def rooms(_: str = Depends(require_staff), db: Session = Depends(db_session)):
    output = []
    for room in db.scalars(select(Room).order_by(Room.room_number)):
        beds = db.execute(select(BedAssignment, Patient).join(Patient, BedAssignment.patient_id == Patient.patient_id).where(BedAssignment.room_id == room.room_id).order_by(BedAssignment.bed_number)).all()
        output.append({
            'room_id': room.room_id,
            'room_number': room.room_number,
            'capacity': room.capacity,
            'beds': [{
                'bed_number': a.bed_number,
                'patient_id': a.patient_id,
                'test_patient_name': p.test_patient_name,
                'notification_enabled': p.notification_enabled,
            } for a, p in beds],
        })
    return output

@app.get('/api/notifications')
def list_notifications(limit: int = 20, _: str = Depends(require_staff), db: Session = Depends(db_session)):
    if not 1 <= limit <= 100:
        raise HTTPException(422, 'limit must be 1-100')
    notes = db.scalars(select(Notification).order_by(Notification.created_at.desc()).limit(limit)).all()
    return [serialize_notification(note) for note in notes]

class CreateNotification(BaseModel):
    patient_id: str = Field(min_length=1, max_length=32)
    event_id: str = Field(pattern=r'^CALL_[0-9a-f]{32}$')

@app.post('/api/notifications', status_code=201)
def create_notification(payload: CreateNotification, request: Request,
                        x_csrf_token: str | None = Header(default=None, alias='X-CSRF-Token'),
                        user: str = Depends(require_staff), db: Session = Depends(db_session)):
    # For the dashboard we require its CSRF token. Administrative API-key scripts
    # are intentionally read-only during this stage.
    if user == 'api-admin':
        raise HTTPException(403, '이 단계에서는 웹 대시보드에서만 알림을 생성할 수 있습니다.')
    ensure_csrf(request, x_csrf_token)

    existing = db.get(Notification, payload.event_id)
    if existing:
        if existing.patient_id != payload.patient_id:
            raise HTTPException(409, 'event_id가 다른 환자에 사용되었습니다.')
        return JSONResponse(serialize_notification(existing), status_code=200)

    assignment = db.scalar(select(BedAssignment).where(BedAssignment.patient_id == payload.patient_id))
    patient = db.get(Patient, payload.patient_id)
    if not assignment or not patient:
        raise HTTPException(404, '배정된 환자를 찾을 수 없습니다.')
    if not patient.notification_enabled:
        raise HTTPException(409, '이 환자의 알림 기능은 비활성화되어 있습니다.')
    room = db.get(Room, assignment.room_id)
    message = f'{room.room_number}호 환자분, 의사 선생님께서 회진을 위해 방문하십니다.'
    notification = Notification(
        event_id=payload.event_id, patient_id=patient.patient_id,
        room_number_snapshot=room.room_number,
        bed_number_snapshot=assignment.bed_number,
        message=message,
        # SMS is recorded only as a test-mode event. No external SMS is sent.
        sms_status='test_mode', esp32_status='pending', arduino_status='pending',
    )
    db.add(notification)
    db.add(SmsDelivery(event_id=payload.event_id, status='test_mode'))
    # Provision the direct Wi-Fi Arduino once. Do not modify old ESP32 events.
    device_id = 'ARDUINO-001'
    if db.get(Device, device_id) is None:
        db.add(Device(device_id=device_id, device_name='D1 R1 ESP8266 LED+Buzzer', device_status='not_connected'))
        db.flush()
    db.add(NotificationDelivery(event_id=payload.event_id, device_id=device_id, status='pending', attempt_count=0))
    try:
        db.commit()
    except Exception:
        db.rollback()
        # Unique event id may be concurrently posted from the same tab.
        found = db.get(Notification, payload.event_id)
        if found and found.patient_id == payload.patient_id:
            return JSONResponse(serialize_notification(found), status_code=200)
        logger.exception('Notification insert failed')
        raise HTTPException(503, '이벤트 저장 중 오류가 발생했습니다.')
    return serialize_notification(notification)


# Device API: polling, then separate receipt acknowledgements.
# Render's free service may sleep and delay requests; the device must retry.
def require_device(authorization: str | None = Header(default=None, alias='Authorization')) -> str:
    key = os.getenv('DEVICE_API_KEY', '')
    if len(key) < 32 or not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, '장치 인증 실패')
    if not hmac.compare_digest(authorization[7:], key):
        raise HTTPException(401, '장치 인증 실패')
    return 'ARDUINO-001'

@app.get('/api/device/notifications')
def poll_device(device_id: str, authorized_id: str = Depends(require_device), db: Session = Depends(db_session)):
    if device_id != authorized_id:
        raise HTTPException(403, '해당 장치의 알림만 조회할 수 있습니다.')
    device = db.get(Device, authorized_id)
    if device is None:
        raise HTTPException(404, '등록되지 않은 장치입니다.')
    device.last_connected_at = datetime.now(timezone.utc)
    device.device_status = 'connected'
    # Queue: retry while no final output ACK. After output_completed, deliver the next event.
    # Row locking prevents simultaneous claims; event_id-based ACK is idempotent.
    row = db.execute(
        select(NotificationDelivery, Notification)
        .join(Notification, Notification.event_id == NotificationDelivery.event_id)
        .where(NotificationDelivery.device_id == authorized_id,
               NotificationDelivery.status.in_(['pending', 'sent', 'esp32_received']))
        .order_by(Notification.created_at, Notification.event_id)
        .limit(1)
        .with_for_update(of=NotificationDelivery, skip_locked=True)
    ).first()
    if row is None:
        db.commit()
        return {'event': None}
    delivery, note = row
    delivery.attempt_count += 1
    if delivery.status == 'pending':
        delivery.status = 'sent'
    if note.esp32_status == 'pending':
        note.esp32_status = 'sent'
    answer = {
        'event': 'ROUND_CALL', 'event_id': note.event_id,
        'patient_id': note.patient_id, 'room_number': note.room_number_snapshot,
        'bed_number': note.bed_number_snapshot, 'message': note.message,
        'timestamp': note.created_at.isoformat(),
    }
    db.commit()
    return answer

class DeviceAck(BaseModel):
    device_id: str = Field(min_length=1, max_length=40)
    event_id: str = Field(pattern=r'^CALL_[0-9a-f]{32}$')
    stage: str = Field(pattern=r'^(device_received|output_completed)$')


@app.post('/api/device/ack')
def device_ack(payload: DeviceAck, authorized_id: str = Depends(require_device), db: Session = Depends(db_session)):
    if payload.device_id != authorized_id:
        raise HTTPException(403, '장치 ID가 일치하지 않습니다.')

    delivery = db.scalar(select(NotificationDelivery).where(
        NotificationDelivery.device_id == authorized_id,
        NotificationDelivery.event_id == payload.event_id).with_for_update())
    if delivery is None:
        raise HTTPException(404, '전송 대상 이벤트가 없습니다.')
    note = db.get(Notification, payload.event_id)
    if note is None:
        raise HTTPException(404, '이벤트가 없습니다.')

    if payload.stage == 'device_received':
        if delivery.status != 'arduino_received':
            delivery.status = 'esp32_received'  # legacy DB state: direct device received
        note.esp32_status = 'received'  # legacy UI field used for network receipt
    elif payload.stage == 'output_completed':
        if delivery.status not in ('esp32_received', 'arduino_received'):
            raise HTTPException(409, 'device_received ACK가 먼저 필요합니다.')
        delivery.status = 'arduino_received'  # legacy DB state: device output completed
        delivery.arduino_ack_at = datetime.now(timezone.utc)
        note.esp32_status = 'received'
        note.arduino_status = 'received'

    db.commit()
    return {'event_id': payload.event_id, 'stage': payload.stage, 'ok': True}


@app.get('/api/device/status')
def device_status(device_id: str, authorized_id: str = Depends(require_device), db: Session = Depends(db_session)):
    if device_id != authorized_id:
        raise HTTPException(403, '해당 장치만 조회할 수 있습니다.')
    device = db.get(Device, authorized_id)
    if device is None:
        raise HTTPException(404, '등록되지 않은 장치입니다.')
    return {'device_id': device.device_id, 'device_status': device.device_status,
            'last_connected_at': device.last_connected_at.isoformat() if device.last_connected_at else None}
