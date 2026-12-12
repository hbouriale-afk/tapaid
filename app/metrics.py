"""The two KPIs on the monitoring board. Pure functions so they are unit-tested."""
from __future__ import annotations

# KPI 1 (technical): p95 time for the server to accept a bracelet alert. Worry above this:
LATENCY_WORRY_MS = 1000
# KPI 2 (agent): share of agent triage labels the caregiver approved without changing. Worry below this:
APPROVAL_WORRY = 0.70


def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank percentile (p in 0..100). None when there is no data."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, -(-len(ordered) * p // 100))  # ceil(n * p / 100), at least 1
    return ordered[int(rank) - 1]


def approval_rate(verdicts: list[str]) -> float | None:
    """Approve-without-edit rate: approved / (approved + overridden). Pending verdicts are not counted."""
    decided = [v for v in verdicts if v in ("approved", "overridden")]
    if not decided:
        return None
    return sum(v == "approved" for v in decided) / len(decided)


def kpi_status(value: float | None, worry: float, higher_is_bad: bool) -> str:
    """'ok', 'worry' or 'no_data' for a KPI tile."""
    if value is None:
        return "no_data"
    bad = value > worry if higher_is_bad else value < worry
    return "worry" if bad else "ok"
