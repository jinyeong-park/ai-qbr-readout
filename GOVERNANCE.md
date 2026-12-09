# AI Governance: QBR Readout Agent

How this system is meant to be used, what can go wrong, and which controls handle it, mapped to the NIST AI Risk Management Framework, ISO/IEC 42001 and the EU AI Act.

> This is a portfolio project built on synthetic data. The mappings show how the controls would be evidenced in a real deployment; they are not a certification or a legal opinion. An organization deploying something like this should confirm the classification with its own legal and compliance teams.

---

## 1. System card

| | |
|---|---|
| **Purpose** | Turn program trackers, KPI files and meeting notes into a quarterly business review readout for leadership. |
| **Intended users** | Program managers and PMO staff who prepare the readout; leadership who read it. |
| **Intended use** | Summarize **program and milestone** status for leadership review. |
| **Out of scope** | Evaluating, ranking or making decisions about **individual people** (performance reviews, compensation, promotion, discipline). Owner names appear only so readers know whom to ask. |
| **AI component** | One call to a large language model (Claude) to write the headline, summary bullets and leadership asks. Optional: a rule-based writer produces the same sections with no model. |
| **What the model does not do** | Parse data, calculate numbers, decide status, or approve anything. Code does the first three; a person does the last. |
| **Data sent to the model** | Computed facts only (status, slip days, KPI results, tagged decisions and blockers). People's names are replaced with aliases first. Raw files are never sent. |
| **Human oversight** | A named reviewer must acknowledge every High finding and pass the number check before the readout can be approved. |
| **Known limitations** | Name masking covers names that appear as owners; a name written only in free text would not be masked. Status rules use fixed day thresholds. Narrative quality is reviewed by people, not yet scored automatically. |

## 2. Risk classification

**EU AI Act.** As designed, the system summarizes the status of work programs for internal leadership. That use is not among the high-risk uses listed in Annex III, and the system makes no decisions on its own.

**The line not to cross:** Annex III treats AI used to monitor or evaluate the performance and behaviour of people in work relationships as high-risk. If this tool were repurposed to score owners ("whose programs are late most often"), it would move into that category and need a full high-risk compliance program. The intended-use statement, the out-of-scope list above, and the model instruction to "describe programs, not people" exist to keep it on the right side of that line.

**Overall internal rating:** Limited risk, provided the out-of-scope uses are enforced.

## 3. Risk register

| # | Risk | Likelihood without controls | Control | Evidence |
|---|---|---|---|---|
| R1 | **Invented or wrong numbers** in the summary (confabulation) | High | Code computes every figure; the model gets results only. `unverified_numbers()` blocks approval if the narrative contains a number not in the source facts. | `report.py`, `tests/test_pipeline.py::test_number_guard_flags_invented_numbers` |
| R2 | **Optimistic self-reported status** passed to leadership unchallenged | High | Status recomputed from dates; mismatches raised as High/Medium findings and shown side by side in the readout. | `analyze.derive_schedule`, `qa.run_checks` |
| R3 | **Personal data sent to a third-party model** | Medium | Owner names pseudonymized before the call and restored after; only computed facts leave the system; model call is opt-in. | `governance.Pseudonymizer`, `tests/test_governance.py::test_no_real_names_reach_the_model` |
| R4 | **Misuse to evaluate individuals** | Medium | Intended-use banner in the app and readout; model instructed not to judge or rank people; out-of-scope list in this document. | `governance.INTENDED_USE`, system prompt in `report.py` |
| R5 | **Automation bias:** reviewer approves without reading | Medium | Approval needs each High finding acknowledged individually plus a named reviewer; acknowledgements and notes are logged. | Approval gate in `app/streamlit_app.py`, audit log |
| R6 | **No way to reconstruct** what was sent or who approved it | Medium | Append-only audit log per run: input hashes, prompt version and hash, model, findings, unverified numbers, readout hash, reviewer. | `governance.audit_record`, `tests/test_governance.py::test_audit_record_holds_hashes_not_data` |
| R7 | **Model outage or malformed output** | Low | Falls back to the rule-based writer and labels the source in the readout. | `report.write_narrative` |
| R8 | **Silent change** in prompt or inputs | Low | Versioned prompt (`PROMPT_VERSION`) and SHA-256 of prompt and inputs in every audit entry. | `governance.py` |

## 4. NIST AI RMF 1.0 mapping

| Function | What this project does |
|---|---|
| **Govern** | Intended use and out-of-scope uses written down (§1). Named human approver for every readout. Risk register with owners of each control (§3). |
| **Map** | Context and users defined (§1). Classification against the EU AI Act, including the misuse that would change it (§2). Data flows documented: what is computed locally, what is sent to the model. |
| **Measure** | Automated tests for the controls that matter most: number guard, name masking, audit content (10 tests). Data-quality findings counted and ranked per run. |
| **Manage** | Approval gate blocks release until risks are cleared. Fallback on model failure. Audit log supports review after the fact. Feedback and incident steps (§6). |

The NIST Generative AI Profile (AI 600-1) risks most relevant here are **confabulation** (R1), **data privacy** (R3) and **human-AI configuration**, including automation bias (R5).

## 5. ISO/IEC 42001 Annex A mapping (by control area)

| Area | How it shows up here |
|---|---|
| A.2 Policies related to AI | Intended-use statement enforced in the app, readout and model instructions |
| A.4 Resources for AI systems | Model, prompt version and tooling recorded in every audit entry |
| A.5 Assessing impacts of AI systems | Impact on individuals assessed; evaluation of people ruled out of scope (§1–2) |
| A.6 AI system life cycle | Versioned prompt, automated tests, documented design decisions (`docs/architecture.md`) |
| A.7 Data for AI systems | Synthetic data only; input files hashed for provenance; data sent to the model minimized |
| A.8 Information for interested parties | Readers see which writer produced the narrative, whether names were masked, and the intended use |
| A.9 Use of AI systems | Human approval required; reviewer identity and acknowledgements logged |
| A.10 Third-party relationships | The model is an external API: only pseudonymized, computed facts are sent; a real deployment would confirm the vendor's data-retention terms and use the company's approved account |

## 6. Feedback and incidents

1. Anyone who finds an error in an approved readout reports it to the approver named on it.
2. The approver finds the run in `outputs/audit_log.jsonl` by run ID and checks the input hashes against the source files.
3. If the cause is the model (R1), the prompt is revised and `PROMPT_VERSION` bumped; if the data (R2), a QA check is added; if the process (R5), the gate is tightened.
4. A corrected readout is issued under a new run ID, with the correction noted.

## 7. Known gaps and next steps

- [ ] Detect names in free text (e.g. a named-entity pass) instead of masking only known owners
- [ ] A small evaluation set to score narrative accuracy and tone across prompt versions
- [ ] Tamper-evident audit storage (the log is a local append-only file today)
- [ ] Retention rule for audit entries and generated readouts
- [ ] Role-based access: preparer vs. approver

Related: [ai-governance-playbook](https://github.com/jinyeong-park/ai-governance-playbook)
