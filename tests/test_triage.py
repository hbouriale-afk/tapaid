"""Unit tests: each test calls one function from app/triage.py and checks its result."""
from app import triage


def test_validate_event_accepts_a_good_fall():
    ev = {"device_id": "tapaid-001", "type": "fall", "bpm": 118, "spo2": 95, "battery": 82,
          "activity": "still", "lat": 33.52, "lng": -5.11}
    assert triage.validate_event(ev) == []


def test_validate_event_rejects_unknown_type_and_bad_bpm():
    errors = triage.validate_event({"device_id": "tapaid-001", "type": "explode", "bpm": 400})
    assert "unknown event type: 'explode'" in errors
    assert "bpm must be between 0 and 250" in errors


def test_validate_event_requires_lat_and_lng_together():
    assert triage.validate_event({"device_id": "x", "type": "sos", "lat": 33.5}) == ["lat and lng must be sent together"]


def test_battery_from_ip5306_maps_register_levels():
    assert [triage.battery_from_ip5306(v) for v in (0x00, 0x80, 0xC0, 0xE0, 0xF0)] == [100, 75, 50, 25, 0]


def test_accel_magnitude_g_is_one_when_still():
    assert round(triage.accel_magnitude_g(0.0, 0.0, 9.81), 3) == 1.0


def test_rule_triage_fall_lying_still_is_urgent_handoff():
    d = triage.rule_triage({"type": "fall", "activity": "still", "received_at": 100})
    assert (d["label"], d["escalation"]) == ("urgent", "emergency_handoff")


def test_rule_triage_fall_then_moving_needs_check():
    d = triage.rule_triage({"type": "fall", "activity": "moving", "received_at": 100})
    assert d["label"] == "needs_check"


def test_rule_triage_cancelled_fall_is_likely_false_alarm():
    assert triage.rule_triage({"type": "fall_cancelled"})["label"] == "likely_false_alarm"


def test_rule_triage_extreme_heart_rate_is_urgent():
    assert triage.rule_triage({"type": "hr_high", "bpm": 162})["label"] == "urgent"


def test_normalize_decision_replaces_unknown_values_with_safe_ones():
    d = triage.normalize_decision({"label": "probably fine", "escalation": "ignore", "reason": "x"})
    assert (d["label"], d["escalation"]) == ("urgent", "checkin_call")


def test_check_draft_flags_diagnosis_words():
    assert triage.check_draft("Fatima may have had a stroke at home.") == ["diagnosis word: stroke"]


def test_check_draft_flags_too_long_and_phone_numbers():
    problems = triage.check_draft("Call +212 612 345 678 now. " + "x" * 300)
    assert "contains a phone number" in problems
    assert any(p.startswith("too long") for p in problems)


def test_check_draft_passes_a_good_message():
    assert triage.check_draft("TapAid: fall at home in Ifrane at 21:40. A caregiver is calling her now.") == []


def test_sort_incidents_puts_urgent_first_then_newest():
    items = [{"id": 1, "label": "needs_check", "received_at": 30},
             {"id": 2, "label": "urgent", "received_at": 10},
             {"id": 3, "label": "urgent", "received_at": 20},
             {"id": 4, "label": "likely_false_alarm", "received_at": 40}]
    assert [i["id"] for i in triage.sort_incidents(items)] == [3, 2, 1, 4]


def test_format_alert_line_joins_the_readings():
    line = triage.format_alert_line({"type": "fall", "bpm": 118, "spo2": 95, "battery": 82})
    assert line == "Fall detected · 118 BPM · SpO2 95% · battery 82%"


def test_maps_link_is_empty_without_a_fix():
    assert triage.maps_link(None, None) == ""
    assert triage.maps_link(33.5228, -5.1106) == "https://maps.google.com/?q=33.522800,-5.110600"
