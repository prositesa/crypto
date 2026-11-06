IMAGE controls previously checked thirteen router inputs and missed seven source files, eight COPY targets/aliases and the SafeBox artifacts. Current runs now require a V2 manifest that binds an actual Git archive to the existing B10 context producer. The native census receives all twenty router targets/aliases and all seven SafeBox artifacts. Historical V1 receipts remain readable in their original scope.

The Finding31 change owns only scripts/container_checks.py and tests/unit/deploy/test_container_checks.py, plus HANDOFF. This draft inherits the unmerged SafeBox Role/PR48 stack through PR131. Its full diff against main therefore includes those dependencies. It is not ready for auto-merge; the parent stack, current-main integration and affected input qualification must close first.

Validation on source 9b4325a6747f5cbc7864d879230ec82f219fc55d:

- Ruff, format and strict mypy pass on both owned files.
- First new/affected Linux x86 run: 44 passed, no skips/deselections. All 2354 Git/archive/worktree files stayed exact before and after; owned containers were absent afterward.
- Actual input check used the retained four locked ARM wheels and full captured source: 28 context files and 27 COPY entries. It refused six changed, forged, extra or hardlinked inputs, including a forged matching context checksum.
- One independent integrated source review is closed with no blocking findings.

Evidence is under .cache/p6-full-closure/image-input-identity-20261106/, including V2_TERMINAL_QUALIFICATION.json and the independent review. Native units parse the new Root probe; they do not execute its new native census. Native ARM IMAGE/full controls, PR135's additional context input, current gates, verified merge, release/deployment and whole Phase5/6 acceptance remain open.
