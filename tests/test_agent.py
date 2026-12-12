"""Unit tests for the deterministic parts of app/agent.py (no API calls)."""
import json

from app import agent


def test_decide_without_model_uses_rules_and_template_sms():
    d = agent.decide({"type": "sos", "bpm": 101, "battery": 64}, [], {}, use_model=False)
    assert (d["source"], d["label"]) == ("rules", "urgent")
    assert d["summary_sms"] == "TapAid: SOS button · 101 BPM · battery 64%. A caregiver is following up."


def test_decide_falls_back_to_rules_when_the_model_fails(monkeypatch):
    def broken(_):
        raise TimeoutError("model too slow")
    monkeypatch.setattr(agent, "ask_model", broken)
    d = agent.decide({"type": "fall", "activity": "still"}, [], {}, use_model=True)
    assert d["source"] == "rules" and d["label"] == "urgent" and "TimeoutError" in d["error"]


def test_build_context_keeps_only_known_fields():
    ctx = json.loads(agent.build_context({"type": "fall", "bpm": 118, "secret": "x"}, [], {"age": 78}))
    assert ctx["incident"]["bpm"] == 118 and "secret" not in ctx["incident"]


def test_provider_prefers_gemini_key(monkeypatch):
    from app import agent
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "y")
    assert agent.provider() == "gemini"


def test_provider_is_none_without_keys(monkeypatch):
    from app import agent
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert agent.provider() is None


def test_gemini_switches_model_when_busy(monkeypatch):
    import io, urllib.error
    from app import agent
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setattr(agent.time, "sleep", lambda s: None)
    calls = []

    def fake(model, body):
        calls.append(model)
        if len(calls) == 1:
            raise urllib.error.HTTPError("u", 503, "busy", {}, io.BytesIO(b"overloaded"))
        return {"candidates": [{"content": {"parts": [{"text": json.dumps({"label": "urgent"})}]}}]}
    monkeypatch.setattr(agent, "_gemini_call", fake)
    assert agent.ask_gemini("{}")["label"] == "urgent" and calls[1] != calls[0]
