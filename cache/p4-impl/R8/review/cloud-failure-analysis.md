# R8 cloud gate run-0003 failure classification — 2026-10-19

**RED remains the recorded verdict. All 334 non-ledger findings have the same filesystem
root cause; no separate R8 failure was found in this run.** This classification does not
complete R8 acceptance or turn the gate GREEN.

Source: `.cache/linux-gate/P4-R8-cloud/run-0003/{summary.json,failures.json,pytest-A.log,
pytest-B.log,tools.log}`, HEAD `ccaa7fadfe0f369c25caf59d315a1683c5999a7e`.

Each pytest leg recorded 20,981 passed, 124 failed, 48 errors, 3 collection errors and
115 skipped. Across both legs, failures.json has 350 entries:

| Classification | Entries, both legs | Evidence |
| --- | ---: | --- |
| Existing ledger-owned Windows failures | 16 | Exact `(id, kind, leg, fingerprint)` matches to scripts/linux_ledger.json; 5 failures and 3 collection errors per leg, missing pywintypes/win32 imports. |
| New store failures/setup errors | 330 | 328 explicitly report VOLUME_NOT_LOCAL_DISK on overlay mounted at /scratch. The other2 are the child-watchdog expected OPENED versus REFUSED VOLUME_NOT_LOCAL_DISK. |
| New Hypothesis fixed-seed wrappers | 4 | Seeds1 and2 in both legs replay store tests and include the same overlay refusal; they are consequences of the store failures. |
| Other new failures | 0 | Every non-ledger entry was classified. |

Thus each leg adds119 failed cases and48 setup errors beyond the ledger. All332 direct
overlay messages plus the2 child-watchdog refusals arise from the store's safety precheck,
before the intended database behavior can run. `child_writer._try_open()` catches the
StoreError and prints REFUSED, explaining the two abbreviated assertion failures.

`require_local_disk()` correctly rejects a container overlay for SQLite WAL under
DB-01/DB-09/DB-10. Git object comparison proves `src/trader/store/volume.py`,
`src/trader/store/store.py`, `tests/unit/store/test_child_watchdog.py` and
`tests/unit/scaffold/test_hypothesis.py` are byte-identical to baseline `f5e474cf`.
No baseline test rerun was needed to establish that R8 did not change this precheck.

The tools leg passed ruff check/format, all20 import contracts and lock verification.
Its6 mypy diagnostics are the existing Windows-vault ledger entries. No new risk test
failure appears in the gate's failure list.

Latest user direction, relayed by the lead: stop cloud disk investigation, continue the
same chunk-B task and record R8's incomplete acceptance; defer the filesystem-dependent
gate to the laptop/router environment. No disk provisioning, product/test/ledger edit or
additional test run was performed for this classification. The lead is updating the
existing HANDOFF and user-decision record; this reviewer did not edit HANDOFF.
