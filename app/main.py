"""TapAid Core (course version): receives bracelet alerts, runs the triage agent, serves the caregiver
dashboard and the monitoring board.

Run locally:  see README.md ("Run it locally").
Configuration comes only from environment variables (pipeline / host secrets), never from the code:
  DEVICE_KEYS     "device_id:key,device_id:key"   keys the bracelets send in X-Device-Key
  DEMO_USER       caregiver login name
  DEMO_PASSWORD   caregiver login password
  SECRET_KEY      signs the login cookie
  GEMINI_API_KEY     optional; the agent uses Gemini (or ANTHROPIC_API_KEY for Claude); without one the rules decide
  TAPAID_DB       SQLite file (default tapaid.db)
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from pathlib import Path

from fastapi import BackgroundTasks, Cookie, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import agent, metrics, triage

STATIC = Path(__file__).parent / "static"
APP_VERSION = os.environ.get("RENDER_GIT_COMMIT", "dev")[:7]

WEARERS = {  # pseudonymised demo profiles; real ones live in the wearer database
    "tapaid-001": {"pseudonym": "Wearer A", "age": 78, "language": "French", "lives_alone": True,
                   "known_conditions": "high blood pressure", "home_city": "Ifrane"},
    "tapaid-demo": {"pseudonym": "Demo wearer", "age": 81, "language": "French", "lives_alone": True,
                    "known_conditions": "none recorded", "home_city": "Ifrane"},
}

SCENARIOS = {  # sample inputs for testers without a bracelet
    "real_fall": {"type": "fall", "bpm": 118, "spo2": 95, "battery": 82, "activity": "still", "lat": 33.5228, "lng": -5.1106},
    "fall_got_up": {"type": "fall", "bpm": 92, "spo2": 98, "battery": 80, "activity": "moving", "lat": 33.5228, "lng": -5.1106},
    "fall_cancelled": {"type": "fall_cancelled", "bpm": 84, "spo2": 98, "battery": 80, "activity": "moving"},
    "sos": {"type": "sos", "bpm": 101, "spo2": 96, "battery": 64, "activity": "still", "lat": 33.5331, "lng": -5.1074},
    "hr_high": {"type": "hr_high", "bpm": 156, "spo2": 94, "battery": 71, "activity": "still"},
    "spo2_low": {"type": "spo2_low", "bpm": 88, "spo2": 86, "battery": 70, "activity": "still"},
    "battery_low": {"type": "battery_low", "bpm": 76, "spo2": 98, "battery": 25, "activity": "moving"},
}

app = FastAPI(title="TapAid")


def device_keys() -> dict[str, str]:
    raw = os.environ.get("DEVICE_KEYS", "")
    return dict(p.split(":", 1) for p in raw.split(",") if ":" in p)


def db() -> sqlite3.Connection:
    con = sqlite3.connect(os.environ.get("TAPAID_DB", "tapaid.db"))
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT, type TEXT,
        bpm INTEGER, spo2 INTEGER, battery INTEGER, activity TEXT, lat REAL, lng REAL, received_at REAL);
    CREATE TABLE IF NOT EXISTS incidents (id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER,
        device_id TEXT, label TEXT, escalation TEXT, reason TEXT, summary_sms TEXT, source TEXT, model TEXT,
        prompt_version TEXT, error TEXT, duration_ms INTEGER, verdict TEXT DEFAULT 'pending',
        final_label TEXT, decided_at REAL, created_at REAL);
    CREATE TABLE IF NOT EXISTS ingest_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ms REAL, status INTEGER, at REAL);
    CREATE TABLE IF NOT EXISTS eval_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, result TEXT, at REAL);
    """)
    return con


# ---------- login (one demo caregiver account, credentials from environment) ----------
def _sign(user: str) -> str:
    key = os.environ.get("SECRET_KEY", "")
    return user + "." + hmac.new(key.encode(), user.encode(), hashlib.sha256).hexdigest()


def current_user(session: str | None) -> str | None:
    if not session or "." not in session or not os.environ.get("SECRET_KEY"):
        return None
    user = session.rsplit(".", 1)[0]
    return user if hmac.compare_digest(session, _sign(user)) else None


def require_user(session: str | None, authorization: str | None = None) -> str:
    """Web dashboard sends a cookie; the mobile app sends 'Authorization: Bearer <token>'."""
    if authorization and authorization.startswith("Bearer "):
        session = authorization[7:]
    user = current_user(session)
    if not user:
        raise HTTPException(status_code=401, detail="please log in")
    return user


class Login(BaseModel):
    username: str
    password: str


@app.post("/login")
def login(body: Login, response: Response):
    user, pw = os.environ.get("DEMO_USER", ""), os.environ.get("DEMO_PASSWORD", "")
    ok = bool(user and pw) and secrets.compare_digest(body.username, user) and secrets.compare_digest(body.password, pw)
    if not ok:
        raise HTTPException(status_code=401, detail="wrong username or password")
    token = _sign(user)
    response.set_cookie("session", token, httponly=True, samesite="lax", max_age=7 * 86400)
    return {"ok": True, "token": token, "user": user}


@app.post("/logout")
def logout(response: Response):
    response.delete_cookie("session")
    return {"ok": True}


@app.get("/api/me")
def me(session: str | None = Cookie(default=None)):
    return {"user": current_user(session)}


# ---------- bracelet ingest ----------
class Event(BaseModel):
    device_id: str
    type: str
    bpm: int | None = None
    spo2: int | None = None
    battery: int | None = None
    activity: str | None = None
    lat: float | None = None
    lng: float | None = None


def store_event(ev: dict, background: BackgroundTasks) -> dict:
    ev = {**ev, "received_at": time.time()}
    with db() as con:
        cur = con.execute(
            "INSERT INTO events (device_id,type,bpm,spo2,battery,activity,lat,lng,received_at) VALUES (?,?,?,?,?,?,?,?,?)",
            tuple(ev.get(k) for k in ("device_id", "type", "bpm", "spo2", "battery", "activity", "lat", "lng", "received_at")))
        ev["id"] = cur.lastrowid
    if ev["type"] in triage.ALERT_TYPES:
        background.add_task(run_triage, ev)
    return ev


def run_triage(ev: dict) -> None:
    with db() as con:
        recent = [dict(r) for r in con.execute(
            "SELECT * FROM events WHERE device_id=? AND id<>? AND received_at>? ORDER BY id",
            (ev["device_id"], ev["id"], ev["received_at"] - 900)).fetchall()]
    d = agent.decide(ev, recent, WEARERS.get(ev["device_id"], {}))
    with db() as con:
        con.execute(
            "INSERT INTO incidents (event_id,device_id,label,escalation,reason,summary_sms,source,model,prompt_version,"
            "error,duration_ms,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (ev["id"], ev["device_id"], d["label"], d["escalation"], d["reason"], d["summary_sms"], d["source"],
             d["model"], d["prompt_version"], d["error"], d["duration_ms"], time.time()))


@app.post("/v1/events")
def receive_event(ev: Event, background: BackgroundTasks, x_device_key: str = Header(default="")):
    t0 = time.perf_counter()
    status = 200
    try:
        key = device_keys().get(ev.device_id)
        if not key or not hmac.compare_digest(key, x_device_key):
            status = 401
            raise HTTPException(status_code=401, detail="unknown device or wrong key")
        problems = triage.validate_event(ev.model_dump())
        if problems:
            status = 422
            raise HTTPException(status_code=422, detail=problems)
        saved = store_event(ev.model_dump(), background)
        return {"ok": True, "event_id": saved["id"]}
    except HTTPException:
        raise
    except Exception:
        status = 500
        raise
    finally:
        with db() as con:
            con.execute("INSERT INTO ingest_log (ms,status,at) VALUES (?,?,?)",
                        ((time.perf_counter() - t0) * 1000, status, time.time()))


class Simulate(BaseModel):
    scenario: str


@app.post("/api/simulate")
def simulate(body: Simulate, request: Request, background: BackgroundTasks, session: str | None = Cookie(default=None),
             authorization: str | None = Header(default=None)):
    """Logged-in testers can fire a sample bracelet alert without hardware."""
    require_user(session, authorization)
    if body.scenario not in SCENARIOS:
        raise HTTPException(status_code=422, detail=f"scenario must be one of {sorted(SCENARIOS)}")
    t0 = time.perf_counter()
    saved = store_event({"device_id": "tapaid-demo", **SCENARIOS[body.scenario]}, background)
    with db() as con:
        con.execute("INSERT INTO ingest_log (ms,status,at) VALUES (?,?,?)", ((time.perf_counter() - t0) * 1000, 200, time.time()))
    return {"ok": True, "event_id": saved["id"]}


# ---------- caregiver dashboard API ----------
@app.get("/api/incidents")
def list_incidents(session: str | None = Cookie(default=None), authorization: str | None = Header(default=None)):
    require_user(session, authorization)
    with db() as con:
        rows = con.execute(
            "SELECT i.*, e.type, e.bpm, e.spo2, e.battery, e.activity, e.lat, e.lng, e.received_at "
            "FROM incidents i JOIN events e ON e.id = i.event_id ORDER BY i.id DESC LIMIT 100").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["title"] = triage.NAMES.get(d["type"], d["type"])
        d["line"] = triage.format_alert_line(d)
        d["map"] = triage.maps_link(d["lat"], d["lng"])
        out.append(d)
    pending = triage.sort_incidents([d for d in out if d["verdict"] == "pending"])
    done = [d for d in out if d["verdict"] != "pending"]
    return {"pending": pending, "done": done}


class Verdict(BaseModel):
    verdict: str              # "approved" or "overridden"
    label: str | None = None  # the caregiver's label when overriding


@app.post("/api/incidents/{incident_id}/verdict")
def set_verdict(incident_id: int, body: Verdict, session: str | None = Cookie(default=None),
                authorization: str | None = Header(default=None)):
    require_user(session, authorization)
    if body.verdict not in ("approved", "overridden"):
        raise HTTPException(status_code=422, detail="verdict must be approved or overridden")
    with db() as con:
        row = con.execute("SELECT label FROM incidents WHERE id=?", (incident_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="no such incident")
        final = row["label"] if body.verdict == "approved" else body.label
        if final not in triage.LABELS:
            raise HTTPException(status_code=422, detail="override needs a label")
        verdict = "approved" if final == row["label"] else "overridden"
        con.execute("UPDATE incidents SET verdict=?, final_label=?, decided_at=? WHERE id=?",
                    (verdict, final, time.time(), incident_id))
    return {"ok": True, "verdict": verdict, "final_label": final}


# ---------- monitoring board (public, read-only, no personal data) ----------
@app.get("/api/kpis")
def kpis(hours: int = 24, days: int = 7):
    now = time.time()
    with db() as con:
        ms = [r[0] for r in con.execute("SELECT ms FROM ingest_log WHERE at>? AND status=200", (now - hours * 3600,))]
        verdicts = [r[0] for r in con.execute("SELECT verdict FROM incidents WHERE created_at>?", (now - days * 86400,))]
    p95 = metrics.percentile(ms, 95)
    rate = metrics.approval_rate(verdicts)
    return {
        "version": APP_VERSION,
        "generated_at": now,
        "technical": {
            "name": "Alert ingest time (p95)",
            "value_ms": None if p95 is None else round(p95, 1),
            "samples": len(ms), "window": f"last {hours} h",
            "measures": "How long the server takes to accept a bracelet alert (95% of alerts are faster).",
            "worry": f"Above {metrics.LATENCY_WORRY_MS} ms: on 2G the bracelet could time out and retry.",
            "status": metrics.kpi_status(p95, metrics.LATENCY_WORRY_MS, higher_is_bad=True),
        },
        "agent": {
            "name": "Caregiver approval of agent triage",
            "value": None if rate is None else round(rate, 3),
            "decided": sum(v in ("approved", "overridden") for v in verdicts),
            "pending": verdicts.count("pending"), "window": f"last {days} days",
            "measures": "Share of the agent's triage labels caregivers accept without changing them.",
            "worry": f"Below {int(metrics.APPROVAL_WORRY * 100)}%: the agent's judgment is off; review the prompt.",
            "status": metrics.kpi_status(rate, metrics.APPROVAL_WORRY, higher_is_bad=False),
        },
    }


# ---------- eval E1 (5 runs): public result page, signed-in caregiver can re-run it ----------
EVAL_FILE = Path(__file__).resolve().parent.parent / "evals" / "results" / "e1_latest.json"
_eval_state = {"running": False}


def latest_eval() -> dict | None:
    """Newest run made on this server, else the result committed to the repo (evals/results/e1_latest.json)."""
    with db() as con:
        row = con.execute("SELECT result FROM eval_runs ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        return {**json.loads(row[0]), "where": "run on the hosted server"}
    if EVAL_FILE.exists():
        return {**json.loads(EVAL_FILE.read_text()), "where": "run locally, committed to the repo"}
    return None


def _run_eval_job() -> None:
    from evals import e1_real_fall
    try:
        result = e1_real_fall.run_eval()
        with db() as con:
            con.execute("INSERT INTO eval_runs (result, at) VALUES (?, ?)", (json.dumps(result), time.time()))
    finally:
        _eval_state["running"] = False


@app.get("/api/eval")
def get_eval():
    return {"running": _eval_state["running"], "model_available": agent.provider() is not None,
            "result": latest_eval()}


@app.post("/api/eval/run")
def run_eval_now(background: BackgroundTasks, session: str | None = Cookie(default=None),
                 authorization: str | None = Header(default=None)):
    require_user(session, authorization)
    if agent.provider() is None:
        raise HTTPException(status_code=503, detail="no GEMINI_API_KEY or ANTHROPIC_API_KEY on the server")
    if _eval_state["running"]:
        return {"started": False, "running": True}
    _eval_state["running"] = True
    background.add_task(_run_eval_job)
    return {"started": True, "running": True}


@app.get("/eval")
def eval_page():
    return FileResponse(STATIC / "eval.html")


@app.get("/healthz")
def healthz():
    with db() as con:
        con.execute("SELECT 1")
    with db() as con:
        row = con.execute("SELECT error, created_at FROM incidents WHERE error IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    return {"ok": True, "version": APP_VERSION, "agent_model": agent.model_name() or "none (rules only)",
            "last_agent_error": row[0] if row else None}


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/monitor")
def monitor():
    return FileResponse(STATIC / "monitor.html")
