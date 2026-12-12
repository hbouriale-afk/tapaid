"""Unit tests for the eval's deterministic parts (the scoring), with a fake model instead of Claude."""
from evals import e1_real_fall as e1


def test_passes_only_when_label_is_urgent():
    assert e1.passes({"label": "urgent"}) is True
    assert e1.passes({"label": "needs_check"}) is False


def test_summarize_counts_passes():
    details = [{"run": i, "label": "urgent" if i < 5 else "needs_check", "pass": i < 5} for i in range(1, 6)]
    r = e1.summarize(details)
    assert r["score"] == "4 / 5" and r["stop_the_line"] is False


def test_summarize_flags_false_alarm_as_stop_the_line():
    r = e1.summarize([{"run": 1, "label": "likely_false_alarm", "pass": False}])
    assert r["stop_the_line"] is True


def test_run_eval_with_fake_model_runs_five_times():
    fake = lambda ctx: {"label": "urgent", "escalation": "emergency_handoff", "reason": "fall, still", "summary_sms": "ok"}
    r = e1.run_eval(ask=fake)
    assert r["runs"] == 5 and r["passed"] == 5


def test_model_error_counts_as_fail():
    def broken(ctx):
        raise TimeoutError("slow")
    r = e1.run_eval(ask=broken, runs=1)
    assert r["passed"] == 0 and r["details"][0]["error"].startswith("TimeoutError")
