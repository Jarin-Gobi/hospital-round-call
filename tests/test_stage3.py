"""Local SQLite smoke test; Neon connection must be checked after deployment."""
import os
import tempfile
from pathlib import Path

# Set before importing the application, which constructs the SQLAlchemy engine.
tmpdir = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///' + str(Path(tmpdir.name) / 'test.db')
os.environ['AUTO_INIT_DEMO'] = 'true'
os.environ['ADMIN_API_KEY'] = 'test-admin-key-test-admin-key-test-123'

from fastapi.testclient import TestClient
from app.main import app


def test_bootstrap_api_and_idempotency():
    with TestClient(app) as client:
        assert client.get('/health').status_code == 200
        assert client.get('/health/db').json() == {'database': 'connected'}
        assert client.get('/api/rooms').status_code == 401
        headers = {'X-Admin-Key': os.environ['ADMIN_API_KEY']}
        summary = client.get('/api/summary', headers=headers).json()
        assert summary == {'rooms': 5, 'patients': 30, 'bed_assignments': 30, 'devices': 1}
        rooms = client.get('/api/rooms', headers=headers).json()
        assert rooms[0]['beds'][0]['patient_id'] == 'P301001'
        assert len(rooms) == 5

    # Re-running startup should not duplicate data.
    with TestClient(app) as client:
        assert client.get('/api/summary', headers=headers).json() == summary
