# F37 SL-C3 event count (FOMC part)

| Field | Value |
|---|---|
| Verdict | VERIFIED (FOMC part; CPI and payrolls still need the TR Q14 probe) |
| Plan line(s) | P12 PLAN:1511, 1196 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

How many FOMC events per year does the static calendar hold?

## Answer

Eight regularly scheduled meetings a year plus unscheduled ones (2025: eight plus an August notation vote; 2026: eight). The calendar page gives dates, not statement release times, so announced_at needs each statement's release time. CPI and payrolls stay with the TR Q14 probe.

## Sources (official only, unless labelled)

1. https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
   - Quote (words: 15): "The FOMC holds eight regularly scheduled meetings during the year and other meetings as needed."
   - Accessed: 2026-10-23

## What it changes in the plan

SL-C3 (P12 PLAN:1196): take announced_at from each statement's release time, not from the calendar page.
