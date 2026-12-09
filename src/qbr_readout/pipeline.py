"""Run the full pipeline: ingest → analyze → QA → report.

CLI:
    python -m qbr_readout.pipeline --data data/sample --as-of 2026-12-08 --out outputs
"""

from __future__ import annotations

import argparse
import io
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import analyze, governance, ingest, qa, report


@dataclass
class Result:
    schedule: pd.DataFrame
    kpis: pd.DataFrame
    notes: list
    findings: list
    facts: dict
    narrative: dict
    readout_md: str
    run_id: str
    input_hashes: dict

    def audit(self, event: str = "draft_generated", reviewer: str | None = None,
              acknowledged: list[str] | None = None) -> dict:
        return governance.audit_record(
            run_id=self.run_id, as_of=self.facts["as_of"], input_hashes=self.input_hashes,
            narrative=self.narrative, findings=self.findings,
            unverified=report.unverified_numbers(self.narrative, self.facts),
            readout_md=self.readout_md, event=event, reviewer=reviewer, acknowledged=acknowledged)


def run(tracker_src, kpi_src, notes: list[tuple[str, str]], as_of: str | pd.Timestamp,
        use_llm: bool = True, review: dict | None = None, narrative: dict | None = None,
        run_id: str | None = None) -> Result:
    as_of = pd.Timestamp(as_of)
    tracker_bytes, kpi_bytes = _read_bytes(tracker_src), _read_bytes(kpi_src)
    input_hashes = {
        "program_tracker": governance.sha256_bytes(tracker_bytes),
        "kpi_monthly": governance.sha256_bytes(kpi_bytes),
        "meeting_notes": governance.sha256_text(ingest.notes_raw_text(notes)),
    }
    run_id = run_id or governance.new_run_id()
    tracker = ingest.load_tracker(io.BytesIO(tracker_bytes))
    kpi_raw = ingest.load_kpis(io.BytesIO(kpi_bytes))
    note_items = ingest.parse_notes(notes)

    schedule = analyze.derive_schedule(tracker, as_of)
    findings = qa.run_checks(schedule, kpi_raw, note_items)
    kpi_summary = analyze.summarize_kpis(kpi_raw)

    facts = report.build_facts(schedule, kpi_summary, note_items, findings, as_of)
    narrative = narrative or report.write_narrative(facts, use_llm=use_llm)
    md = report.render(facts, narrative, findings, review, run_id=run_id)
    return Result(schedule, kpi_summary, note_items, findings, facts, narrative, md, run_id, input_hashes)


def _read_bytes(src) -> bytes:
    if isinstance(src, (str, Path)):
        return Path(src).read_bytes()
    data = src.read()
    return data.encode("utf-8") if isinstance(data, str) else data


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
    log = governance.write_audit(res.audit(), out / "audit_log.jsonl")
    high = sum(f.severity == "High" for f in res.findings)
    print(f"Readout written to {out / 'qbr_readout.md'}")
    print(f"{len(res.findings)} QA findings ({high} High) written to {out / 'qa_findings.csv'}")
    print(f"Narrative source: {res.narrative['source']}")
    print(f"Audit entry {res.run_id} appended to {log}. The readout stays a DRAFT until approved in the review app.")


if __name__ == "__main__":
    main()
