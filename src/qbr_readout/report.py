"""Report: turn computed facts into an executive QBR readout.

The narrative can come from Claude or from a rule-based writer. Either way the
model only gets facts the code already computed, and every number in its text
is checked against those facts before a person sees the draft.
"""

from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader

from .governance import INTENDED_USE, PROMPT_VERSION, Pseudonymizer, people_in, sha256_text

try:  # pick up ANTHROPIC_API_KEY from a local .env if present
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
DEFAULT_MODEL = os.getenv("QBR_MODEL", "claude-sonnet-5-5")


def build_facts(schedule: pd.DataFrame, kpis: pd.DataFrame, notes, findings, as_of: pd.Timestamp) -> dict:
    sched = schedule.drop_duplicates(subset=["program_id", "milestone"])
    programs = []
    for _, r in sched.iterrows():
        programs.append({
            "id": r["program_id"],
            "program": r["program"],
            "owner": r["owner"] or "UNASSIGNED",
            "milestone": r["milestone"],
            "reported_status": r["reported_status"] if isinstance(r["reported_status"], str) else "Unknown",
            "derived_status": r["derived_status"],
            "slip_days": None if pd.isna(r["slip_days"]) else int(r["slip_days"]),
            "evidence": r["evidence"],
            "risk_note": r["risk_note"],
        })
    open_risks = sorted(
        (p for p in programs if p["derived_status"] in ("Red", "Amber")),
        key=lambda p: (p["derived_status"] != "Red", -(p["slip_days"] or 0)),
    )
    counts: dict[str, int] = {}
    for p in programs:
        counts[p["derived_status"]] = counts.get(p["derived_status"], 0) + 1
    latest_by_pid: dict[str, list] = {}
    for n in notes:
        latest_by_pid.setdefault(n.program_id, []).append(n)
    decisions_needed = [n.__dict__ for n in notes if n.kind == "decision_needed"]
    decisions = [n.__dict__ for n in notes if n.kind == "decision"]
    blockers = [n.__dict__ for n in notes if n.kind == "blocker"]
    actions = [n.__dict__ for n in notes if n.kind == "action"]
    behind_but_green = [p["id"] for p in programs
                        if p["derived_status"] in ("Red", "Amber") and p["reported_status"] == "Green"]
    return {
        "as_of": as_of.strftime("%Y-%m-%d"),
        "quarter": f"Q{(as_of.month - 1) // 3 + 1} {as_of.year}",
        "status_counts": counts,
        "reported_green_but_behind": {"count": len(behind_but_green), "ids": behind_but_green},
        "programs": programs,
        "top_risks": open_risks[:5],
        "kpis": kpis.to_dict(orient="records"),
        "decisions_needed": decisions_needed,
        "decisions": decisions,
        "blockers": blockers,
        "actions": actions,
        "open_findings": [f.to_dict() for f in findings if f.severity in ("High", "Medium")],
    }


# ---------- narrative ----------

SYSTEM_PROMPT = """You write the executive summary of a quarterly business review (QBR) for a
Sales & Retail Operations program portfolio. Your reader is a VP with two minutes.

Rules:
- Use ONLY the facts in the JSON you are given. Do not invent numbers, dates, names or causes.
- Use derived_status (computed from dates), not reported_status, when you describe program health.
- Every claim about a program cites its id in brackets, e.g. [P-02].
- Be direct. Lead with what leadership must know or decide. No filler.
- People appear only as aliases (Owner A, Owner B). Keep them as written. Describe programs, not
  people: never judge, rank or blame an individual.

Return JSON only, with these keys:
  "headline": one sentence on overall portfolio health,
  "summary": 3 to 4 bullet strings,
  "asks": 1 to 3 bullet strings, each a decision or help needed from leadership."""


def llm_available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def build_llm_request(facts: dict) -> tuple[dict, "Pseudonymizer", str]:
    """The exact payload the model would see: computed facts only, people pseudonymized."""
    payload = {k: facts[k] for k in ("quarter", "as_of", "status_counts", "reported_green_but_behind",
                                     "programs", "kpis", "decisions_needed", "blockers")}
    payload = copy.deepcopy(payload)
    for item in payload["decisions_needed"] + payload["blockers"]:  # drop note metadata the model doesn't need
        item.pop("source", None)
    pz = Pseudonymizer(people_in(facts))
    masked = pz.mask(payload)
    prompt_sha = sha256_text(SYSTEM_PROMPT + json.dumps(masked, sort_keys=True, default=str))
    return masked, pz, prompt_sha


def write_narrative(facts: dict, use_llm: bool = True) -> dict:
    meta = {"prompt_version": PROMPT_VERSION}
    if use_llm and llm_available():
        try:
            out = _llm_narrative(facts)
            return {**out, "source": f"Claude ({DEFAULT_MODEL})", "model": DEFAULT_MODEL, **meta}
        except Exception as exc:  # fall back rather than ship nothing
            out = _rule_narrative(facts)
            out["source"] = f"Rule-based (Claude call failed: {type(exc).__name__})"
            return {**out, "model": None, "pseudonymized": False, "prompt_sha256": None, **meta}
    return {**_rule_narrative(facts), "source": "Rule-based (no API key)", "model": None,
            "pseudonymized": False, "prompt_sha256": None, **meta}


def _llm_narrative(facts: dict) -> dict:
    import anthropic

    masked, pz, prompt_sha = build_llm_request(facts)
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=DEFAULT_MODEL,
        max_tokens=1200,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": json.dumps(masked, default=str)}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    match = re.search(r"\{.*\}", text, re.S)
    data = json.loads(match.group(0) if match else text)
    out = {"headline": data["headline"], "summary": list(data["summary"]), "asks": list(data.get("asks", []))}
    return {**pz.unmask(out), "pseudonymized": True, "prompt_sha256": prompt_sha}


def _rule_narrative(facts: dict) -> dict:
    c = facts["status_counts"]
    total = sum(c.values())
    red = [p for p in facts["top_risks"] if p["derived_status"] == "Red"]
    headline = (
        f"{c.get('Complete', 0)} of {total} milestones are complete; "
        f"{c.get('Red', 0)} are Red and {c.get('Amber', 0)} Amber based on actual dates."
    )
    summary = []
    for p in red[:3]:
        ev = p["evidence"][0].lower() + p["evidence"][1:]
        summary.append(f"[{p['id']}] {p['program']}: {ev}. Reported {p['reported_status']}.")
    behind = facts["reported_green_but_behind"]
    if behind["count"]:
        ids = ", ".join(f"[{i}]" for i in behind["ids"])
        summary.append(f"{behind['count']} programs reported Green are behind plan: {ids}.")
    asks = [n["text"][0].upper() + n["text"][1:] for n in facts["decisions_needed"]]
    unowned = [p for p in facts["programs"] if p["owner"] == "UNASSIGNED"]
    for p in unowned:
        asks.append(f"Name an owner for {p['program']} [{p['id']}].")
    return {"headline": headline, "summary": summary, "asks": asks[:3]}


# ---------- accuracy guard ----------

_NUM = re.compile(r"(?<![\w-])\d+(?:\.\d+)?")


def unverified_numbers(narrative: dict, facts: dict) -> list[str]:
    """Numbers in the narrative that do not appear anywhere in the facts."""
    facts_text = json.dumps(facts, default=str)
    allowed = set(_NUM.findall(facts_text))
    allowed.update(str(v) for v in facts["status_counts"].values())
    allowed.add(str(sum(facts["status_counts"].values())))
    text = " ".join([narrative["headline"], *narrative["summary"], *narrative["asks"]])
    text = re.sub(r"\[P-\d{2}\]|P-\d{2}", "", text)  # program ids are not claims
    return sorted({n for n in _NUM.findall(text) if n not in allowed})


# ---------- render ----------

def render(facts: dict, narrative: dict, findings, review: dict | None = None, run_id: str = "") -> str:
    env = Environment(loader=FileSystemLoader(TEMPLATES), trim_blocks=True, lstrip_blocks=True)
    tmpl = env.get_template("qbr_onepager.md.j2")
    return tmpl.render(f=facts, n=narrative, findings=[x.to_dict() for x in findings],
                       unverified=unverified_numbers(narrative, facts), review=review or {},
                       run_id=run_id, intended_use=INTENDED_USE)
