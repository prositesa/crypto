# E2 whole P-file dev timing preparation (not executed)

Primary: `.cache/p5-design/PLAN.md:1182`: "Acceptance: P5-E2 GREEN; P-file 1 under 1.5 s at dev."
E2 line1140 identifies the extended `tests/unit/execution/test_oms_properties.py`. Searches of the primary P-file1/timing references found no separate call-only timing metric. ROOT explicitly selected the whole-file interpretation. This helper does not amend the plan.

ROOT may run this helper ONCE on the final immutable archive after the required current-source thorough trials and review:

    C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p5-e2-intent-trade-plan/dev-timing-preparation/run_whole_pfile_dev_timing_v1.py <final-archive> P5-E2-WHOLE-PFILE-DEV-TIMING

The only test command is the archive's official `scripts/linux_gate.py pytest --leg B --label <label> -- --hypothesis-profile=dev --durations=0 tests/unit/execution/test_oms_properties.py`. No selector, warmup, retry, seed, profile/settings/example override, database purge or OP4 thorough run is added. Native dev remains100 examples with its existing database. OP4 participates only because the required timing scope is the whole dev P-file.

Acceptance requires the literal pytest whole-file summary seconds to be strictly under1.5 (1.50 is RED), every collected P-file case passing, no failure/error/skip/deselection, successful official gate process/report, stable official image ID/key and exact manifest/ZIP/source before and after. Gate step seconds and per-test call durations are diagnostic; neither replaces the literal pytest whole-file summary. The helper does not claim whole E2 or Phase5 acceptance.

Evidence goes to `<archive>/<label>/selection.json`, `before.json`, `run.log`, `after.json` and `result.json`. Selection pins the source commit, full manifest/ZIP, gate/conftest/P-file/locks/Dockerfile and source-derived official image tag/key/base. Minimal Docker image ID/architecture/OS/key metadata is captured before and after; no credentials or environment variables are read. The official gate's own summary is linked and hashed.

The helper reserves `<archive>/E2-whole-P-file-dev-timing-v1-reservation.json` exclusively and refuses an existing reservation, output folder or gate label. It never deletes a reservation or overwrites evidence; a failure/interruption requires ROOT diagnosis, not automatic rerun. A changed image derivation, profile or collection shape requires review rather than a silent fallback.

Preparation verification only: Python syntax compilation and seven extracted stdlib parser fixtures (including1.49/1.50 boundary, mixed failures/skips and duplicate summaries). `main`, Docker, official gate and product imports were not executed. `validation-v1.json` is parser/syntax evidence, not timing evidence. ROOT must independently review this orchestration helper before execution.
