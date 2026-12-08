"""Run the full pipeline: ingest → analyze → QA → report.

CLI:
    python -m qbr_readout.pipeline --data data/sample --as-of 2026-12-08 --out outputs
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import analyze, ingest, qa, report


@dataclass
class Result:
    schedule: pd.DataFrame
    kpis: pd.DataFrame
    notes: list
    findings: list
    facts: dict
    narrative: dict
    readout_md: str


def run(tracker_src, kpi_src, notes: list[tuple[str, str]], as_of: str | pd.Timestamp,
        use_llm: bool = True, review: dict | None = None, narrative: dict | None = None) -> Result:
    as_of = pd.Timestamp(as_of)
    tracker = ingest.load_tracker(tracker_src)
    kpi_raw = ingest.load_kpis(kpi_src)
    note_items = ingest.parse_notes(notes)

    schedule = analyze.derive_schedule(tracker, as_of)
    findings = qa.run_checks(schedule, kpi_raw, note_items)
    kpi_summary = analyze.summarize_kpis(kpi_raw)

    facts = report.build_facts(schedule, kpi_summary, note_items, findings, as_of)
    narrative = narrative or report.write_narrative(facts, use_llm=use_llm)
    md = report.render(facts, narrative, findings, review)
    return Result(schedule, kpi_summary, note_items, findings, facts, narrative, md)


def run_folder(folder: str | Path, as_of: str, use_llm: bool = True) -> Result:
    folder = Path(folder)
    return run(folder / "program_tracker.csv", folder / "kpi_monthly.csv",
               ingest.read_notes_dir(folder / "meeting_notes"), as_of, use_llm=use_llm)


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate a QBR readout from program data.")
    ap.add_argument("--data", default="data/sample")
    ap.add_argument("--as-of", default="2026-12-08")
    ap.add_argument("--out", default="outputs")
    ap.add_argument("--no-llm", action="store_true", help="use the rule-based narrative")
    args = ap.parse_args()

    res = run_folder(args.data, args.as_of, use_llm=not args.no_llm)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "qbr_readout.md").write_text(res.readout_md, encoding="utf-8")
    pd.DataFrame([f.to_dict() for f in res.findings]).to_csv(out / "qa_findings.csv", index=False)
    high = sum(f.severity == "High" for f in res.findings)
    print(f"Readout written to {out / 'qbr_readout.md'}")
    print(f"{len(res.findings)} QA findings ({high} High) written to {out / 'qa_findings.csv'}")
    print(f"Narrative source: {res.narrative['source']}")


if __name__ == "__main__":
    main()
