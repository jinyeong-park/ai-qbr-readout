# QBR Readout Agent

**Turns messy program trackers and meeting notes into a validated, executive-ready QBR readout, with human review built in.**

[![Live demo](https://img.shields.io/badge/▶_Live_demo-Try_it_in_your_browser-ff4f00?style=for-the-badge)](https://claude.ai/artifact/VGL48aXNfHyGFZAm3x8Gnv)
[![Governance](https://img.shields.io/badge/AI_Governance-NIST_·_ISO_42001_·_EU_AI_Act-111214?style=for-the-badge)](GOVERNANCE.md)

### ▶ [Try the live demo](https://claude.ai/artifact/VGL48aXNfHyGFZAm3x8Gnv): no install, works with your own files

**With the sample portfolio**, in about two minutes:
1. See the messy tracker and the **10 problems** the pipeline finds in it
2. Acknowledge findings and generate an executive readout
3. Turn on **"Simulate an AI mistake"** and watch the accuracy check catch an invented number and block approval
4. Approve as a named reviewer and see the **audit log entry** it creates

**With your own data:** switch to *My own files*, drop in a tracker CSV (plus optional KPI CSV and meeting notes), and get the same QA findings and readout. Templates are built in.

*Your files never leave your browser: the demo runs the pipeline locally in JavaScript ([`web/engine.js`](web/engine.js)), and a test checks it produces exactly the same results as the Python version. The full Python app below adds Streamlit and an optional Claude-written summary.*

Program managers spend days before every quarterly business review chasing status, reconciling spreadsheets with meeting notes, and rewriting it all for leadership. The hard part isn't the writing. It's knowing which numbers to trust. This project automates the busywork and keeps a person accountable for accuracy.

> All data in this repo is synthetic. No company or customer data was used.

**Intended use:** summarizing program and milestone status for leadership. Not for evaluating individual people. See [GOVERNANCE.md](GOVERNANCE.md).

## What it does

```mermaid
flowchart LR
    A[Program tracker CSV] --> I[1 · Ingest<br/>normalize dates,<br/>statuses, keep raw values]
    B[Monthly KPIs CSV] --> I
    C[Meeting notes .md] --> I
    I --> AN[2 · Analyze<br/>recompute status<br/>from dates, in code]
    AN --> QA[3 · QA check<br/>missing owners, status<br/>mismatches, gaps]
    QA --> R[4 · Report<br/>Claude writes summary<br/>from computed facts only]
    R --> G{5 · Human review<br/>acknowledge findings,<br/>number check}
    G -->|approved| O[Executive QBR readout<br/>+ review log]
```

| Step | What happens | Why it matters |
|---|---|---|
| **Ingest** | Reads the tracker, KPIs and notes. Normalizes mixed date formats (`10/31/2026`, `Nov 15 2026`) and status labels (`G`, `green`, `amber`). Keeps the raw value next to the cleaned one. | Every finding can point at the exact source row. |
| **Analyze** | Recomputes each milestone's status from its dates instead of trusting the self-reported color. Calculates slip days, KPI attainment and trend. | **The AI never calculates a number.** Code does, so every figure is traceable. |
| **QA** | Flags missing owners, "Green" programs that are actually late, missing KPI values, duplicates, and notes that contradict the tracker. Ranks by severity, with a suggested fix. | Problems surface *before* leadership sees them, not in the meeting. |
| **Report** | Claude writes the headline, summary and leadership asks from the computed facts only. Without an API key, a rule-based writer is used. | Fast narrative, grounded in data. |
| **Review gate** | Every number in the narrative is checked against the source data. High-severity findings must be acknowledged and a reviewer named before the readout can be approved. | A person owns what goes to executives. |

## What it catches in the sample data

The sample portfolio has 8 programs with problems planted the way real trackers have them. The pipeline finds all of them:

- **P-02** reported **Green**, but its milestone is 38 days past plan → actually **Red**
- **P-03** has **no named owner**, and meeting notes confirm nobody picked it up
- **P-05** reported Amber, but 18 days late with a vendor blocker → **Red**
- **P-06** reported Green, 7 days past plan → **Amber**
- **P-07** finished 21 days late but stayed Green the whole time
- A missing December KPI value, duplicate rows, and mixed date formats

See the generated readout: [`docs/sample_output/qbr_readout.md`](docs/sample_output/qbr_readout.md)

## Quickstart

```bash
git clone https://github.com/jinyeong-park/ai-qbr-readout.git
cd ai-qbr-readout
pip install -r requirements.txt

# Command line: writes outputs/qbr_readout.md, qa_findings.csv and audit_log.jsonl
PYTHONPATH=src python -m qbr_readout.pipeline --data data/sample --as-of 2026-12-08

# Review app
streamlit run app/streamlit_app.py

# Tests
pytest
```

To have Claude write the summary, copy `.env.example` to `.env` and add your `ANTHROPIC_API_KEY`. Everything else works without a key.

## The review app

1. **Load data:** sample data, or upload your own tracker, KPI file and notes
2. **Review findings:** acknowledge each one and add a resolution note
3. **Generate draft:** preview the full readout
4. **Approve and export:** blocked until High findings are cleared, the number check passes, and a reviewer is named. Downloads the readout, the review log and the audit log.

A "What the model sees" panel shows the exact pseudonymized payload before anything is sent.

## Design decisions

- **Code computes, AI writes.** LLMs are good at narrative and unreliable at arithmetic. Status, slip days and KPI results are calculated in Python; the model only gets the results.
- **Derived status beats reported status.** Self-reported RAG colors drift optimistic. The readout shows both, and highlights where they disagree.
- **Accuracy guard on every draft.** Any number in the narrative that doesn't appear in the source facts blocks approval.
- **Human-in-the-loop by design, not as an afterthought.** The approval gate and review log are part of the output, so it's clear who signed off on what.
- **Sensitive data stays out.** Built and demoed on synthetic data. Before any model call, people's names are replaced with aliases and only computed facts are sent; names are restored afterwards.
- **Every run is auditable.** An append-only log records input hashes, prompt version and hash, model, findings, reviewer and acknowledgements, without copying the data itself.

## AI governance

[GOVERNANCE.md](GOVERNANCE.md) covers the system card, an EU AI Act classification (including the misuse that would make it high-risk), a risk register with the control and test behind each risk, and mappings to the **NIST AI RMF** and **ISO/IEC 42001 Annex A**.

| Risk | Control |
|---|---|
| Invented numbers | Code computes, number guard blocks approval |
| Rosy self-reported status | Status recomputed from dates, mismatches flagged |
| Personal data to a third-party model | Names pseudonymized, facts-only payload, opt-in call |
| Misuse to evaluate people | Intended-use statement in app, readout and prompt |
| Rubber-stamp approval | Each High finding acknowledged by a named reviewer, logged |

## Input format

| File | Columns |
|---|---|
| `program_tracker.csv` | `program_id, program, owner, workstream, milestone, planned_date, forecast_date, actual_date, reported_status, risk_note` |
| `kpi_monthly.csv` | `month, program_id, kpi, unit, direction (higher_is_better / lower_is_better), target, actual` |
| `meeting_notes/*.md` | Free text. Lines starting `- Decision:`, `- Decision needed:`, `- Action:`, `- Blocker:` are extracted; tag the program as `(P-02)`. |

## Project structure

```
src/qbr_readout/
  ingest.py      # read + normalize, keep raw values
  analyze.py     # derived status, slip days, KPI summary
  qa.py          # data-quality and consistency checks
  report.py      # facts → narrative (Claude or rule-based) → number guard → render
  governance.py  # name pseudonymization, audit log, intended use
  pipeline.py    # orchestration + CLI
templates/qbr_onepager.md.j2
app/streamlit_app.py
web/engine.js    # same pipeline in JavaScript for the browser demo
web/demo.html    # the live demo page
data/sample/     # synthetic tracker, KPIs, meeting notes
docs/            # architecture notes + sample output
tests/
```

## Results

Time to prepare a QBR readout from this data: manual vs. pipeline. *To be measured and added.*

## Roadmap

- [ ] Slide export (exec summary + status table)
- [ ] Scheduled weekly run with Slack/email delivery
- [ ] Read directly from Smartsheet / Jira instead of CSV
- [ ] Quarter-over-quarter comparison

---
Built by [Jenny Park](https://linkedin.com/in/jennypark7)
