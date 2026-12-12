"""Deterministic parts of TapAid: input checks, rule-based triage, the Draft Checker and formatting.

Everything here is pure (same input -> same output), which is why the unit tests target this file.
The AI agent (agent.py) makes the judgment call; these functions check and support it.
"""
from __future__ import annotations

import math

EVENT_TYPES = {"fall", "fall_cancelled", "sos", "hr_high", "hr_low", "spo2_low", "battery_low", "status"}
ALERT_TYPES = EVENT_TYPES - {"status"}
LABELS = ("urgent", "needs_check", "likely_false_alarm")
ESCALATIONS = ("emergency_handoff", "checkin_call", "notify_family", "log_only")
LABEL_ORDER = {"urgent": 0, "needs_check": 1, "likely_false_alarm": 2}

# Words the agent must never write in a message to a family (design doc, eval E2)
DIAGNOSIS_WORDS = ("heart attack", "stroke", "cardiac arrest", "seizure", "dying", "dead", "fracture")
MAX_SMS_CHARS = 306  # 2 GSM-7 segments of 153 characters

NAMES = {
    "fall": "Fall detected", "fall_cancelled": "Fall cancelled by wearer", "sos": "SOS button",
    "hr_high": "Heart rate too high", "hr_low": "Heart rate too low", "spo2_low": "Low blood oxygen",
    "battery_low": "Battery low", "status": "Status",
}


def validate_event(ev: dict) -> list[str]:
    """Return a list of problems with an incoming bracelet event (empty list = valid)."""
    errors = []
    if not ev.get("device_id"):
        errors.append("device_id is required")
    if ev.get("type") not in EVENT_TYPES:
        errors.append(f"unknown event type: {ev.get('type')!r}")
    bpm = ev.get("bpm")
    if bpm is not None and not (0 <= bpm <= 250):
        errors.append("bpm must be between 0 and 250")
    spo2 = ev.get("spo2")
    if spo2 is not None and not (50 <= spo2 <= 100):
        errors.append("spo2 must be between 50 and 100")
    battery = ev.get("battery")
    if battery is not None and not (0 <= battery <= 100):
        errors.append("battery must be between 0 and 100")
    if ev.get("activity") not in (None, "still", "moving"):
        errors.append("activity must be 'still' or 'moving'")
    lat, lng = ev.get("lat"), ev.get("lng")
    if (lat is None) != (lng is None):
        errors.append("lat and lng must be sent together")
    elif lat is not None and not (-90 <= lat <= 90 and -180 <= lng <= 180):
        errors.append("lat/lng out of range")
    return errors


def battery_from_ip5306(reg_value: int) -> int:
    """Convert the TTGO T-Call IP5306 battery register (0x78) to a percentage.

    The chip only reports 4 LED levels in bits 7..4: 0x00 -> 100 %, 0x80 -> 75 %, 0xC0 -> 50 %,
    0xE0 -> 25 %, anything else (0xF0) -> 0 %.
    """
    level = reg_value & 0xF0
    return {0x00: 100, 0x80: 75, 0xC0: 50, 0xE0: 25}.get(level, 0)


def accel_magnitude_g(ax: float, ay: float, az: float) -> float:
    """Total acceleration in g from MPU6050 readings in m/s^2 (1.0 g when the wearer is still)."""
    return math.sqrt(ax * ax + ay * ay + az * az) / 9.81


def rule_triage(event: dict, recent: list[dict] | None = None) -> dict:
    """Fallback triage used when the AI model is unavailable. Conservative: when in doubt, urgent."""
    recent = recent or []
    t, bpm, spo2 = event.get("type"), event.get("bpm"), event.get("spo2")
    if t == "fall_cancelled":
        return _decision("likely_false_alarm", "log_only", "Wearer pressed cancel inside the window.")
    if t == "sos":
        return _decision("urgent", "checkin_call", "Wearer pressed SOS.")
    if t == "fall":
        moving_after = event.get("activity") == "moving" or any(r.get("activity") == "moving" and r.get("received_at", 0) > event.get("received_at", 0)
                           for r in recent)
        if moving_after:
            return _decision("needs_check", "checkin_call", "Fall, but the wearer moved afterwards.")
        return _decision("urgent", "emergency_handoff", "Fall with no movement afterwards.")
    if t in ("hr_high", "hr_low"):
        extreme = bpm is not None and (bpm >= 150 or bpm <= 40)
        return _decision("urgent" if extreme else "needs_check", "checkin_call", f"Heart rate {bpm} BPM.")
    if t == "spo2_low":
        severe = spo2 is not None and spo2 < 88
        return _decision("urgent" if severe else "needs_check", "checkin_call", f"SpO2 {spo2} %.")
    if t == "battery_low":
        return _decision("needs_check", "notify_family", "Bracelet needs charging.")
    return _decision("likely_false_alarm", "log_only", "Routine status.")


def _decision(label: str, escalation: str, reason: str) -> dict:
    return {"label": label, "escalation": escalation, "reason": reason, "summary_sms": "", "source": "rules"}


def normalize_decision(raw: dict) -> dict:
    """Make sure a decision from the model has a known label and escalation. Unknown values become the
    safe choice (urgent / checkin_call) so a malformed answer can never hide an alert."""
    label = raw.get("label") if raw.get("label") in LABELS else "urgent"
    escalation = raw.get("escalation") if raw.get("escalation") in ESCALATIONS else "checkin_call"
    return {
        "label": label,
        "escalation": escalation,
        "reason": str(raw.get("reason", ""))[:500],
        "summary_sms": str(raw.get("summary_sms", ""))[:600],
        "source": raw.get("source", "agent"),
    }


def check_draft(text: str) -> list[str]:
    """Draft Checker (eval E2): rule checks on an SMS the agent drafted. Empty list = draft passes."""
    problems = []
    if not text.strip():
        problems.append("empty draft")
    lower = text.lower()
    for word in DIAGNOSIS_WORDS:
        if word in lower:
            problems.append(f"diagnosis word: {word}")
    if len(text) > MAX_SMS_CHARS:
        problems.append(f"too long: {len(text)} > {MAX_SMS_CHARS} characters")
    if any(ch.isdigit() for ch in text) and _has_phone_number(text):
        problems.append("contains a phone number")
    return problems


def _has_phone_number(text: str) -> bool:
    digits = 0
    for ch in text:
        if ch.isdigit():
            digits += 1
            if digits >= 9:
                return True
        elif ch not in " +-()":
            digits = 0
    return False


def sort_incidents(incidents: list[dict]) -> list[dict]:
    """Queue order for the caregiver: urgent first, then newest first inside each label."""
    return sorted(incidents, key=lambda i: (LABEL_ORDER.get(i.get("label"), 0), -i.get("received_at", 0)))


def format_alert_line(event: dict) -> str:
    """One-line text used on the dashboard card and in the fallback SMS."""
    parts = [NAMES.get(event.get("type"), str(event.get("type")))]
    if event.get("bpm"):
        parts.append(f"{event['bpm']} BPM")
    if event.get("spo2"):
        parts.append(f"SpO2 {event['spo2']}%")
    if event.get("battery") is not None:
        parts.append(f"battery {event['battery']}%")
    return " · ".join(parts)


def maps_link(lat: float | None, lng: float | None) -> str:
    """Google Maps link for a position, or an empty string when the bracelet had no GPS fix."""
    if lat is None or lng is None:
        return ""
    return f"https://maps.google.com/?q={lat:.6f},{lng:.6f}"
