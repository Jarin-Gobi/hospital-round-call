import os, tempfile, hashlib, re, unittest
from pathlib import Path
TEMP=tempfile.TemporaryDirectory()
os.environ.update(DATABASE_URL='sqlite:///'+str(Path(TEMP.name)/'test.db'),SESSION_SECRET='testing-secret-value-must-be-at-least-thirty-two-characters',COOKIE_SECURE='false',STAFF_USERNAME='doctor',ADMIN_API_KEY='a'*40,DEVICE_API_KEY='b'*48,AUTO_INIT_DEMO='true')
salt=bytes.fromhex('0123456789abcdef0123456789abcdef')
digest=hashlib.pbkdf2_hmac('sha256',b'testpassword123',salt,200_000)
os.environ['STAFF_PASSWORD_HASH']=f'pbkdf2_sha256$200000${salt.hex()}${digest.hex()}'
from fastapi.testclient import TestClient
from app.database import Base,SessionLocal,engine
from app.seed import seed_demo_data
from app.main import app
class Stage5Test(unittest.TestCase):
 def test_roundtrip(self):
  Base.metadata.create_all(engine)
  with SessionLocal() as db: seed_demo_data(db)
  with TestClient(app,base_url='http://testserver') as client:
   self.assertEqual(client.post('/login',data={'username':'doctor','password':'testpassword123'}).status_code,200)
   csrf=re.search(r'name="csrf-token" content="([^"]+)"',client.get('/dashboard').text).group(1)
   payload={'patient_id':'P301001','event_id':'CALL_'+'a'*32}
   r=client.post('/api/notifications',json=payload,headers={'X-CSRF-Token':csrf})
   self.assertEqual(r.status_code,201,r.text)
   self.assertEqual(r.json()['sms_status'],'test_mode')
   self.assertEqual(client.post('/api/notifications',json=payload,headers={'X-CSRF-Token':csrf}).status_code,200)
   url='/api/device/notifications?device_id=ESP32-001'
   self.assertEqual(client.get(url).status_code,401)
   auth={'Authorization':'Bearer '+'b'*48}
   self.assertEqual(client.get('/api/device/notifications?device_id=other',headers=auth).status_code,403)
   item=client.get(url,headers=auth).json()
   self.assertEqual(item['patient_id'],'P301001')
   ack={'device_id':'ESP32-001','event_id':payload['event_id'],'stage':'arduino_received'}
   self.assertEqual(client.post('/api/device/ack',json=ack,headers=auth).status_code,409)
   ack['stage']='esp32_received'
   self.assertEqual(client.post('/api/device/ack',json=ack,headers=auth).status_code,200)
   ack['stage']='arduino_received'
   self.assertEqual(client.post('/api/device/ack',json=ack,headers=auth).status_code,200)
   self.assertIsNone(client.get(url,headers=auth).json()['event'])
   history=client.get('/api/notifications').json()
   self.assertEqual(history[0]['arduino_status'],'received')
   self.assertEqual(history[0]['esp32_status'],'received')
if __name__=='__main__':unittest.main()
