import json
from pathlib import Path

from qbr_readout import governance, pipeline, report

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"
NAMES = ["Maria Chen", "David Kim", "Priya Patel", "Tom Rivera", "Sara Lopez", "James Park"]


def _run():
    return pipeline.run_folder(SAMPLE, "2026-12-08", use_llm=False)


def test_no_real_names_reach_the_model():
    masked, _, _ = report.build_llm_request(_run().facts)
    payload = json.dumps(masked)
    for name in NAMES:
        assert name not in payload
    assert "Owner A" in payload


def test_aliases_are_restored_after_the_call():
    _, pz, _ = report.build_llm_request(_run().facts)
    alias = pz.forward["David Kim"]
    fake_model_output = {"headline": f"[P-02] is late; {alias} owns the fix.", "summary": [], "asks": []}
    assert pz.unmask(fake_model_output)["headline"] == "[P-02] is late; David Kim owns the fix."


def test_prompt_hash_is_stable_for_the_same_input():
    facts = _run().facts
    assert report.build_llm_request(facts)[2] == report.build_llm_request(facts)[2]


def test_audit_record_holds_hashes_not_data(tmp_path):
    res = _run()
    rec = res.audit("approved", reviewer="J. Park", acknowledged=["E-01", "E-02"])
    log = governance.write_audit(rec, tmp_path / "audit.jsonl")
    saved = json.loads(log.read_text().strip())
    assert saved["event"] == "approved" and saved["reviewer"] == "J. Park"
    assert len(saved["inputs_sha256"]["program_tracker"]) == 64
    assert saved["intended_use"] == governance.INTENDED_USE
    dumped = json.dumps(saved)
    assert "Demand Forecast" not in dumped  # program data itself is not copied into the log


def test_same_input_same_hash():
    a, b = _run(), _run()
    assert a.input_hashes == b.input_hashes
    assert a.run_id != b.run_id
