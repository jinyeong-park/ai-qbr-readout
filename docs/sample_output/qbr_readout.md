# Q4 2026 QBR Readout: Sales & Retail Ops Program Portfolio

**As of 2026-12-08** · Status: **DRAFT (not yet reviewed)** · Narrative: Rule-based (no API key)

## Headline
3 of 8 milestones are complete; 3 are Red and 1 Amber based on actual dates.

- [P-02] Demand Forecast Process Redesign: open, 38 days past planned Oct 31. Reported Green.
- [P-03] International Expansion - Mexico: open, 37 days past planned Nov 01. Reported Amber.
- [P-05] Allocation Tool Upgrade (Anaplan): open, 18 days past planned Nov 20. Reported Amber.
- 2 programs reported Green are behind plan: [P-02], [P-06].

## Decisions and help needed
1. Approve one-time IT contractor budget so the Anaplan patch can be tested before the freeze (P-05)
2. Name an owner for International Expansion - Mexico [P-03].

## Portfolio health
| Status | Milestones |
|---|---|
| Complete | 3 |
| Red | 3 |
| Amber | 1 |
| Green | 1 |

## Program status
| ID | Program | Owner | Milestone | Reported | Actual (from dates) | Evidence |
|---|---|---|---|---|---|---|
| P-01 | New Retailer Onboarding (West Region) | Maria Chen | EDI integration live | Green | Complete | Done Oct 14, on time |
| P-02 | Demand Forecast Process Redesign | David Kim | New forecast cadence adopted | Green | **Red** | Open, 38 days past planned Oct 31 |
| P-03 | International Expansion - Mexico | UNASSIGNED | Distributor contract signed | Amber | **Red** | Open, 37 days past planned Nov 01 |
| P-04 | Partner Onboarding Playbook | Priya Patel | Playbook v1 published | Green | Complete | Done Nov 13, on time |
| P-05 | Allocation Tool Upgrade (Anaplan) | Tom Rivera | UAT complete | Amber | **Red** | Open, 18 days past planned Nov 20 |
| P-06 | Retail Data Feed Automation | Sara Lopez | Automated weekly sell-through feed | Green | **Amber** | Open, 7 days past planned Dec 01 |
| P-07 | Canada Returns Process Standardization | James Park | New returns SOP rolled out | Green | Complete | Done Oct 21, 21 days late |
| P-08 | QBR Reporting Automation | Maria Chen | Automated QBR draft in production | Green | Green | On plan for Dec 15 |

## Top risks
- **[P-02] Demand Forecast Process Redesign** (Red): Open, 38 days past planned Oct 31. Finance sign-off on new input template still pending.
- **[P-03] International Expansion - Mexico** (Red): Open, 37 days past planned Nov 01. Legal review of distributor terms running long.
- **[P-05] Allocation Tool Upgrade (Anaplan)** (Red): Open, 18 days past planned Nov 20. Vendor patch required before UAT can close; IT capacity constrained.
- **[P-06] Retail Data Feed Automation** (Amber): Open, 7 days past planned Dec 01.

## KPIs (latest reported month)
| ID | KPI | Month | Target | Actual | Prior | Met? | Trend |
|---|---|---|---|---|---|---|---|
| P-01 | Retailer onboarding lead time | 2026-12 | 30 days | 33 days | 36 | No | improving |
| P-02 | Forecast accuracy | 2026-12 | 85 % | 82 % | 80 | No | improving |
| P-05 | Allocation cycle time | 2026-11 ⚠️ latest missing | 5 days | 7 days | 7 | No | flat |
| P-06 | Manual report hours per week | 2026-12 | 4 hours | 9 hours | 10 | No | improving |
| P-07 | Return processing time | 2026-12 | 7 days | 6 days | 7 | Yes | improving |

## Open actions (from meeting notes)
- 2026-10-07: David Kim to send the new forecast input template to Finance by Oct 14 (P-02)
- 2026-10-07: Tom Rivera to confirm UAT scope with the Anaplan vendor (P-05)
- 2026-11-04: Maria Chen to find a new owner for the Mexico program (P-03)
- 2026-11-04: Priya Patel to publish playbook v1 by Nov 15 (P-04)
- 2026-12-02: David Kim to walk Finance through the new input timeline (P-02)
- 2026-12-02: Sara Lopez to report first-month hours saved from the automated feed (P-06)

---
## Review log
*Intended use: Summarize program and milestone status for leadership review. Not for evaluating, ranking or making decisions about individual people.*

Run `bfe6c1bb6fa6` · Narrative: Rule-based (no API key) · Prompt summary-v1

✅ Every number in the narrative matches the source data.

Data quality findings (10):
- E-01 · High · Status mismatch · P-02: Reported Green, but dates say Red (Open, 38 days past planned Oct 31) (program_tracker.csv row 3)
- E-02 · High · Missing owner · P-03: 'International Expansion - Mexico' has no named owner (program_tracker.csv row 4)
- E-03 · Medium · Status mismatch · P-03: Reported Amber, but dates say Red (Open, 37 days past planned Nov 01) (program_tracker.csv row 4)
- E-04 · Medium · Missing KPI value · P-05: Allocation cycle time has no actual for 2026-12 (kpi_monthly.csv row 10)
- E-05 · Medium · Status mismatch · P-05: Reported Amber, but dates say Red (Open, 18 days past planned Nov 20) (program_tracker.csv row 6)
- E-06 · Medium · Status mismatch · P-06: Reported Green, but dates say Amber (Open, 7 days past planned Dec 01) (program_tracker.csv row 7)
- E-07 · Medium · Late completion reported Green · P-07: Milestone finished 21 days late but stayed Green (program_tracker.csv row 8)
- E-08 · Medium · Notes contradict tracker · P-07: Blocker logged in notes while tracker says Green: "Canada returns training for regional teams slipped because the trainer was out (P-07)" (2026-10-07_ops-review.md)
- E-09 · Low · Duplicate row · P-07: Return processing time for 2026-12 appears twice (kpi_monthly.csv row 17)
- E-10 · Low · Duplicate row · P-08: Exact duplicate of an earlier tracker row (program_tracker.csv row 10)
