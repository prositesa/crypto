"""Create the numbered request annex once; audit owners update separate cache files."""
from __future__ import annotations

import csv
import hashlib
from pathlib import Path

ROOT = Path.cwd()
REQUEST = ROOT / ".cache/p4-impl/user-improvements-20261019/requested.tsv"
DEST = ROOT / "docs/spec/decision-quality-requirements-2026-10-19.md"
PIN = "6639153033f642f117e11cbc28782424488ae4a98a5839f3a008a3ada6d7158c"

HEADER = """# Decision-quality requirements (user amendment,2026-10-19)

طلب المستخدم إدخال جميع البنود الناقصة في البرمجة، ودمج المكرر وفحص التعارضات.
هذه وثيقة متطلبات وتتبع؛ وجود البند هنا لا يعني أن تنفيذه اكتمل أو نُشر على الراوتر.

The source is the user's numbered list in the existing conversation. The English
rows below are normalized summaries, not verbatim quotations. Original numbering
is retained: there is no supplied36;179 numbered groups cover1–180, and the first
nine groups contain several independently testable obligations. Item10 states the
user's suggested priorities. Never fill the absent number with an invented rule.

## Binding implementation boundaries

- All product runtime, state and dashboard remain on the home CCR2116 Linux
  container. The canonical laptop checkout is development/test/sync preservation.
- The deterministic Risk Engine and user hard limits remain authoritative. AI
  confidence, provider/role weighting, regimes, healthy performance and experiments
  cannot bypass a veto, raise a hard ceiling or authorize a trade. Learned policies
  may tighten activity within the approved envelope; every change is versioned and
  audited. Advisory Risk opinions are distinct from the independent Risk Engine.
- Critical missing, stale, broken or unauthenticated required data means no risk
  increase. Missing optional evidence may reduce conviction only where the validated
  policy expressly allows it. Incomplete-data tests do not authorize guessing.
- Entry, ADD and risk-increasing changes require their applicable gates. Emergency
  reduction, cancellation and protective actions keep their existing safety paths;
  self-critique and unavailable analytical evidence must not block necessary safety.
- Confidence must identify its meaning, horizon, sample support and calibration
  evidence. An AI's self-reported number is not a measured probability. Unavailable
  evidence remains unavailable; no invented funding/OI/liquidation/news facts.
- Returns and promotion use net fees, spread/slippage and funding with explicit
  benchmarks, units, horizon and uncertainty. Avoid double-counting costs.
  Counterfactuals are labeled simulations with execution assumptions and unknowns,
  never asserted historical fills or hindsight evidence of certain profit.
- New strategies and micro-experiments start in Lab/PAPER or a no-money shadow
  comparison. Live capital requires the existing statistical gates, explicit LIVE
  authorization, reconciliation, protection and risk budgets. The request grants no
  permission to learn by gambling. A Challenger must satisfy the added return AND
  drawdown requirement as well as existing promotion gates, with robust validation.
- Growth/protection/aggressive/economical are policy postures inside approved limits.
  Research-only and shadow-policy comparison do not create new execution book modes
  or mix Backtest, Simulation, Paper and Live results. Research-only submits no orders.
- Cooling, clustered-loss stops, resource budgets and hourly/weekday maps require
  documented strategy-specific settings and representative evidence. Examples in the
  request are not selected constants. A mandatory global delay cannot make a stale
  signal eligible or postpone an urgent protective response.
- Provider weighting retains mandatory roles, available official integrations and
  honest missing-provider status. No reweighting can manufacture consensus or replace
  a required independent risk check. The final decision records material dissent.
- Circuit breakers and orderly withdrawal must preserve exchange-side protection,
  reconcile fills/rejects/partial orders, obey order ownership and use tested recovery.
  Reducing weaker positions first is conditional on execution safety and actual risk.
- Continuous review is product behavior on the router, not a new chat automation.
  Tests, original unfavorable receipts and policy history remain retained. Added
  complexity needs demonstrated net benefit or measurable resilience improvement.

## Evidence and sequencing

Status is being audited against actual files and tests in the SAME existing claim.
No row is accepted solely because a plan mentions it. Existing complete checks are
reused when their bytes and scope still apply. Missing behavior enters its owning
phase with an explicit acceptance condition; current R10 acceptance is unfinished.
The integration audit must retain partial subrequirements rather than label an entire
group complete after finding one related field. Cross-references preserve every
number when duplicate ideas share a mechanism.

The requested priority is net-cost/funding evaluation; execution/slippage; regime;
retrievable lessons; resilience/circuit breakers; correlation allocation; promotion.
Current verified bottlenecks and unfinished phase gates remain first, consistent with
item180. A requirements registry or documentation change is not executable behavior.

## Numbered requirements

| Original item | Normalized required behavior |
| --- | --- |
"""


def main() -> None:
    raw = REQUEST.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PIN
    rows = list(csv.DictReader(raw.decode("utf-8").splitlines(), delimiter="\t"))
    ids = [int(row["id"]) for row in rows]
    assert len(ids) == len(set(ids)) == 179
    assert set(range(1, 181)) - set(ids) == {36}
    assert not DEST.exists(), "never overwrite an existing reviewed annex"
    table = "".join(f"| {int(row['id'])} | {row['requirement']} |\n" for row in rows)
    with DEST.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(HEADER + table)
    print({"path": str(DEST), "numbered_groups": len(rows), "sha256": hashlib.sha256(DEST.read_bytes()).hexdigest()})


if __name__ == "__main__":
    main()
