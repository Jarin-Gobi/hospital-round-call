import os
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

class Base(DeclarativeBase):
    pass

def get_database_url():
    url = os.environ.get('DATABASE_URL', '').strip()
    if not url:
        raise RuntimeError('DATABASE_URL environment variable is not configured')
    if url.startswith('postgres://'):
        url = 'postgresql://' + url[len('postgres://'):]
    if url.startswith('postgresql://'):
        url = 'postgresql+psycopg://' + url[len('postgresql://'):]
    if not (url.startswith('postgresql+psycopg://') or url.startswith('sqlite://')):
        raise RuntimeError('Unsupported database URL scheme')
    return url

engine = create_engine(
    get_database_url(),
    pool_pre_ping=True,
    pool_recycle=300,
    pool_size=2,
    max_overflow=1,
    pool_timeout=10,
    connect_args={'connect_timeout': 10} if not get_database_url().startswith('sqlite://') else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
