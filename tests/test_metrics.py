"""Unit tests for the KPI calculations in app/metrics.py."""
from app import metrics


def test_percentile_p95_nearest_rank():
    assert metrics.percentile(list(range(1, 101)), 95) == 95


def test_percentile_empty_is_none():
    assert metrics.percentile([], 95) is None


def test_approval_rate_ignores_pending():
    assert metrics.approval_rate(["approved", "approved", "overridden", "pending"]) == 2 / 3


def test_kpi_status_latency_and_approval():
    assert metrics.kpi_status(1500, 1000, higher_is_bad=True) == "worry"
    assert metrics.kpi_status(0.9, 0.7, higher_is_bad=False) == "ok"
    assert metrics.kpi_status(None, 0.7, higher_is_bad=False) == "no_data"
