# Ignored R10 execution runner: prepared logic, not executed

Files are only in this existing ignored evidence folder. No tracked file was
changed by the runner task. The four Python files were AST-compiled in memory;
no prepare subcommand, image inspection, Docker container, focused baseline or
mutant has been executed. `mutation-runner-static-repaired.json` records current
hashes. Initial four-file bytes and evidence are verified in
`mutation-runner-history/initial-static-0001`.

The current v3 catalogue is historical after the real D2 cluster-order fix.
Root will freeze the remaining D2/D4/P7 tests, run the authoritative gate and
rebuild a reviewed v4-or-newer catalogue first. The runner accepts an explicitly
cited immutable catalogue SHA and actual approved local image ID. It has no
image default, build, download, pull or automatic run path.

## Commands after root's separate execution authorization

Prepare with the loose host launcher, passing the real final catalogue path,
its SHA256 and the actual gate image ID (all placeholders must be replaced):

```powershell
C:/Python314/python.exe -I .cache/p4-impl/R10/resume-20261019/run_r10_mutations.py prepare --catalogue 'FINAL_CATALOGUE_PATH' --catalogue-sha256 'FINAL_CATALOGUE_SHA256' --image-id 'sha256:FINAL_APPROVED_IMAGE_ID'
```

Prepare validates/compiles the exact scoped edits and selectors, verifies the
catalogue's full source/test identity against current bytes, captures the entire
canonical inventory and copies immutable harness/catalogue bytes to a new
`mutation-execution-bundles/bundle-NNNN`. It does not inspect or run an image.
Its output names the bundle and SHA256 of its bundle.json. It extracts the exact
two established R9 `parse_junit` and `classify` function bodies, pins their source
and function hashes, and copies them to r9_classifier.py in the bundle.

Root reviews that bundle. Execute its FROZEN host script, not a newer loose copy:

```powershell
C:/Python314/python.exe -I 'FROZEN_BUNDLE_PATH/run_r10_mutations.py' run --bundle 'FROZEN_BUNDLE_PATH' --bundle-sha256 'REVIEWED_BUNDLE_JSON_SHA256' --image-id 'sha256:FINAL_APPROVED_IMAGE_ID' --per-test-timeout 300 --timeout 21600
```

There is no resume/overwrite operation. Optional prepare --ids creates an
explicitly partial selected run; it cannot claim complete catalogue coverage.

## Identity and isolation

- Canonical identity means every Git tracked file plus nonignored pending
  project file, UNION all src/tests fixture bytes even when ignored, including
  new tests and docs. Generated directories use the exact pinned gate prune
  policy and bytecode is excluded. Git fsmonitor is disabled for
  inventory commands. Missing/linked/nonregular/submodule inputs and accidental
  credential-file inputs are errors, never an empty inventory. Ignored cache,
  generated state and .git contents are not copied. A tracked HANDOFF/docs edit
  during execution intentionally makes the canonical comparison fail; ignored
  router receipts may continue to update.
- Source and the frozen bundle are mounted read-only. Evidence has one dedicated
  writable new run directory. `/work`, `/scratch` and `/tmp` are private tmpfs;
  uid1000, the existing gate memory limit, network none and pull never are used.
  Only exact single-edit targets in `/work` are mutated. No host source is ever
  written, moved, deleted, checked out or reset.
- The actual existing image must match the requested full image ID and Linux
  amd64. Runtime must be Linux x86_64 Python3.14.8. Both image lock files must
  match the frozen canonical locks. The established offline editable install,
  pip check, lock verification and installed-package inventory run first.
- Whole canonical inventories are compared before/after host capture, container
  capture and the execution. All original private files are verified, including
  a full post-install private inventory that detects non-target changes after
  every focused baseline and restored mutant. Generated tool caches are pruned
  using the existing gate policy.

## Baselines, source overrides and import proof

Every unique sorted selector set is run on unmodified bytes BEFORE ANY mutant.
It must pass with a nonzero complete JUnit inventory and zero unexpected skips.
A failed/changed/incomplete baseline stops before any mutation. Each mutant uses
the same selectors, interpreter, environment, profile and timeout as its own
baseline.

The qualified AST scope must be unique; its complete original text and one local
anchor must exactly match the reviewed catalogue. The complete resulting source
SHA must match before its single private write. This avoids global replacement
of identical helper-method bodies in different classes. Compilation/import or
path/hash mismatch is infrastructure, never a kill.

Private pytest children run WITHOUT -I, with explicit hash seed1, leg-B UTF8 and
controlled private PYTHONPATH. Their initial launcher is outside the test tree.
Before and after pytest, every mutation-target module's actual __file__ and
on-disk SHA must match the expected private original/mutant. The gate Hypothesis
profile is verified (500, derandomized, no database/deadline), full collected
node IDs are recorded and pytest finish/exit identity must be present. Existing
D3 subprocess tests still run 0/1/4242 without -I and assert their own private
production module paths.

Before each child, all bytecode files are removed ONLY from private `/work` and
the zero-bytecode assertion is recorded. The child independently rejects private
bytecode before importing source modules and after pytest. This closes stale
same-length/same-second pyc reads that -B/dont_write_bytecode alone do not forbid.

## Honest result classification

The established R9 JUnit classifier is reused unchanged. The wrapper additionally
requires complete runtime/import/collection proof and unchanged collected-node
inventory. A timeout, missing/incomplete report, collection/setup/runtime error,
changed test/skip inventory or escaped child import/syntax failure is never a
kill. Exact same full JUnit case and skip inventories plus exit1 and assertion-only
failures are only automatic KILL CANDIDATES; independent review must still match
the recorded primary oracle. Full logs, XML, command/env and import requests are
retained. Runtime/infra survivors are not relabelled.

Both reviewed floor-now equivalents retain their proof, are not executed and
receive zero kill credit. Source restoration uses finally against private copies
only. Host/container timeouts preserve whatever evidence exists. A failed
baseline returns RED1; infrastructure/source-identity problems return3. Normal
execution returns0 only to mean the requested run finished and needs review;
survivors are still visible. `mutation_acceptance_complete` is always false.

Every command starts a new Linux process session. A per-test timeout kills its
complete process group and drains/reaps it before restoration or a next edit;
drain is bounded to ten seconds. Failed kill/drain aborts the entire run/container,
never another mutant. Mutable results/import checkpoints use atomic same-directory
replacement. Missing, malformed or incomplete inner-report data cannot suppress
the independently written host receipt on timeout/error. Immutable artifacts keep
exclusive creation and never overwrite an existing run's bytes.

## Scope limits and next action

This code has only static compile proof so far. It needs independent read review
and a small explicitly authorized harness preflight before a long actual run;
that preflight is separate from mutation acceptance. No current receipt claims
runtime readiness, mutation kills or full R10 GREEN. Root's final v4 checkpoint,
actual image identity and explicit execution authorization are prerequisites.
