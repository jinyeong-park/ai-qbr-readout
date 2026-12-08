from pathlib import Path

from qbr_readout import pipeline, report

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"


def _run():
    return pipeline.run_folder(SAMPLE, "2026-12-08", use_llm=False)


def test_status_is_recomputed_from_dates():
    res = _run()
    derived = {p["id"]: p["derived_status"] for p in res.facts["programs"]}
    assert derived["P-02"] == "Red"      # reported Green, 38 days past plan
    assert derived["P-06"] == "Amber"    # reported Green, 7 days past plan
    assert derived["P-08"] == "Green"
    assert derived["P-01"] == "Complete"


def test_qa_catches_every_planted_problem():
    checks = {(f.check, f.program_id) for f in _run().findings}
    expected = {
        ("Status mismatch", "P-02"),
        ("Missing owner", "P-03"),
        ("Status mismatch", "P-05"),
        ("Status mismatch", "P-06"),
        ("Missing KPI value", "P-05"),
        ("Late completion reported Green", "P-07"),
        ("Duplicate row", "P-08"),
        ("Duplicate row", "P-07"),
    }
    assert expected <= checks


def test_high_findings_come_first():
    sev = [f.severity for f in _run().findings]
    assert sev == sorted(sev, key={"High": 0, "Medium": 1, "Low": 2}.get)


def test_number_guard_flags_invented_numbers():
    res = _run()
    fake = {"headline": "Forecast accuracy jumped to 97% [P-02].", "summary": [], "asks": []}
    assert "97" in report.unverified_numbers(fake, res.facts)
    assert report.unverified_numbers(res.narrative, res.facts) == []


def test_readout_is_marked_draft_until_approved():
    res = _run()
    assert "DRAFT" in res.readout_md
    approved = pipeline.run(SAMPLE / "program_tracker.csv", SAMPLE / "kpi_monthly.csv", [], "2026-12-08",
                            use_llm=False, review={"approved": True, "reviewer": "J. Park"})
    assert "Approved by J. Park" in approved.readout_md
