Failed native tests could spend minutes rendering call-argument reprs and leave trader-test unreachable. The shared pytest command builder now adds `--tb=short`, with controls for the Docker command and both native parts.

Current main was merged and the ledger append conflict resolved before qualification. The exact tested PR head is `379d2f3a538e2512d32a4bdfe16f6942f6ab1541`; the later ledger lessons are preserved and no Python code changed during integration.

- Pre-gate: GREEN on this head; leg A not required by the tool.
- Qualifying Linux Docker B, all affected tests plus every runner-reference test (11 paths): `{'passed': 2184, 'skipped': 1}`.
- Qualifying native trader-test B, same scope and source: `{'passed': 2185}`.
- Both original receipts: `PROVEN_CLEAN_AND_UNCHANGED`. The one Docker-only skip is the latency acceptance that is judged natively.
- Mutation proof: deleting the flag makes both existing controls fail (2 failed); diagnostic mutation source only, never for merge.

Canonical evidence: `.cache/integration/pr213-20261123/qualification.json`, `.cache/integration/receipts/{QUAL,NATIVE}-PR213-CURRENT-20261123-B.*`, and `.cache/integration/run-logs/pr213-20261123/`.

This is focused qualification. The ONE FINAL TRAIN whole gates and integrated review remain required before merge; no phase acceptance or deployment is claimed.
