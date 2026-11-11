from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(title="Hospital Round Call - Stage 2", version="0.1.0", docs_url=None, redoc_url=None)

@app.get("/")
def root():
    return {"service": "hospital-round-call", "stage": 2, "message": "Render server running"}

@app.get("/health")
def health():
    return {"service": "hospital-round-call", "status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}
