"""QA: find problems in the data before anything is written for executives.

Each finding names the program, the exact source row and a suggested fix, so a
reviewer can clear it in seconds. High-severity findings block the final
readout until a person acknowledges them.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

from .analyze import RAG_ORDER
from .ingest import TRACKER_DATE_COLS, NoteItem

SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}


@dataclass
class Finding:
    id: str
    severity: str  # High | Medium | Low
    check: str
    program_id: str
    detail: str
    source: str
    suggested_fix: str

    def to_dict(self) -> dict:
        return asdict(self)


def run_checks(schedule: pd.DataFrame, kpis: pd.DataFrame, notes: list[NoteItem]) -> list[Finding]:
    found: list[tuple[str, str, str, str, str, str]] = []

    def add(sev, check, pid, detail, source, fix):
        found.append((sev, check, pid, detail, source, fix))

    # 1. Duplicate rows
    dup = schedule.duplicated(subset=[c for c in schedule.columns if c != "source_row"], keep="first")
    for _, r in schedule[dup].iterrows():
        add("Low", "Duplicate row", r["program_id"], "Exact duplicate of an earlier tracker row",
            f"program_tracker.csv row {r['source_row']}", "Dropped automatically; remove from the source tracker")
    kdup = kpis.duplicated(subset=["month", "program_id", "kpi"], keep="first")
    for _, r in kpis[kdup].iterrows():
        add("Low", "Duplicate row", r["program_id"], f"{r['kpi']} for {r['month']} appears twice",
            f"kpi_monthly.csv row {r['source_row']}", "Dropped automatically; remove from the KPI file")

    unique = schedule[~dup]
    for _, r in unique.iterrows():
        pid, row = r["program_id"], f"program_tracker.csv row {r['source_row']}"

        # 2. Missing owner
        if not r["owner"]:
            add("High", "Missing owner", pid, f"'{r['program']}' has no named owner", row,
                "Name an accountable owner before the review")

        # 3. Unreadable dates / statuses
        for col in TRACKER_DATE_COLS:
            if r[f"{col}_raw"] and pd.isna(r[col]):
                add("Medium", "Unreadable date", pid, f"{col} = '{r[f'{col}_raw']}' could not be parsed", row,
                    "Use YYYY-MM-DD")
        if r["reported_status_raw"] and pd.isna(r["reported_status"]):
            add("Medium", "Unknown status", pid, f"Status '{r['reported_status_raw']}' is not Green/Amber/Red",
                row, "Use Green, Amber or Red")

        # 4. Reported status rosier than the dates say
        reported, derived = r["reported_status"], r["derived_status"]
        if derived in RAG_ORDER and reported in RAG_ORDER and RAG_ORDER[derived] > RAG_ORDER[reported]:
            gap = RAG_ORDER[derived] - RAG_ORDER[reported]
            add("High" if gap >= 2 else "Medium", "Status mismatch", pid,
                f"Reported {reported}, but dates say {derived} ({r['evidence']})", row,
                f"Confirm with the owner and report {derived}, or update the forecast date")
        if derived == "Complete" and (r["slip_days"] or 0) > 0 and reported == "Green":
            add("Medium", "Late completion reported Green", pid,
                f"Milestone finished {int(r['slip_days'])} days late but stayed Green", row,
                "Note the slip and its cause in the readout")

    # 5. Missing KPI values
    for _, r in kpis[~kdup].iterrows():
        if pd.isna(r["actual"]) and not r["actual_raw"]:
            add("Medium", "Missing KPI value", r["program_id"], f"{r['kpi']} has no actual for {r['month']}",
                f"kpi_monthly.csv row {r['source_row']}", "Get the value from the owner, or show the prior month")

    # 6. Notes contradict the tracker
    status_by_pid = dict(zip(unique["program_id"], unique["reported_status"]))
    flagged = set()
    for item in notes:
        if item.kind == "blocker" and item.program_id and status_by_pid.get(item.program_id) == "Green":
            key = (item.program_id, item.source)
            if key not in flagged:
                flagged.add(key)
                add("Medium", "Notes contradict tracker", item.program_id,
                    f"Blocker logged in notes while tracker says Green: \"{item.text}\"", item.source,
                    "Check whether the blocker is resolved; if not, downgrade status")

    found.sort(key=lambda f: (SEVERITY_ORDER[f[0]], f[2], f[1]))
    return [Finding(f"E-{i:02d}", *f) for i, f in enumerate(found, start=1)]
