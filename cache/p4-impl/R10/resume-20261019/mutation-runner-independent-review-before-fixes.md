# R10 mutation runner independent read review — initial freeze

Reviewer: `/root/venues_review`, same canonical R10 claim, 2026-10-19.

Scope: read the complete four runner files, their design/static receipt, the existing R9 `parse_junit` and `classify` bodies, relevant Linux gate mount/environment/timeout functions, and v4 catalogue structure/selectors. No prepare, image lookup, Docker command, baseline, mutant, router operation, source edit, or sync was performed.

Reviewed runner freeze:

| File | SHA256 |
|---|---|
| run_r10_mutations.py | 3eb2d256d332cc1ce1a1a08f45d3a38826d66e4b7280f380d97a163d48f033ac |
| r10_mutation_exec_common.py | 92eda0a9aea339e652eb961c52c440b52ed75189f89c3a0ec73c5236382784c0 |
| r10_mutations_inner.py | 60ff18fdeaac776452ac901cad4d7e551853868910ada3e5933653a3a300257a |
| r10_mutation_pytest.py | 79a356acd95e0854c97af2c2aa3c7ed922c4e96147058e0711f13957ce10a046 |
| r10-mutation-catalogue-design-v4.json | 56f1b80198f88bdcec5540bda06ef2ca95f188ec3cc2abc37a735a3dc5495331 |

## Findings requiring closure before execution

1. `r10_mutations_inner.command` uses `subprocess.run(timeout=...)`, which terminates only its immediate child. A D3 child started by pytest can survive a per-selector timeout while the runner restores the target and proceeds to another mutant. Kill and drain the full isolated Linux process group before restore/continuation, or stop the container before any further mutant. A timeout remains infrastructure failure and receives no kill credit. This is a source-level reachable timeout defect; no timeout experiment was run.
2. Host `run` reads `results.json` with unguarded `json.loads` inside its `finally`, before creating `host-receipt.json`. The current checkpoint writer truncates and writes the same file. An outer kill during a write can leave malformed JSON, raise from this finalizer and lose the explicit host timeout/error receipt. Atomically replace mutable checkpoints and independently catch missing/malformed inner output, so the host receipt is still emitted. Do not reinterpret a partial report as acceptance.
3. Child source-path and on-disk SHA checks do not exclude reading a timestamp-valid stale `.pyc`; `dont_write_bytecode` prevents writing only, and the private inventory excludes `__pycache__`. Make private source/test bytecode absence explicit before every target import/pytest child, with inherited no-write settings for descendants. No actual stale bytecode was observed; this closes a proof gap in mutant execution identity rather than a demonstrated production defect.

The runner owner accepted the first two findings and will submit one coordinated ignored-file patch plus new hashes. No existing result was relabeled.

## Checks with no blocker found

- Canonical `/src` and frozen `/harness` bind mounts are read-only; `/work`, `/scratch`, `/tmp` are disposable tmpfs and evidence has a new exclusive directory. Existing gate settings supply Linux/amd64, uid1000, memory bounds, no network and no image pull. An explicit existing image ID is checked against Docker inspection only during separately authorized execution.
- Bundle hash, all harness hashes, actual catalogue hash, complete canonical before/after hashes, and row base/scoped replacement/full-mutant hashes are linked. An explicit subset cannot claim a full catalogue. Current catalogue has 58 rows, 56 runnable and two reviewed equivalents with zero kill credit, and 45 unique runnable selector sets.
- All unique selected baseline groups complete before the first source mutation. A zero-exit baseline must contain tests, have complete runtime/collection proof and no unexpected skips. Mutants must preserve collected node IDs and R9 JUnit case/skip inventories.
- The classifier extraction preserves the two R9 function bodies exactly. Automatic candidates require exit1, assertion-only failures, no errors and a matching green baseline; syntax/import/runtime/timeout/inventory faults receive no kill credit. Candidate kills still require independent inspection against the cited primary oracle. `mutation_acceptance_complete` remains false.
- Pytest children deliberately omit `-I`, honor explicit `PYTHONHASHSEED=1`, controlled `/work/src:/work` `PYTHONPATH`, UTF8 mode and the gate Hypothesis profile. D3's own hash-seed children therefore retain their intended environment. Target modules are imported from the private tree and rechecked after pytest.
- Each scoped edit is restored in `finally`, and all non-generated private source/test/fixture bytes are compared after each baseline/mutant and in finalization. Canonical bytes are compared by the host and inner runner.
- Current Git inventory includes all 279 catalogue-pinned inputs; independent read-only SHA256 comparison verified all 279 against catalogue v4, with zero mismatches. A read-only ignored-path enumeration found 378 ignored src/tests paths, all generated cache/bytecode; **zero ignored non-generated source/test/fixture files were omitted**. Unioning a strict complete src/tests walk with Git inventory would preserve the earlier R9 contract when future ignored fixtures appear, but there is no observed current fixture omission.

## Limits and next step

This review is not runtime acceptance. No actual image, offline editable installation, green baseline, mutation result, process-group cleanup or restore fault injection has been exercised by the reviewer. Re-read the owner's narrow patch, freeze its new hashes, then root may prepare a separately reviewed immutable bundle and authorize runtime execution. Whole R10, primary-oracle dispositions and R11 persistence wiring remain separate obligations.
