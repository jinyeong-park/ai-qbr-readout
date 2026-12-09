"""Ingest: read the raw tracker, KPI file and meeting notes, and normalize them.

Nothing here judges the data. Raw values are kept next to the cleaned ones
(``*_raw`` columns) so the QA step can point at exactly what was wrong.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Iterable, Union

import pandas as pd

Source = Union[str, Path, IO]

STATUS_MAP = {
    "green": "Green", "g": "Green",
    "amber": "Amber", "a": "Amber", "yellow": "Amber", "y": "Amber",
    "red": "Red", "r": "Red",
}
TRACKER_DATE_COLS = ["planned_date", "forecast_date", "actual_date"]


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_DATE_FORMATS = [
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$"), lambda m: (m[1], m[2], m[3])),
    (re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$"), lambda m: (m[1], m[2], m[3])),
    (re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$"), lambda m: (m[3], m[1], m[2])),  # US month/day/year
    (re.compile(r"^([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})$"), lambda m: (m[3], _MONTHS.get(m[1][:3].lower()), m[2])),
    (re.compile(r"^(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})$"), lambda m: (m[3], _MONTHS.get(m[2][:3].lower()), m[1])),
]


def parse_date(text: str):
    """Parse the date formats trackers commonly contain; anything else (or ambiguous) is NaT.

    Kept explicit, rather than letting pandas guess, so a value like 13/12/2026 is flagged
    for a person to fix instead of being silently reinterpreted. Mirrors engine.js.
    """
    text = (text or "").strip()
    for pattern, parts in _DATE_FORMATS:
        m = pattern.match(text)
        if m:
            y, mo, d = parts(m)
            if mo is None:
                return pd.NaT
            try:
                return pd.Timestamp(year=int(y), month=int(mo), day=int(d))
            except ValueError:
                return pd.NaT
    return pd.NaT


def _read_csv(src: Source) -> pd.DataFrame:
    df = pd.read_csv(src, dtype=str, keep_default_na=False)
    df = df.apply(lambda col: col.str.strip())
    # CSV line number (header is line 1) so every finding can cite its source row.
    df.insert(0, "source_row", range(2, len(df) + 2))
    return df


def load_tracker(src: Source) -> pd.DataFrame:
    df = _read_csv(src)
    df["reported_status_raw"] = df["reported_status"]
    df["reported_status"] = df["reported_status"].str.lower().map(STATUS_MAP)
    for col in TRACKER_DATE_COLS:
        df[f"{col}_raw"] = df[col]
        df[col] = pd.to_datetime(df[col].map(parse_date))
    return df


def load_kpis(src: Source) -> pd.DataFrame:
    df = _read_csv(src)
    df["actual_raw"] = df["actual"]
    for col in ("target", "actual"):
        df[col] = pd.to_numeric(df[col].replace("", None), errors="coerce")
    return df


@dataclass
class NoteItem:
    date: str
    source: str
    kind: str  # decision | decision_needed | action | blocker
    program_id: str | None
    text: str
    owner: str | None = None


_NOTE_PATTERNS = [
    ("decision_needed", re.compile(r"^-\s*Decision needed:\s*(.+)$", re.I)),
    ("decision", re.compile(r"^-\s*Decision:\s*(.+)$", re.I)),
    ("action", re.compile(r"^-\s*Action:\s*(.+)$", re.I)),
    ("blocker", re.compile(r"^-\s*Blocker:\s*(.+)$", re.I)),
]
_PROGRAM_ID = re.compile(r"\b(P-\d{2})\b")
_DATE_IN_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})")


def parse_notes(notes: Iterable[tuple[str, str]]) -> list[NoteItem]:
    """Pull tagged lines (Decision / Decision needed / Action / Blocker) out of notes.

    ``notes`` is an iterable of ``(file_name, text)`` pairs. Untagged discussion
    lines are left for the report step to read as context, not parsed as facts.
    """
    items: list[NoteItem] = []
    for name, text in notes:
        date_match = _DATE_IN_NAME.search(name)
        date = date_match.group(1) if date_match else ""
        for line in text.splitlines():
            line = line.strip()
            for kind, pattern in _NOTE_PATTERNS:
                m = pattern.match(line)
                if not m:
                    continue
                body = m.group(1).strip()
                pid = _PROGRAM_ID.search(body)
                owner = None
                if kind == "action" and " to " in body:
                    owner = body.split(" to ", 1)[0].strip()
                items.append(NoteItem(date, name, kind, pid.group(1) if pid else None, body, owner))
                break
    return items


def read_notes_dir(folder: Union[str, Path]) -> list[tuple[str, str]]:
    folder = Path(folder)
    return [(p.name, p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.md"))]


def notes_raw_text(notes: Iterable[tuple[str, str]]) -> str:
    return "\n\n".join(f"## {name}\n{text}" for name, text in notes)
