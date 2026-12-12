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
    monkeypatch.setattr(agent, "ask_claude", broken)
    d = agent.decide({"type": "fall", "activity": "still"}, [], {}, use_model=True)
    assert d["source"] == "rules" and d["label"] == "urgent" and "TimeoutError" in d["error"]


def test_build_context_keeps_only_known_fields():
    ctx = json.loads(agent.build_context({"type": "fall", "bpm": 118, "secret": "x"}, [], {"age": 78}))
    assert ctx["incident"]["bpm"] == 118 and "secret" not in ctx["incident"]
