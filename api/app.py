import os
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field


OLLAMA_URL = os.getenv("OLLAMA_URL", "http://ollama:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
ADMIN_PIN = os.getenv("ADMIN_PIN", "")
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS", "https://fakefortnite14gg-source.github.io"
    ).split(",")
    if origin.strip()
]
PROMPT_FILE = Path(os.getenv("PROMPT_FILE", "/app/data/system_prompt.txt"))
DEFAULT_PROMPT = (
    "Du bist Nova, ein hilfreicher KI-Assistent. Antworte freundlich, klar und auf Deutsch. "
    "Wenn du etwas nicht sicher weißt, sag das ehrlich."
)

if len(ADMIN_PIN) < 6:
    raise RuntimeError("ADMIN_PIN muss als Server-Umgebungsvariable mindestens 6 Zeichen haben.")

app = FastAPI(title="Nova KI API", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

sessions: dict[str, float] = {}
requests_by_ip: dict[str, deque[float]] = defaultdict(deque)
login_attempts: dict[str, deque[float]] = defaultdict(deque)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)


class LoginRequest(BaseModel):
    pin: str = Field(min_length=1, max_length=64)


class PromptRequest(BaseModel):
    system_prompt: str = Field(min_length=10, max_length=4000)


def client_key(request: Request) -> str:
    # Trust the peer address only; do not trust a user-supplied X-Forwarded-For header.
    return request.client.host if request.client else "unknown"


def enforce_limit(bucket: dict[str, deque[float]], key: str, limit: int, window: int) -> None:
    now = time.time()
    events = bucket[key]
    while events and events[0] < now - window:
        events.popleft()
    if len(events) >= limit:
        raise HTTPException(status_code=429, detail="Zu viele Versuche. Bitte später erneut probieren.")
    events.append(now)


def current_prompt() -> str:
    try:
        value = PROMPT_FILE.read_text(encoding="utf-8").strip()
        return value or DEFAULT_PROMPT
    except FileNotFoundError:
        return DEFAULT_PROMPT


def require_admin(authorization: str | None = Header(default=None)) -> str:
    scheme, _, token = (authorization or "").partition(" ")
    expiry = sessions.get(token)
    if scheme.lower() != "bearer" or not token or not expiry or expiry < time.time():
        sessions.pop(token, None)
        raise HTTPException(status_code=401, detail="Admin-Anmeldung abgelaufen. Bitte erneut anmelden.")
    return token


@app.get("/api/health")
async def health():
    return {"ok": True, "model": OLLAMA_MODEL}


@app.post("/api/chat")
async def chat(body: ChatRequest, request: Request):
    # Caddy is a reverse proxy, so the app's peer address is shared by visitors.
    # A global cap protects a small KVM from a burst of public requests.
    enforce_limit(requests_by_ip, "public", limit=12, window=60)
    messages = [{"role": item.role, "content": item.content} for item in body.messages]
    messages.insert(0, {"role": "system", "content": current_prompt()})
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0)) as client:
            response = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json={"model": OLLAMA_MODEL, "messages": messages, "stream": False},
            )
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=503, detail="Das KI-Modell ist gerade nicht erreichbar.")
    answer = result.get("message", {}).get("content", "").strip()
    if not answer:
        raise HTTPException(status_code=502, detail="Das KI-Modell hat keine Antwort geliefert.")
    return {"answer": answer}


@app.post("/api/admin/login")
async def admin_login(body: LoginRequest, request: Request):
    ip = client_key(request)
    enforce_limit(login_attempts, ip, limit=5, window=900)
    if not secrets.compare_digest(body.pin, ADMIN_PIN):
        raise HTTPException(status_code=401, detail="Der PIN stimmt nicht.")
    token = secrets.token_urlsafe(32)
    sessions[token] = time.time() + 1800
    return {"token": token, "expires_in": 1800}


@app.get("/api/admin/settings")
async def get_settings(_: str = Depends(require_admin)):
    return {"system_prompt": current_prompt()}


@app.put("/api/admin/settings")
async def update_settings(body: PromptRequest, _: str = Depends(require_admin)):
    PROMPT_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_file = PROMPT_FILE.with_suffix(".tmp")
    temp_file.write_text(body.system_prompt.strip(), encoding="utf-8")
    temp_file.replace(PROMPT_FILE)
    return {"ok": True}


@app.post("/api/admin/logout")
async def admin_logout(token: str = Depends(require_admin)):
    sessions.pop(token, None)
    return {"ok": True}

