"""Streamlit review app: load data → review QA findings → generate draft → approve and export.

Run:  streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import io
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qbr_readout import governance, ingest, pipeline, report  # noqa: E402

SAMPLE = ROOT / "data" / "sample"

st.set_page_config(page_title="AI QBR Readout", page_icon="📊", layout="wide")
st.title("📊 AI QBR Readout")
st.caption("Messy program data in → validated, executive-ready QBR readout out. A person approves before anything ships.")
st.info(f"**Intended use:** {governance.INTENDED_USE}", icon="ℹ️")
AUDIT_LOG = ROOT / "outputs" / "audit_log.jsonl"

# ---------------- sidebar: inputs ----------------
with st.sidebar:
    st.header("1 · Data")
    mode = st.radio("Source", ["Sample data (synthetic)", "Upload my own"], index=0)
    as_of = st.date_input("Report as of", value=date(2026, 12, 8))
    st.header("Narrative")
    has_key = report.llm_available()
    use_llm = st.toggle("Write summary with Claude", value=has_key, disabled=not has_key,
                        help="Set ANTHROPIC_API_KEY to enable. Without it, a rule-based writer is used.")
    reviewer = st.text_input("Reviewer name", value="")

if mode.startswith("Sample"):
    tracker_bytes = (SAMPLE / "program_tracker.csv").read_bytes()
    kpi_bytes = (SAMPLE / "kpi_monthly.csv").read_bytes()
    notes = ingest.read_notes_dir(SAMPLE / "meeting_notes")
else:
    c1, c2, c3 = st.columns(3)
    t = c1.file_uploader("Program tracker (CSV)", type="csv")
    k = c2.file_uploader("Monthly KPIs (CSV)", type="csv")
    n = c3.file_uploader("Meeting notes (.md / .txt)", type=["md", "txt"], accept_multiple_files=True)
    if not (t and k):
        st.info("Upload a tracker and a KPI file to start. Column formats: see data/sample/.")
        st.stop()
    tracker_bytes, kpi_bytes = t.getvalue(), k.getvalue()
    notes = [(f.name, f.getvalue().decode("utf-8")) for f in (n or [])]

data_key = (hash(tracker_bytes), hash(kpi_bytes), tuple(name for name, _ in notes), str(as_of))
if st.session_state.get("data_key") != data_key:  # new data: drop old draft and review
    st.session_state.update(data_key=data_key, narrative=None, review_table=None,
                            run_id=governance.new_run_id())


def run(narrative=None, review=None):
    return pipeline.run(io.BytesIO(tracker_bytes), io.BytesIO(kpi_bytes), notes, pd.Timestamp(as_of),
                        use_llm=False, review=review, narrative=narrative, run_id=st.session_state.run_id)


base = run()

# ---------------- step 2: QA findings ----------------
st.header("2 · Review data-quality findings")
counts = pd.Series([f.severity for f in base.findings]).value_counts()
m1, m2, m3, m4 = st.columns(4)
m1.metric("Milestones", len(base.facts["programs"]))
m2.metric("High findings", int(counts.get("High", 0)))
m3.metric("Medium findings", int(counts.get("Medium", 0)))
m4.metric("Low findings", int(counts.get("Low", 0)))

if st.session_state.review_table is None:
    tbl = pd.DataFrame([f.to_dict() for f in base.findings])
    if tbl.empty:
        tbl = pd.DataFrame(columns=["id", "severity", "check", "program_id", "detail", "source", "suggested_fix"])
    tbl.insert(0, "acknowledged", False)
    tbl["reviewer_note"] = ""
    st.session_state.review_table = tbl

st.caption("High findings must be acknowledged before the readout can be approved. Add a note on how each was resolved.")
edited = st.data_editor(
    st.session_state.review_table,
    hide_index=True,
    width="stretch",
    disabled=["id", "severity", "check", "program_id", "detail", "source", "suggested_fix"],
    column_config={
        "acknowledged": st.column_config.CheckboxColumn("✔", width="small"),
        "reviewer_note": st.column_config.TextColumn("Reviewer note", width="medium"),
        "detail": st.column_config.TextColumn("Detail", width="large"),
    },
    key="review_editor",
)
st.session_state.review_table = edited

# ---------------- step 3: draft ----------------
st.header("3 · Draft readout")
with st.expander("What the model sees (names pseudonymized)"):
    masked, _, _ = report.build_llm_request(base.facts)
    st.caption("Only computed facts are sent, never raw files. People are replaced with aliases before the call "
               "and restored after. Nothing is sent unless Claude is turned on.")
    st.json(masked, expanded=False)

if st.button("Generate draft", type="primary"):
    with st.spinner("Writing summary…"):
        st.session_state.narrative = report.write_narrative(base.facts, use_llm=use_llm)
    governance.write_audit(run(narrative=st.session_state.narrative).audit("draft_generated"), AUDIT_LOG)

if st.session_state.narrative is None:
    st.info("Click **Generate draft** to write the executive summary.")
    st.stop()

notes_by_id = {r.id: r.reviewer_note for r in edited.itertuples() if r.reviewer_note}
high_open = edited[(edited["severity"] == "High") & (~edited["acknowledged"])]
unverified = report.unverified_numbers(st.session_state.narrative, base.facts)

draft = run(narrative=st.session_state.narrative, review={"approved": False, "notes": notes_by_id})
with st.expander("Preview draft", expanded=True):
    st.markdown(draft.readout_md)

# ---------------- step 4: approve ----------------
st.header("4 · Approve and export")
blockers = []
if len(high_open):
    blockers.append(f"{len(high_open)} High finding(s) not acknowledged: {', '.join(high_open['id'])}")
if unverified:
    blockers.append(f"Narrative contains numbers not found in the data: {', '.join(unverified)}")
if not reviewer.strip():
    blockers.append("Enter a reviewer name in the sidebar")

for b in blockers:
    st.warning(b)

approved = st.button("Approve readout", disabled=bool(blockers))
if approved:
    acked = edited.loc[edited["acknowledged"], "id"].tolist()
    final_for_log = run(narrative=st.session_state.narrative,
                        review={"approved": True, "reviewer": reviewer, "notes": notes_by_id})
    governance.write_audit(final_for_log.audit("approved", reviewer=reviewer, acknowledged=acked), AUDIT_LOG)
if not blockers and (approved or st.session_state.get("approved_for") == data_key):
    st.session_state.approved_for = data_key
    final = run(narrative=st.session_state.narrative,
                review={"approved": True, "reviewer": reviewer, "notes": notes_by_id})
    st.success(f"Approved by {reviewer}.")
    c1, c2, c3 = st.columns(3)
    c1.download_button("Download readout (.md)", final.readout_md, file_name=f"qbr_readout_{as_of}.md")
    c2.download_button("Download review log (.csv)", edited.to_csv(index=False),
                       file_name=f"qa_review_{as_of}.csv")
    if AUDIT_LOG.exists():
        c3.download_button("Download audit log (.jsonl)", AUDIT_LOG.read_text(encoding="utf-8"),
                           file_name="audit_log.jsonl")
