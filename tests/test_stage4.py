import os
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///' + str(Path(TMP.name) / 'test.db')
os.environ['SESSION_SECRET'] = 'testing-secret-value-must-be-at-least-thirty-two-characters'
os.environ['COOKIE_SECURE'] = 'false'  # local test client uses http, Render must use true
os.environ['STAFF_USERNAME'] = 'doctor'
os.environ['ADMIN_API_KEY'] = 'test-readonly-key'
os.environ['AUTO_INIT_DEMO'] = 'true'
import hashlib
salt = bytes.fromhex('0123456789abcdef0123456789abcdef')
password = 'testpassword123'
hashed = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 200_000)
os.environ['STAFF_PASSWORD_HASH'] = f'pbkdf2_sha256$200000${salt.hex()}${hashed.hex()}'

from fastapi.testclient import TestClient
from app.database import Base, SessionLocal, engine
from app.main import app
from app.seed import seed_demo_data

class Stage4Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            seed_demo_data(db)
        cls.client = TestClient(app, base_url='http://testserver')

    def test_flow(self):
        client=self.client
        self.assertEqual(client.get('/health/db').json()['database'], 'connected')
        self.assertEqual(client.get('/api/rooms').status_code,401)
        self.assertEqual(client.get('/login').status_code,200)
        bad=client.post('/login',data={'username':'doctor','password':'incorrect'},follow_redirects=False)
        self.assertEqual(bad.status_code,401)
        res=client.post('/login',data={'username':'doctor','password':password},follow_redirects=False)
        self.assertEqual(res.status_code,303)
        html=client.get('/dashboard')
        self.assertEqual(html.status_code,200)
        from itsdangerous import TimestampSigner
        # API key compatibility remains read-only.
        self.assertEqual(client.get('/api/summary').json()['patients'],30)
        self.assertEqual(len(client.get('/api/rooms').json()),5)
        csrf = __import__('re').search('name="csrf-token" content="([^"]+)"',html.text).group(1)
        payload={'patient_id':'P301001','event_id':'CALL_'+'a'*32}
        self.assertEqual(client.post('/api/notifications',json=payload).status_code,403)
        created=client.post('/api/notifications',json=payload,headers={'X-CSRF-Token':csrf})
        self.assertEqual(created.status_code,201,created.text)
        self.assertEqual(created.json()['sms_status'],'not_connected')
        self.assertEqual(created.json()['arduino_status'],'not_connected')
        again=client.post('/api/notifications',json=payload,headers={'X-CSRF-Token':csrf})
        self.assertEqual(again.status_code,200)
        self.assertEqual(len(client.get('/api/notifications').json()),1)
        invalid=client.post('/api/notifications',json={'patient_id':'P000000','event_id':'CALL_'+'b'*32},headers={'X-CSRF-Token':csrf})
        self.assertEqual(invalid.status_code,404)
        logout=client.post('/logout',headers={'X-CSRF-Token':csrf})
        self.assertEqual(logout.status_code,200)
        self.assertEqual(client.get('/api/rooms').status_code,401)

if __name__=='__main__':unittest.main()
