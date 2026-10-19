# Independent R8 review (2026-10-19)

Read-only review of the recovered implementation, coordinated under the existing chunk-B
claim. No tracked file was edited by this reviewer; reproductions live in this directory.
The parent is adding regressions and fixes while this review proceeds, so the reproduction
script's original-defect assertions will begin failing as those fixes land.

## Confirmed findings

1. **GUARD automatic releases omit the five-trade resume brake.** `_clear_guard()` removed a
   daily/drawdown/fast guard trip and emitted an audit/notice without assigning
   `resume_remaining=policy.resume_trades` or `resume_multiplier=policy.resume_multiplier`.
   Reproduction: LIVE daily guard latch on, then fresh facts off; no trip remains and
   `resume_remaining` is zero. P4 D-06 and Amendment 4 require 0.5 for the next five closed
   trades after any release. Reuse common release effects without allowing core to release
   guard trips independently of facts.

2. **A fast guard latch fails to reset the global fast ladder.** `_engage()` uses only
   `scope.kind is AGGREGATE` to decide `reset_fast`. A venue fast latch therefore leaves
   `WorkingLimits.fast=.10` and describes only a VENUE step reset. Current si-design G17,
   line 641, explicitly says "the fast latch resets the fast ladder"; the same paragraph
   separately says venue data/daily/drawdown stops reset that venue's three ladders.
   Express a fast-only reset separately; resetting every venue's three ladders would
   violate the same scope requirement.

3. **A drawdown resume establishes an HWM from estimated equity.** Start200, fresh169
   with positions open engages DRAWDOWN. At the 24 h boundary estimated400 with positions
   flat passes `resume()`, whose unconditional `ledger.rebase()` sets HWM_NAV=2. The next
   fresh169 observation raises another DRAWDOWN and FLATTEN with no new loss. The existing
   stale-equity invariant only protects `NavLedger.mark()`. A rebase must wait for fresh
   marked equity; continuing to block is appropriate while equity is estimated.

4. **Zero equity makes the next UTC-day observation throw.** Equity zero is a valid
   `RiskObservation` and valid `NavLedger.mark()`. A zero-equity day transition constructs
   `DayLedger(start_nav=0)` and then `_pending_working()` calls `reset_working()` and
   `day.loss()`, which throws `StateError("day-start NAV is positive")`.
   Make zero day-start NAV fail closed without dividing by zero or interrupting the
   transition. A zero-equity account must not resume; the existing `rebase()` refusal
   remains useful.

5. **Legitimate withdrawal of profits is rejected when reference capital reaches zero.**
   Start200, mark300, flow(-250) leaves equity50 and reference capital-50 but fails
   validation because `reference_capital > 0`. Current mv-design 4.4, lines372-374:
   "A flow F (deposit, withdrawal, venue activation, venue removal) changes U by F / NAV
   and R by F, and never changes NAV, drawdown or R − E." P4 Amendment4 line1570 likewise
   defines reference as GO LIVE equity plus deposits minus withdrawals. No restriction
   forbids withdrawing profits. Keep initial capital positive but permit the later signed
   reference; never clamp/rebase R because that violates R-E invariance.

6. **A delayed earlier win erases a later loss.** `_consume_outcomes()` sorts only the
   incoming batch; persistent state keeps IDs, counters and last loss but no chronological
   history. Win closed NOW+1 and loss closed NOW+2 in one batch yield consecutive_losses1
   and one `LastLoss`. Deliver the loss first, then the earlier win in the next observation:
   the result is consecutive_losses0 and no LastLoss. This defeats both the streak stop
   and the reentry cap without changing any actual trade. Preserve/replay the ordered
   outcome history or explicitly refuse a backwards outcome as fail closed; do not silently
   mutate counters using arrival order. R6 `reentry_clip()` and RK-54 expressly require a
   **later** nonnegative closed trade to clear a loss.

7. **Public daily release accepts time earlier than the latest state.** Valid path: day0
   LIVE daily latch; `mirror_guard(...now_ns=2*DAY_NS+100)` advances `last_observed_ns`
   while leaving day0. Calling `release_daily_latch(...now_ns=DAY_NS)` releases the latch
   using stale time and sets day1 while last_observed remains day2. Reject backwards
   corrected time consistently with `evaluate_trips()` and direct `resume()`.

## Validation of original implementation

`PYTHONPATH=src:. .cache/cloud-runtime/venv/bin/python
.cache/p4-impl/R8/review/repro_review.py` confirmed findings1-5 together. Finding6 was then
confirmed separately because parent fixes had already made the original finding1 assertion
fail. The observed output before any fix was:

```
F1: GUARD daily clear resume_remaining=0 (required 5)
F2: GUARD fast latch working.fast=.10; no global-fast reset described
F3: stale400 resumes/rebases HWM2; fresh169 causes a second FLATTEN without a new loss
F4: zero-equity midnight raises StateError day-start NAV is positive
F5: withdrawing250 from300 (leaving50) fails: ValidationError
chronological: losses 1 loss_history 1
delayed earlier win: losses 0 loss_history 0
before: 0 True 172800000000100
after stale release: 1 False 172800000000100
```

No full SI0 test/gate was repeated. Reviewed human-only authorization requires
HUMAN_SAFEBOX plus matching kind/scope/date and protects against receipt reuse across new
trips. No additional actor-matrix defect was confirmed within the typed public contract.
