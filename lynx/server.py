"""
server.py — Multi-session Dual-Role (Student + Advisor) Bridgeon Lynx V18 (Groq Cloud) FastAPI server.
Connects live to https://juv08.aiccloud.online/ (cookie session + CSRF + JSON messaging API).
"""
from __future__ import annotations
import asyncio
import base64
import os
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from agent import Agent
from bridgeon import BridgeonAuthError, BridgeonClient, DemoBridgeonClient, SITE_URL
from voice import VoiceEngine

START_TS = time.time()
SESSION_TTL_SEC = 7200
LLM_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")

app = FastAPI(title="Bridgeon Lynx V18 (Groq Cloud)")
voice = VoiceEngine(whisper_model=os.getenv("NIHAL_WHISPER", "small"))
FRONTEND = Path(__file__).parent / "frontend.html"

SESSIONS: dict[str, dict] = {}
SESSIONS_LOCK = threading.Lock()


def _get_session(req: Request) -> tuple[str, dict]:
    sid = req.headers.get("x-session-id", "").strip()
    now = time.time()
    with SESSIONS_LOCK:
        expired = [k for k, v in SESSIONS.items() if now - v["last_seen"] > SESSION_TTL_SEC]
        for k in expired:
            SESSIONS.pop(k, None)
        sess = SESSIONS.get(sid)
        if not sess or not sess["client"].logged_in:
            raise HTTPException(401, "Session expired. Please sign in again.")
        sess["last_seen"] = now
        return sid, sess


class LoginBody(BaseModel):
    email: str
    password: str
    role: str = "student"


class AutoLoginBody(BaseModel):
    cookies: dict[str, str]
    role: str = "student"
    user_id: int | None = None
    name: str = ""
    email: str = ""


class DemoBody(BaseModel):
    role: str = "student"


class AskBody(BaseModel):
    text: str
    replyLang: str = "auto"
    kpiFilters: dict[str, Any] | None = None


class ConfirmBody(BaseModel):
    confirm: bool = True
    replyLang: str = "auto"
    custom_text: str | None = None


class QuickActionBody(BaseModel):
    action: str
    params: dict[str, Any] = {}
    replyLang: str = "auto"


async def _attach_inline_tts(res: dict) -> dict:
    msg = (res.get("message") or "").strip()
    if not msg:
        return res
    try:
        lang = "ml" if res.get("reply_language") == "ml" else "en"
        data, mtype = await asyncio.wait_for(voice.synthesize_async(msg, lang=lang), timeout=4.5)
        if data and len(data) > 100:
            res["audio_b64"] = base64.b64encode(data).decode("ascii")
            res["audio_mime"] = mtype
    except Exception:
        pass
    return res


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "name": "Bridgeon Lynx V18 (Groq Cloud)",
        "site": SITE_URL,
        "roles": ["student", "advisor", "admin"],
        "model": LLM_MODEL,
        "uptime_s": int(time.time() - START_TS),
        "active_sessions": len(SESSIONS),
    }


def _norm_role(r: str | None) -> str:
    val = (r or "").strip().lower()
    return val if val in {"student", "advisor", "admin"} else "student"


@app.post("/api/login")
def login(body: LoginBody):
    role = _norm_role(body.role)
    cli = BridgeonClient()
    try:
        info = cli.login(body.email, body.password, role=role)
    except BridgeonAuthError as e:
        raise HTTPException(401, str(e) or f"Wrong email or password for {role} portal")
    except Exception as e:
        raise HTTPException(502, f"Could not reach {SITE_URL}: {str(e)[:120]}")
    sid = secrets.token_urlsafe(24)
    ag = Agent(cli, model=LLM_MODEL)
    with SESSIONS_LOCK:
        SESSIONS[sid] = {"client": cli, "agent": ag, "role": role, "last_seen": time.time(), "demo": False}
    return {"ok": True, "session_id": sid, "name": info.get("name") or "User", "role": role, "demo": False}


@app.post("/api/auto_login")
def auto_login(body: AutoLoginBody, req: Request):
    expected = os.getenv("LYNX_INTERNAL_SECRET", "change-this-internal-secret")
    if req.headers.get("x-lynx-internal-secret", "") != expected:
        raise HTTPException(403, "Forbidden")
    role = _norm_role(body.role)
    cli = BridgeonClient()
    try:
        info = cli.login_with_cookies(
            cookies=body.cookies,
            role=role,
            user_id=body.user_id,
            name=body.name,
            email=body.email,
        )
    except BridgeonAuthError as e:
        raise HTTPException(401, str(e) or "Bridgeon session expired.")
    except Exception as e:
        raise HTTPException(502, f"Could not reach {SITE_URL}: {str(e)[:120]}")
    sid = secrets.token_urlsafe(24)
    ag = Agent(cli, model=LLM_MODEL)
    with SESSIONS_LOCK:
        SESSIONS[sid] = {"client": cli, "agent": ag, "role": role, "last_seen": time.time(), "demo": False}
    return {"ok": True, "session_id": sid, "name": info.get("name") or "User", "role": role, "demo": False}


@app.post("/api/demo")
def demo(body: DemoBody):
    role = _norm_role(body.role)
    cli = DemoBridgeonClient(role=role)
    sid = secrets.token_urlsafe(24)
    ag = Agent(cli, model=LLM_MODEL)
    with SESSIONS_LOCK:
        SESSIONS[sid] = {"client": cli, "agent": ag, "role": role, "last_seen": time.time(), "demo": True}
    return {"ok": True, "session_id": sid, "name": cli.user_name, "role": role, "demo": True}


@app.post("/api/logout")
def logout(req: Request):
    sid = req.headers.get("x-session-id", "").strip()
    with SESSIONS_LOCK:
        sess = SESSIONS.pop(sid, None)
    if sess:
        sess["client"].logout()
        sess["agent"].reset()
    return {"ok": True}


@app.post("/api/clear")
def clear_memory(req: Request):
    _, sess = _get_session(req)
    sess["agent"].reset()
    return {"ok": True}


@app.get("/api/profile")
def profile(req: Request):
    _, sess = _get_session(req)
    cli: BridgeonClient = sess["client"]
    try:
        p = cli.profile()
        if cli.role == "admin":
            from kpi_engine import get_kpi_store
            s = get_kpi_store().kpi_summary()
            p.update({
                "cas_pct": s["cas_pct"],
                "total_advisors": s["total_advisors"],
                "total_interns": s["total_interns"],
                "at_risk_interns": s["at_risk_interns"],
            })
        elif cli.role == "advisor":
            d = cli.advisor_dashboard()
            p["pending_leaves"] = d.get("pending_leaves", 0)
            p["tasks_to_review"] = d.get("tasks_to_review", 0)
        else:
            d = cli.dashboard()
            p["attendance_pct"] = d.get("attendance_pct")
            p["review_avg"] = d.get("review_avg")
            p["course_pct"] = d.get("course_pct")
        return p
    except BridgeonAuthError:
        raise HTTPException(401, "Session expired")
    except Exception as e:
        raise HTTPException(502, str(e)[:120])


@app.post("/api/ask")
async def ask(body: AskBody, req: Request):
    _, sess = _get_session(req)
    text = (body.text or "").strip()[:1000]
    if not text:
        raise HTTPException(400, "Empty message")
    try:
        if body.kpiFilters is not None and hasattr(sess["agent"], "set_kpi_filters"):
            sess["agent"].set_kpi_filters(body.kpiFilters)
        res = await asyncio.to_thread(sess["agent"].process, text, body.replyLang or "auto")
        return await _attach_inline_tts(res)
    except BridgeonAuthError:
        raise HTTPException(401, "Bridgeon session expired. Please sign in again.")
    except Exception as e:
        raise HTTPException(500, str(e)[:200])


@app.post("/api/confirm")
async def confirm_action(body: ConfirmBody, req: Request):
    _, sess = _get_session(req)
    lang = "ml" if body.replyLang == "ml" else "en"
    try:
        res = await asyncio.to_thread(sess["agent"].execute_pending_action, bool(body.confirm), lang, body.custom_text)
        return await _attach_inline_tts(res)
    except BridgeonAuthError:
        raise HTTPException(401, "Bridgeon session expired.")
    except Exception as e:
        raise HTTPException(500, str(e)[:200])


@app.post("/api/quick_action")
async def quick_action(body: QuickActionBody, req: Request):
    _, sess = _get_session(req)
    lang = "ml" if body.replyLang == "ml" else "en"
    try:
        res = await asyncio.to_thread(sess["agent"].quick_action, body.action, body.params or {}, lang)
        return await _attach_inline_tts(res)
    except BridgeonAuthError:
        raise HTTPException(401, "Bridgeon session expired.")
    except Exception as e:
        raise HTTPException(500, str(e)[:200])


@app.post("/api/stt")
async def stt(req: Request, file: UploadFile = File(...), lang: str = Form("auto")):
    _, sess = _get_session(req)
    data = await file.read()
    if not data or len(data) < 300:
        return {"text": "", "language": "en"}
    fname = (file.filename or "").lower()
    suffix = ".wav" if fname.endswith(".wav") else (".mp4" if fname.endswith(".mp4") else ".webm")
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            f.write(data)
            tmp_path = f.name
        roster_names = await asyncio.to_thread(sess["agent"].get_roster_names)
        return await asyncio.to_thread(voice.transcribe, tmp_path, lang or "auto", roster_names)
    except Exception as e:
        raise HTTPException(500, f"STT failed: {str(e)[:150]}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass


@app.get("/api/tts")
async def tts(req: Request, text: str, lang: str = "en"):
    _get_session(req)
    if not (text or "").strip():
        raise HTTPException(400, "Empty text")
    try:
        data, mtype = await voice.synthesize_async(text.strip(), lang="ml" if lang == "ml" else "en")
        return Response(content=data, media_type=mtype, headers={"Cache-Control": "private, max-age=3600"})
    except Exception as e:
        raise HTTPException(502, f"TTS failed: {str(e)[:150]}")


@app.get("/")
def index():
    return FileResponse(FRONTEND, media_type="text/html; charset=utf-8")


@app.get("/manifest.webmanifest")
def pwa_manifest():
    manifest = {
        "name": "Bridgeon Lynx AI",
        "short_name": "Lynx AI",
        "description": "Bridgeon Student & Advisor AI Assistant",
        "start_url": "/lynx/",
        "scope": "/lynx/",
        "display": "standalone",
        "background_color": "#e9f0fa",
        "theme_color": "#1d5be0",
        "icons": [
            {
                "src": "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 192 192'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0%25' stop-color='%231d5be0'/%3E%3Cstop offset='100%25' stop-color='%235d53c5'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='192' height='192' rx='44' fill='url(%23g)'/%3E%3Cpath d='M96 38l14 34 34 14-34 14-14 34-14-34-34-14 34-14z' fill='%23fff'/%3E%3C/svg%3E",
                "sizes": "192x192",
                "type": "image/svg+xml",
                "purpose": "any maskable",
            }
        ],
    }
    import json as _json
    return Response(content=_json.dumps(manifest), media_type="application/manifest+json")


@app.get("/sw.js")
def pwa_sw():
    sw = "self.addEventListener('install',()=>self.skipWaiting());self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));"
    return Response(content=sw, media_type="application/javascript")


@app.get("/api/warm")
def warm():
    def _work():
        try:
            a = Agent(DemoBridgeonClient("student"), model=LLM_MODEL)
            a._chat([{"role": "user", "content": "Say OK."}], tools=False, max_tokens=8, timeout=60)
        except Exception:
            pass
        try:
            voice.warmup()
        except Exception:
            pass
    threading.Thread(target=_work, daemon=True).start()
    return {"ok": True, "warming": True}
