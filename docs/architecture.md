# Architecture notes

## Principle: split work by what each part is good at

| Part | Owns | Never does |
|---|---|---|
| Python (ingest, analyze, QA) | Parsing, dates, status rules, KPI math, consistency checks | Write prose |
| Claude (report) | Headline, summary bullets, leadership asks | Calculate or invent numbers |
| Person (review gate) | Acknowledging findings, signing off | Re-type the report by hand |

## Status rules (`analyze.derive_schedule`)

For each milestone, as of the report date:

- **Complete**: has an actual date (late completions are kept and flagged)
- Open milestones: slip = (later of forecast date or today, if already past plan) − planned date
  - slip ≤ 0 → **Green**
  - 1–14 days → **Amber**
  - more than 14 days → **Red**

Thresholds live in `analyze.Thresholds` and can be changed per team.

## QA checks (`qa.run_checks`)

| Check | Severity |
|---|---|
| Missing owner | High |
| Reported status two levels better than dates (Green vs Red) | High |
| Reported status one level better | Medium |
| Late completion reported Green | Medium |
| Unreadable date or status | Medium |
| Missing KPI value | Medium |
| Blocker in meeting notes while tracker says Green | Medium |
| Duplicate rows (dropped automatically) | Low |

## Accuracy guard (`report.unverified_numbers`)

Every number in the narrative is extracted and compared with the facts the model was given. Anything not found blocks approval in the app and is printed in the readout's review log. This catches the most damaging LLM failure in reporting: a confident, plausible, wrong number.

## Prompting

The model gets a JSON payload of computed facts and a system prompt that requires:
use only given facts, describe health by derived status, cite program ids, return JSON
(`headline`, `summary`, `asks`). If the call fails, the rule-based writer runs instead, so
the pipeline always produces a draft.
