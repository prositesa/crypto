## What this is

The learning foundations LE1 (L0 online statistics kernel) and LE2 (L0 learning records and the adaptation manifest), taken out of **Codex's PR #28** (`codex/p11-position-management`, draft, frozen) into a small PR of their own, as the user decided on 2026-10-29 (readme-answers, point 2). **Source and credit: Codex, PR #28.** The first commit (eca181b1c) is a byte-identical copy from a578b26f4; the later commits are listed below so each change is reviewable on its own. PR #28's branch is not touched.

Pure L0 only (`src/trader_domain`), no trader imports, no clock, no I/O, no float in the kernel. No position-management, lab (Phase 12) or other phase 11-16 code.

## Files

- `src/trader_domain/learn_stats.py`, `learn_seq.py` (LE1: winsor, DecayedMoments with Kish weights and three windows, design effect, Newey-West, n_eff, DerSimonian-Laird, shrinkage, bounds, Wilson, fixed-n, CusumState, Siegmund ARL and h, EB e-process with PrPl-EB confidence sequence, e-LOND, normal-mixture ETA; `normal_cdf` stays because PR #28's lab statistics use it, and is now tested)
- `src/trader_domain/learn_records.py`, `learn_adapt.py` (shared `ParamSpec`), `learn_view.py` (LE2: TrainingExample v1, exact shortfall, C1 autopsy, LR-11 loss class, closed AdaptationSet, ChangeRecord, Proposal, classify/apply_change, the PLAN 5.4 rule-state table, m_learn_of, AdaptView)
- `src/trader_domain/learn_vocab.py` (the LE0 closed enums these import; no config keys)
- `src/trader_domain/lab_vocab.py`: only the strict record base LE1/LE2 import, a strict subset of PR #28's module, so that branch only appends when it lands
- `tests/unit/learn/**` (property files 1 and 2 of the plan's 3; `support/sizes.py` sizes the seeded worlds by the loaded Hypothesis profile; `test_learn_static.py` is the plan's "no float, math, random, uuid or time" rule)

`learn_adapt.ParamSpec` is a different class from `trader_safebox.venues.common.ParamSpec`; nothing here imports the safe box.

## Changes after the verbatim copy (each its own commit)

Round 1:
1. **lab_vocab subset + its own tests** (`test_record_base.py`).
2. **Worlds per plan section 8**: `random.Random(seed).random()` with SHA-256-derived integer seeds.
3. **Real hash-seed determinism**; inline Fraction oracles for PrPl-EB and lambda; `CUSUM_CLIP_RATIO` named; ln(2/alpha), ln(1/level) memoised (kernel fingerprint identical with PR #28's file).
4. **L7 symbol throttles are a sparse map** (plan 3.1).
5. **Freeze tests assert the refusal itself** (LM30 killed).

Round 2 (review findings):
6. **Rule states follow PLAN 5.4 exactly** (`RULE_STATE_TRANSITIONS`): THROTTLED recovers straight to ACTIVE (a gated LOOSEN; round 1 refused it), OFF only to PROBATION or RETIRED (round 1 accepted OFF->THROTTLED), RETIRED is final. A pair outside the table classifies as LOOSEN and is refused. A STATE change carries the exact factors of its states. Only a throttle in force (m < 1, not expired) can be shortened. A promoted challenger leaves its lineage's challenger list (an empty list is not listed). The duplicate change-id check in apply_change was unreachable (SHA-256 fixed point) and is removed; the manifest still refuses a repeated change id.
7. **VWAPs bound to the legs**: `ExecutionRecord.entry_vwap/exit_vwap` are exact ratios equal to `fill_vwap` (quantity-weighted for linear, coin-volume weighted for inverse contracts).
8. **Every apply_change refusal and record binding tested**: the HUMAN undo/restore exception, clock order, regime one level, stale old values, exact 14 days / 20 percent / +50 percent boundaries, version identity, parameter directions, manifest order, distinctness and ancestry, champion incumbent and lineage, the TrainingExample bindings and exclusions, C1 strict thresholds and UNKNOWN regimes, LE1 floors, clamps and guards, CUSUM `S > h`, discovery at `E >= 1/alpha`, and "one observation never crosses ANY h" at all three design detectors.
9. **World sizes follow the loaded Hypothesis profile** (house rule of `tests/unit/risk/strategies.py`): the AR-P-04 exit `--hypothesis-profile=thorough` now selects 4,000 repetitions and both ARL0 2,000 OFF detectors (round 1 needed `HYPOTHESIS_PROFILE=thorough`); a nested collection proves it. The EB null is watched for 500 observations at the thorough exit; the gate keeps 100 (sized from the measured cost, plan 14 and 18).
10. **Static rule** `test_learn_static.py` over every `src/trader_domain/learn_*.py`.

## Checks (observed)

- Windows .venv: `tests/unit/learn` 416 passed; ruff check and format clean; mypy --strict clean (22 files).
- Linux runner `linux_gate.py pytest --leg B`: `tests/unit/learn` 416 passed (pytest step 14.1 s); one broad run of `tests/unit/learn tests/architecture tests/unit/scaffold/test_hypothesis.py`: 1661 passed, 0 failed, 0 skipped (641.3 s).
- Thorough exit on Windows (`--hypothesis-profile=thorough`, no variable): `test_worlds.py` 13 passed in 1214.6 s (EB null 4,000 x 500, both OFF detectors, THROTTLE at 4,000).
- Mutations (scratch copies, Windows): round 1, 30 unique mutants: 29 KILLED, 1 equivalent survivor (`LM03-min`); the first PR text said "31 mutants, 30 killed", which counted 31 outcomes for 30 mutants. Round 2 at 14a33ea01: 173 mutants (the 30 planned ones, the reviewer's 85, 58 new), 172 KILLED, 1 SURVIVED (`LM03-min`, equivalent: the manifest is revalidated and every factor is bounded by type and by its discrete set). Tables: `.cache/claude-85437152/p7-p10/LE-0-extract/` and `round2/`.
- The lead's gate (`linux_gate.py gate --label LE1/LE2`, plus arm64) has NOT been run here.

## Needs outside this PR

- The arm64 spot list (`scripts/linux_gate.py` `ARM64_SPOT_TESTS`, pinned with its count 47 in `tests/unit/scaffold/test_linux_gate.py`) should gain `tests/unit/learn/test_seq.py`, `tests/unit/learn/test_adapt.py` and `tests/unit/learn/test_records.py` (count 50) for the plan's arm64 leg; left to the gate owner.
- No import-contract or scope row is needed: L0 modules are already covered by AR-D-01-L0.

## Open

- Challenger registration (adding a version to `challengers`) has no change payload yet; it is LE13's (Champion/Challenger, Phase 16). Promotion of a registered challenger works now.
- PROBATION->THROTTLED (a 5.9 demotion during a LIVE probation) and ACTIVE->PROBATION are not 5.4 rows and are refused until the owning task (LE13/LE10) adds them with tests.
- Core Class S / AdaptActivator, real gate, history and UID checks remain open (plan LE2 clarification, LE0/LE5).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
