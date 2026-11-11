"""HTTPS polling endpoint connectivity check only. This does NOT send any ACK."""
import os, json, urllib.request, urllib.error
base = os.getenv('ROUND_SERVER_URL','https://hospital-round-call.onrender.com').rstrip('/')
token = os.getenv('DEVICE_API_KEY','')
if len(token)<32:
    raise SystemExit('Set DEVICE_API_KEY (Render와 같은 값, 32자 이상) in local environment first.')
url = base + '/api/device/notifications?device_id=ESP32-001'
req = urllib.request.Request(url,headers={'Authorization':'Bearer '+token})
try:
    with urllib.request.urlopen(req, timeout=120) as response:
        print('HTTP',response.status)
        print(json.dumps(json.load(response),ensure_ascii=False,indent=2))
except urllib.error.HTTPError as e:
    print('HTTP',e.code,e.read().decode('utf-8','replace'))
