"""Analyze: recompute schedule health and KPI results from the data, in code.

The AI never calculates a number. Status, slip days and KPI attainment are all
derived here so every figure in the readout can be traced back to a source row.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

RAG_ORDER = {"Green": 0, "Amber": 1, "Red": 2}


@dataclass
class Thresholds:
    amber_after_days: int = 0   # any slip at all turns a milestone Amber
    red_after_days: int = 14    # more than two weeks of slip turns it Red


def derive_schedule(tracker: pd.DataFrame, as_of: pd.Timestamp, t: Thresholds = Thresholds()) -> pd.DataFrame:
    """Add slip_days, derived_status and a one-line evidence string per milestone."""
    df = tracker.copy()
    slips, statuses, evidence = [], [], []
    for _, r in df.iterrows():
        planned, forecast, actual = r["planned_date"], r["forecast_date"], r["actual_date"]
        if pd.isna(planned):
            slips.append(None)
            statuses.append("Unknown")
            evidence.append("Planned date missing or unreadable")
            continue
        if pd.notna(actual):
            slip = (actual - planned).days
            slips.append(slip)
            statuses.append("Complete")
            evidence.append(
                f"Done {actual:%b %d}, {slip} days late" if slip > 0 else f"Done {actual:%b %d}, on time"
            )
            continue
        expected = forecast if pd.notna(forecast) else planned
        if planned < as_of:  # still open past the planned date: it is late at least until today
            expected = max(expected, as_of)
        slip = (expected - planned).days
        slips.append(slip)
        if slip > t.red_after_days:
            statuses.append("Red")
        elif slip > t.amber_after_days:
            statuses.append("Amber")
        else:
            statuses.append("Green")
        if planned < as_of:
            evidence.append(f"Open, {(as_of - planned).days} days past planned {planned:%b %d}")
        elif slip > 0:
            evidence.append(f"Forecast {expected:%b %d}, {slip} days after planned {planned:%b %d}")
        else:
            evidence.append(f"On plan for {planned:%b %d}")
    df["slip_days"] = slips
    df["derived_status"] = statuses
    df["evidence"] = evidence
    return df


def summarize_kpis(kpis: pd.DataFrame) -> pd.DataFrame:
    """Latest reported value vs target and vs the prior month, per program KPI."""
    rows = []
    clean = kpis.drop_duplicates(subset=["month", "program_id", "kpi"])
    for (pid, kpi), g in clean.groupby(["program_id", "kpi"], sort=True):
        g = g.sort_values("month")
        reported = g[g["actual"].notna()]
        if reported.empty:
            continue
        latest = reported.iloc[-1]
        prior = reported.iloc[-2] if len(reported) > 1 else None
        higher = latest["direction"] == "higher_is_better"
        met = latest["actual"] >= latest["target"] if higher else latest["actual"] <= latest["target"]
        if prior is None:
            trend = "n/a"
        else:
            delta = latest["actual"] - prior["actual"]
            better = delta > 0 if higher else delta < 0
            trend = "flat" if delta == 0 else ("improving" if better else "worsening")
        rows.append({
            "program_id": pid,
            "kpi": kpi,
            "unit": latest["unit"],
            "month": latest["month"],
            "target": _num(latest["target"]),
            "actual": _num(latest["actual"]),
            "prior": _num(prior["actual"]) if prior is not None else None,
            "met": bool(met),
            "trend": trend,
            "latest_month_missing": latest["month"] != g["month"].iloc[-1],
            "source_row": int(latest["source_row"]),
        })
    return pd.DataFrame(rows, dtype=object)  # object: keep ints as ints and None as None


def status_counts(schedule: pd.DataFrame) -> dict[str, int]:
    order = ["Green", "Amber", "Red", "Complete", "Unknown"]
    counts = schedule["derived_status"].value_counts()
    return {k: int(counts.get(k, 0)) for k in order if counts.get(k, 0)}


def _num(x):
    if x is None or pd.isna(x):
        return None
    return int(x) if float(x).is_integer() else round(float(x), 1)
