import logging
import os
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Header, HTTPException, status
from sqlalchemy import select, func, text
from sqlalchemy.orm import Session
from .database import Base, SessionLocal, engine
from .models import Room, Patient, BedAssignment, Device  # also load all tables below
from . import models
from .seed import seed_demo_data

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('hospital-round')

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Database bootstrap is controlled by a separate flag and cannot be triggered from the web.
    # On connection failure keep /health available for diagnosing deployment.
    if os.environ.get('AUTO_INIT_DEMO', 'false').lower() == 'true':
        try:
            Base.metadata.create_all(bind=engine)
            with SessionLocal() as db:
                seed_demo_data(db)
            logger.info('Demo database initialization successful')
        except Exception:
            logger.exception('Demo database initialization failed (no credentials printed)')
    yield
    engine.dispose()

app = FastAPI(title='Hospital Round Call - Stage 3', version='0.3.0', docs_url=None, redoc_url=None, lifespan=lifespan)

def db_session():
    with SessionLocal() as db:
        yield db

def require_admin_key(x_admin_key: str | None = Header(default=None, alias='X-Admin-Key')):
    from secrets import compare_digest
    expected = os.environ.get('ADMIN_API_KEY', '')
    if not expected:
        raise HTTPException(status_code=503, detail='Admin API is not configured')
    if x_admin_key is None or not compare_digest(x_admin_key, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Invalid admin credentials')

@app.get('/')
def root():
    return {'service': 'hospital-round-call', 'stage': 3, 'message': 'Render server running'}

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
        logger.exception('Database health check failed')
        raise HTTPException(status_code=503, detail='Database connection failed; see Render logs')

@app.get('/api/summary', dependencies=[Depends(require_admin_key)])
def summary(db: Session = Depends(db_session)):
    try:
        return {
            'rooms': db.scalar(select(func.count()).select_from(Room)),
            'patients': db.scalar(select(func.count()).select_from(Patient)),
            'bed_assignments': db.scalar(select(func.count()).select_from(BedAssignment)),
            'devices': db.scalar(select(func.count()).select_from(Device)),
        }
    except Exception:
        logger.exception('Database summary failed')
        raise HTTPException(status_code=503, detail='Database query failed')

@app.get('/api/rooms', dependencies=[Depends(require_admin_key)])
def rooms(db: Session = Depends(db_session)):
    try:
        all_rooms = db.scalars(select(Room).order_by(Room.room_number)).all()
        result = []
        for room in all_rooms:
            assignments = db.scalars(select(BedAssignment).where(BedAssignment.room_id == room.room_id).order_by(BedAssignment.bed_number)).all()
            result.append({
                'room_number': room.room_number,
                'capacity': room.capacity,
                'beds': [{'bed_number': a.bed_number, 'patient_id': a.patient_id} for a in assignments]
            })
        return result
    except Exception:
        logger.exception('Rooms query failed')
        raise HTTPException(status_code=503, detail='Database query failed')
