# R9 Linux mutation execution proposal

Cache-only adapter. Canonical source/tests remain frozen at 0e51dc8c. Native run0003 is focused evidence and is never relabelled Linux acceptance.

Files:
- `run_linux_mutations.py`: host prepare/run wrapper.
- `linux_mutations_inner.py`: isolated single-container executor/pytest launcher.
- `linux-mutation-driver-preflight.json`: syntax/CLI plus all 792 current canonical inputs matching the fixed run0003 manifest. This is not a Docker smoke-test receipt.

The parent/root launches after reviewing these files and after the helper supplies the final selector-corrected catalogue. Do not prepare a bundle using the known incomplete run0003 M02-035 selectors. Final preparation permits selector changes only: the original 142 unique IDs, paths, old/new exact deltas, base source, mutant source and bundle hashes must match run0003.

Commands (PowerShell, from the SAME canonical checkout; replace FINAL_CATALOGUE and BUNDLE_PATH with the helper's returned file and the prepare output):

```powershell
C:/Python314/python.exe -I .cache/p4-impl/R9/run_linux_mutations.py prepare --baseline-run .cache/p4-impl/R9/mutations/run-0003 --catalogue FINAL_CATALOGUE
C:/Python314/python.exe -I .cache/p4-impl/R9/run_linux_mutations.py run --bundle BUNDLE_PATH --timeout 14400 --per-mutant-timeout 300
```

One container uses the existing hash-keyed linux_gate.py amd64 image, pinned by immutable image ID after verifying the key. No build/download fallback exists. It is offline, uid1000, 4 GiB, via the existing three-slot ContainerSpec/run_container machinery. Mounts are `/src` (existing canonical source RO), `/harness` (the fixed cache bundle RO), `/scratch` (private anonymous ext4 volume), and `/evidence` (ONLY a dedicated project-cache output directory RW). `/work` stays private inside the container. There is no host mutation-snapshot bind, no native run0003 snapshot access, and no additional Git/memory/credential mount.

The container reuses linux_gate.snapshot, the offline editable INSTALL_COMMAND, pinned image locks, pip check and scripts/lock.py verify. It verifies every canonical file against original run0003 copied_inputs_sha256 before snapshot use. Then it copies exactly that manifest inventory from the fresh /work tree into a second private /work cache snapshot for mutation. Native snapshot/results are never consumed. The original manifest/catalogue and final catalogue are copied into the RO bundle as separate provenance artifacts.

Environment is explicit: requested legB `PYTHONUTF8=1 LANG=C.UTF-8 TZ=UTC`, plus parent-required `LC_ALL=C PYTHONHASHSEED=1 HYPOTHESIS_PROFILE=gate`. Pytest children intentionally do not use -I, which would ignore PYTHONHASHSEED. Their launcher sets sys.path only to the private mutation snapshot before project import, with /work available for the unmodified gate reporter plugin. Runtime proof requires Linux Python3.14.8 and records UTF8 mode/locale/hashseed plus exact import locations of every mutated production module. A read-only pytest plugin records and validates the EXISTING registered gate profile (500 examples, derandomized, database=None, deadline=None); it does not redefine any profile or edit tests/conftest.py. This explicit gate-profile request differs from relying on the default dev profile when HYPOTHESIS_PROFILE is absent.

Each distinct selector list first gets an unmutated passing baseline. The original cache run_mutations.py run_selected, classifier, inventory hashing, exact mutant-hash reconstruction and finally-restoration logic are reused. Only subprocess environment/leg command and external evidence destinations are adapted. Pytest arguments are produced by linux_gate.leg_command, including the gate reporter, assertion detail and /scratch basetemp. JUnit assertion-only failures with exit1, no errors and unchanged complete/skipped inventory count as killed. Timeouts, setup/collection/runtime errors and inventory changes stay separate. Survivors stay survived, including reviewed equivalents; the executor never credits an equivalence as a kill.

Evidence under `.cache/p4-impl/R9/linux-mutations/run-NNNN`:
- host request/image ID/mounts/env and host receipt with all canonical before/after hashes;
- runtime preparation (Python/platform/machine/lock hashes/offline install/pip check/lock verify) and installed-package listing;
- fixed manifest/catalogue, streamed container.log, results.json;
- per baseline/mutant JUnit, full log, gate report, import/runtime/Hypothesis proof;
- snapshot-proof.json checks all 792 manifest files restored and canonical unchanged;
- linux-summary.json and the standard LINUX-GATE-RESULT marker.

A zero host/container exit means the exact142 execution completed with only killed/survived statuses and intact snapshots. It does NOT mean mutation acceptance: results retain mutation_acceptance_complete=false for explicit review of survivors/equivalences/planning gaps. Incomplete inventory, any infrastructure status, wrong runtime/profile/locks or changed source returns nonzero. The original full-gate and native receipts are untouched.

Not yet established: this cache wrapper has not run in Docker. Parent should inspect initial runtime-preparation and first baseline/import/profile proofs after launch before interpreting eventual mutation results. Do not substitute this execution for the separately running full R9 gate.
