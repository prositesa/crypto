## What this is

The learning foundations LE1 (L0 online statistics kernel) and LE2 (L0 learning records and the adaptation manifest), taken out of **Codex's PR #28** (`codex/p11-position-management`, draft, frozen) into a small PR of their own, as the user decided on 2026-10-29 (readme-answers, point 2). **Source and credit: Codex, PR #28.** The first commit (eca181b1c) is a byte-identical copy from a578b26f4; the later commits are listed below so each change is reviewable on its own. PR #28's branch is not touched.

Pure L0 only (`src/trader_domain`), no trader imports, no clock, no I/O, no float in the kernel. No position-management, lab (Phase 12) or other phase 11-16 code.

## Files

- `src/trader_domain/learn_stats.py`, `learn_seq.py` (LE1: winsor, DecayedMoments with Kish weights and three windows, design effect, Newey-West, n_eff, DerSimonian-Laird, shrinkage, bounds, Wilson, fixed-n, CusumState, Siegmund ARL and h, EB e-process with PrPl-EB confidence sequence, e-LOND, normal-mixture ETA)
- `src/trader_domain/learn_records.py`, `learn_adapt.py` (shared `ParamSpec`), `learn_view.py` (LE2: TrainingExample v1, exact shortfall, C1 autopsy, LR-11 loss class, closed AdaptationSet, ChangeRecord, Proposal, classify/apply_change, m_learn_of, AdaptView)
- `src/trader_domain/learn_vocab.py` (the LE0 closed enums these import; no config keys)
- `src/trader_domain/lab_vocab.py`: only the strict record base LE1/LE2 import (LabModel, Ref, Nanoseconds, RawDecimal, RecordDecimal, INT64_MAX), a strict subset of PR #28's module, so that branch only appends when it lands
- `tests/unit/learn/**` (property files 1 and 2 of the plan's 3)

`learn_adapt.ParamSpec` is a different class from `trader_safebox.venues.common.ParamSpec`; nothing here imports the safe box.

## Changes after the verbatim copy (each its own commit)

1. **lab_vocab subset + its own tests** (`test_record_base.py`): canonical bytes and digest against hand-written bytes, the strict JSON reader, strict fields, inclusive bounds, the 4096-character allocation bound, native-tamper revalidation.
2. **Worlds per plan section 8**: `random.Random(seed).random()` with SHA-256-derived integer seeds instead of PR #28's SplitMix64 (a Phase 12 module). Gate sizing measured (plan 14/18): the gate runs the THROTTLE Siegmund check and the EB null at 400 repetitions; the two ARL0 2000 OFF detectors (about 50 s per leg) run with 4000 repetitions under the repository's thorough profile (`HYPOTHESIS_PROFILE=thorough`), defined only there because a gate skip is RED. Their h values stay pinned by the golden table.
3. **Real hash-seed determinism**: the PR #28 children ran with `-I`, which implies `-E` and drops `PYTHONHASHSEED`. They now run like the risk/brain determinism tests (`-s -P -B`, seed and source path only), prove the seed applied, and reproduce one golden over every LE1 kernel (`support/kernel.py`) for the arm64 leg. The PrPl-EB golden is now also recomputed inline from exact Fractions, and lambda is checked against exact prefix moments over 80 steps (catches LM17). `CUSUM_CLIP_RATIO` names `inv.learn.cusum_clip_ratio` (class C, 0.5). ln(2/alpha) and ln(1/level) are memoised: same bits (kernel fingerprint identical with PR #28's file), EB update about 183 to 75 us on the laptop.
4. **L7 symbol throttles are a sparse map** (plan 3.1: TIGHTEN "add", release by expiry only). The copy refused to throttle a symbol not already listed and made m_learn UNKNOWN for every unlisted symbol. Now an absent or expired throttle is factor one, the first throttle is added in canonical order, a stale old value and a no-op entry are refused, and every per-symbol LOOSEN or shortening stays refused. Missing cell or execution scope stays UNKNOWN. Tests for m <= 1 at every payload boundary (LM02), discrete bound factors (LM03), and a property over any factor on a 0.01 grid up to 3.
5. **Freeze tests assert the refusal itself**: with the unreadable-freeze guard removed (LM30) the record's field validation still matched `match="freeze"`; now LM30 is killed.

## Checks (observed)

- Windows .venv: `tests/unit/learn` 204 passed; ruff check and format clean; mypy --strict clean on the 7 sources and 13 test files.
- Linux runner `linux_gate.py pytest`: leg B `tests/unit/learn` 204 passed (12.5 s); leg A 204 passed (14.4 s).
- Linux runner, one broad leg B run of `tests/unit/learn tests/architecture tests/unit/scaffold/test_hypothesis.py`: 1449 passed, 0 failed, 0 skipped (657.1 s).
- Windows `tests/architecture`: 1234 passed, 1 failed (`test_native_fixture_uses_the_pinned_plugin_and_its_own_complete_product_mirror`, a CRLF byte comparison); the same test fails the same way on an origin/main copy on Windows and passes on Linux, so it is pre-existing and Windows-only.
- Mutations on a scratch copy: 31 planned and extra mutants; 30 KILLED; `LM03-min` (remove the defensive `min(1, ...)` in m_learn_of) survives as an **equivalent** mutant: the manifest is revalidated and every factor is bounded by type (LM02 killed) and by its discrete set (LM03 killed). Table: `.cache/claude-85437152/p7-p10/LE-0-extract/`.
- The lead's gate (`linux_gate.py gate --label LE1/LE2`, plus arm64) has NOT been run here.

## Needs outside this PR

- The arm64 spot list (`scripts/linux_gate.py` `ARM64_SPOT_TESTS`, pinned with its count in `tests/unit/scaffold/test_linux_gate.py`) should gain `tests/unit/learn/test_seq.py`, `tests/unit/learn/test_adapt.py` and `tests/unit/learn/test_records.py` for the plan's arm64 leg; left to the gate owner because Codex's lanes edit that list.
- No import-contract or scope row is needed: L0 modules are already covered by AR-D-01-L0.

## Open

- `ExecutionRecord.entry_vwap` / `exit_vwap` are recorded as given and not bound to the legs (a VWAP can be a recurring ratio); LE4's recorder should bind or derive them.
- Core Class S / AdaptActivator, real gate, history and UID checks remain open (plan LE2 clarification, LE0/LE5).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
