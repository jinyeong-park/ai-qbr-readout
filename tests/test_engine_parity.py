"""The browser demo (web/engine.js) must produce exactly what the Python pipeline produces."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from qbr_readout import pipeline, report

ROOT = Path(__file__).resolve().parents[1]
CASES = [(ROOT / "data" / "sample", "2026-12-08"), (ROOT / "tests" / "fixtures" / "variant", "2026-12-10")]


def _python(folder, as_of):
    r = pipeline.run_folder(folder, as_of, use_llm=False)
    masked, pz, _ = report.build_llm_request(r.facts)
    out = {"facts": r.facts, "findings": [f.to_dict() for f in r.findings],
           "narrative": {k: r.narrative[k] for k in ("headline", "summary", "asks")},
           "aliases": pz.forward, "masked": masked,
           "unverified": report.unverified_numbers(r.narrative, r.facts)}
    return json.loads(json.dumps(out, default=str))


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("folder,as_of", CASES, ids=["sample", "variant"])
def test_browser_engine_matches_python(folder, as_of):
    js = json.loads(subprocess.run(["node", str(ROOT / "tests" / "parity_check.js"), str(folder), as_of],
                                   check=True, capture_output=True, text=True).stdout)
    py = _python(folder, as_of)
    for part in py:
        assert js[part] == py[part], f"{part} differs between engine.js and Python"
