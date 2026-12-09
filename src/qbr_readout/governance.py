"""Governance controls: pseudonymize people before the model call, and keep an audit trail.

See GOVERNANCE.md for how these map to NIST AI RMF, ISO/IEC 42001 and the EU AI Act.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROMPT_VERSION = "summary-v1"
INTENDED_USE = (
    "Summarize program and milestone status for leadership review. "
    "Not for evaluating, ranking or making decisions about individual people."
)

# ---------- pseudonymization ----------

_PERSON_FIELDS = ("owner",)


class Pseudonymizer:
    """Replace people's names with stable aliases (Owner A, Owner B, ...) and restore them after.

    Names come from the tracker's owner column and from the owner of each action
    in the meeting notes. Anything that looks like a name but isn't in that list is
    not touched, so this is a safeguard, not a guarantee: real deployments should
    run the company's approved DLP/PII tooling as well.
    """

    def __init__(self, names: list[str]):
        clean = sorted({n.strip() for n in names if n and n.strip() and n != "UNASSIGNED"}, key=str.lower)
        self.forward = {n: f"Owner {self._label(i)}" for i, n in enumerate(clean)}
        self.backward = {v: k for k, v in self.forward.items()}

    @staticmethod
    def _label(i: int) -> str:
        letters = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            letters = chr(65 + r) + letters
        return letters

    def _sub(self, text: str, mapping: dict[str, str]) -> str:
        for src in sorted(mapping, key=len, reverse=True):  # longest first: "Maria Chen" before "Maria"
            text = re.sub(rf"\b{re.escape(src)}\b", mapping[src], text)
        return text

    def mask(self, obj: Any) -> Any:
        if isinstance(obj, str):
            return self._sub(obj, self.forward)
        if isinstance(obj, list):
            return [self.mask(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self.mask(v) for k, v in obj.items()}
        return obj

    def unmask(self, obj: Any) -> Any:
        if isinstance(obj, str):
            return self._sub(obj, self.backward)
        if isinstance(obj, list):
            return [self.unmask(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self.unmask(v) for k, v in obj.items()}
        return obj


def people_in(facts: dict) -> list[str]:
    names = [p.get("owner", "") for p in facts.get("programs", [])]
    names += [a.get("owner") or "" for a in facts.get("actions", [])]
    return names


# ---------- audit log ----------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def new_run_id() -> str:
    return uuid.uuid4().hex[:12]


def audit_record(*, run_id: str, as_of: str, input_hashes: dict[str, str], narrative: dict,
                 findings: list, unverified: list[str], readout_md: str,
                 event: str = "draft_generated", reviewer: str | None = None,
                 acknowledged: list[str] | None = None) -> dict:
    """One audit entry. Holds hashes and metadata, not the data itself."""
    return {
        "run_id": run_id,
        "event": event,  # draft_generated | approved
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": as_of,
        "intended_use": INTENDED_USE,
        "inputs_sha256": input_hashes,
        "narrative_source": narrative.get("source"),
        "model": narrative.get("model"),
        "prompt_version": narrative.get("prompt_version"),
        "prompt_sha256": narrative.get("prompt_sha256"),
        "pseudonymized": narrative.get("pseudonymized", False),
        "findings": {"total": len(findings),
                     "high": sum(1 for f in findings if f.severity == "High")},
        "unverified_numbers": unverified,
        "readout_sha256": sha256_text(readout_md),
        "reviewer": reviewer,
        "acknowledged_findings": acknowledged or [],
    }


def write_audit(record: dict, log_path: str | Path = "outputs/audit_log.jsonl") -> Path:
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, default=str) + "\n")
    return path
