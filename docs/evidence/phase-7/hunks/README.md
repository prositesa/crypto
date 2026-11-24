# Phase 7 hunk index (HELD files, Root release (c) of 2026-11-12 18:51 UTC)

Current adoption checkpoint, 2026-11-24: six exact5473 P7 files are released to
P6 Codex01a20b61 for the actual shared runtime. Their source and patch bytes
are frozen in this lane while P6 integrates; existing eight shared IMAGE/importer
paths remain P6-owned. Canonical `p6-adoption-release.json` SHA256
93f0b6911d67518dace5bc7b4d304c32030c1383141fabcfb67fbbd0e8966d72
records exact files/blobs/hashes. Five released files are unchanged at2bef18ef11;
the direct CLI test is adapted and needs current-source qualification.
See [shared-runtime integration](../shared-runtime-integration.md). Historical
HELD statements below describe their original checkpoint, not a new refusal.

Root holds `deploy/router/trader_release.py` and the other image, role and config inputs listed in
its 18:51 UTC answer. The Phase 7 lane does not edit them. It delivers exact additive unified diffs
here instead, one patch per file, each made against `origin/main`'s version of that file. Root
integrates them after its Phase 5/6 input and role qualification. The tests that exercise hunked
code are new-file diffs in this folder, never live test files on the lane branch.

Every test in this folder is **UNRUN-PENDING-LINUX**. Under NO-WINDOWS-TESTS-20261112 no test,
probe or product code was run on the Windows host. The only checks behind this index are static:
`git apply --check`, ruff, ruff format and mypy. Nothing here releases a PR, a merge to main, a
native window, a provider run, a sign-in or phase acceptance.

## Current approved simplification, 2026-11-24

P7-S1/S2 supersede the older current-hunk counts/hashes below. The source/test changes and preserved controls are in [RECORD-p7-s1-20261124.md](RECORD-p7-s1-20261124.md) and [RECORD-p7-s2-20261124.md](RECORD-p7-s2-20261124.md). The older records remain historical evidence of their exact source; they are not qualification for these new bytes. Shared held production files remain untouched on this lane. Apply/qualify in an isolated later-integration candidate and obtain shared-owner integration before release. Repaired runtime is still UNRUN until its exact receipt.

| Patch | Current patch SHA256 | Current applied SHA256 |
|---|---|---|
| `deploy__router__trader_release.py.patch` | `36730893fa45919da3b4b27ca2db3e6c84db778a8972e1d87329d1d1a69d0c1e` | `91e64dcd11db4664537ddde3777cf2140236365cb59f0a52fe38c4a45257e55e` |
| `tests__unit__deploy__test_release_tool_cli.py.patch` | `cabdeaa034548d41f27351dc79d8f7ce4894741877d4cde84a46a053eeac18aa` | `9f44b5fa59c4cf46d73b83214183f7a46abd42a31ff3cc596f5026faa3cb0ee1` |
| `deploy__router__brain_cli_install.py.patch` | `838112ea9e73e2d35f93ed2b31bb33591a4ddd0e76ae843367dcef4cfd7ba726` | `00c29b13e4c6425e1fa4fd2ea0d2003cf543d35e92d07a7b9929c10036da271a` |
| `tests__unit__deploy__test_brain_cli_install.py.patch` | `97bf950f5d73db25a4da3d23ab03c80f577ca100919e951e8405b6365b67f352` | `7bd0214e41b8e3ad9a8002bdebf060d812e4552b93e64769a3ea2e9f1e30e432` |
| `tests__unit__deploy__test_brain_cli_bundle_properties.py.patch` | `ce2a7705e3f8d0bcb6997ec28f36ebaa41a1f1978bded389b4789cf993c4c4d1` | `adeaab72a381785b6681ae48f7f408225b34798e894fc87625d53df61d4111d6` |

The properties patch changes only the canceled INSTALL_INPUT refusal-set entry, preserving all genuine invalid-input properties. Native21 helper ASTs/native55 remain unchanged; their fixed runner/payload/source pins must be integrated by the shared owner before native-root acceptance. The release patch still uses `git apply --unidiff-zero`; all other patches use ordinary apply.

## Patches (rounds 4 and 5; historical identities)

| Patch | Target path | Base commit | Blob on base | Open branches changing the file | Covering tests | Slice |
|---|---|---|---|---|---|---|
| `deploy__router__trader_release.py.patch` | `deploy/router/trader_release.py` | `d8243a266400b89af3eb83dbeb48189ebd9e82ab` | `4286f1cceb78c84c61b0652dfebc62ab147f29c7` | 11 branches, listed below | new: `tests/unit/deploy/test_release_tool_cli.py` (next row), `test_brain_cli_install.py` (intake fixture). Existing, unchanged importers: `tests/unit/deploy/test_release_tool.py`, `test_brain_runner_release_access.py`, `test_image_release_coupling.py` | r4c |
| `tests__unit__deploy__test_release_tool_cli.py.patch` | `tests/unit/deploy/test_release_tool_cli.py` (new file) | `d8243a266400b89af3eb83dbeb48189ebd9e82ab` | absent | none | original20 functions/52items plus cleanup-control additions; see RECORD-r4c | r4c |
| `deploy__router__brain_cli_install.py.patch` | `deploy/router/brain_cli_install.py` (new file) | `c809013a99a856f2077d34b8cb06f768d1c493e4` | absent | none in `open_branch_files.txt` | `tests/unit/deploy/test_brain_cli_install.py` (next row) | r4b, round 5 r5a |
| `tests__unit__deploy__test_brain_cli_install.py.patch` | `tests/unit/deploy/test_brain_cli_install.py` (new file) | `c809013a99a856f2077d34b8cb06f768d1c493e4` | absent | none in `open_branch_files.txt` | itself: 43 test functions, 129 items, plus the native root mode `--root-native-cli-install` (55 named controls) | r4b, round 5 r5a |

| `deploy__router__Dockerfile.patch` | `deploy/router/Dockerfile` | `e5db4c059501e2168758daa4c4664ac25f57e7e4` | see RECORD-r5b | held Phase 5/6 image owner | image/entrypoint controls | r5b |
| `deploy__router__.dockerignore.patch` | `deploy/router/.dockerignore` | same r5b base | see RECORD-r5b | held Phase 5/6 image owner | image-context controls | r5b |
| `scripts__deploy__build_image_context.py.patch` | `scripts/deploy/build_image_context.py` | same r5b base | see RECORD-r5b | held Phase 5/6 image owner | `test_image_context.py` | r5b |
| `scripts__container_checks.py.patch` | `scripts/container_checks.py` | same r5b base | see RECORD-r5b | held Phase 5/6 image owner | `test_container_checks.py` | r5b |
| `tests__unit__deploy__test_image_context.py.patch` | `tests/unit/deploy/test_image_context.py` | same r5b base | see RECORD-r5b | held Phase 5/6 image owner | itself | r5b |
| `tests__unit__deploy__test_entrypoint_static.py.patch` | `tests/unit/deploy/test_entrypoint_static.py` | same r5b base | see RECORD-r5b | held Phase 5/6 image owner | itself, including r6b transitive loader/ancestor | r5b/r6b |
| `tests__unit__deploy__test_container_checks.py.patch` | `tests/unit/deploy/test_container_checks.py` | same r5b base | see RECORD-r5b | held Phase 5/6 image owner | itself | r5b |

| `tests__unit__deploy__test_brain_cli_bundle_properties.py.patch` | `tests/unit/deploy/test_brain_cli_bundle_properties.py` (new file) | `0eb40fd6b` | absent | none; test-only proposal | five bounded verifier properties; no install or execution | r6c |

The two brain_cli_install rows are delivered (r4b in round 4, extended by r5a in round 5). Their
record, with every measurement, design note and the code/control/mutant table, is
[RECORD-r4b-brain-cli-install.md](RECORD-r4b-brain-cli-install.md). Measured in round 5:

- Both patches are pure new-file diffs. Current patch/applied hashes and counts belong
  to [RECORD-r4b-brain-cli-install.md](RECORD-r4b-brain-cli-install.md); the current census
  identities belong to [RECORD-r5b-image-census.md](RECORD-r5b-image-census.md). Those records
  are authoritative when a later control changes a hunk. Earlier hashes remain in Git history.
- The test hunk needs, before it, the lane builder and verifier (`scripts/deploy/
  build_claude_bundle.py`, `verify_claude_bundle.py`) and the r4c `trader_release.py` patch:
  it binds the IMAGE copies of the intake constants to `trader_release` (lesson 10) and writes
  its intake fixtures with the real `Receiver.cli_install`. On bare origin/main mypy reports
  12 errors, all missing dependencies; on the lane head with r4c it reports no issues. The
  module hunk alone needs neither.
- The test reads `deploy/router/entrypoint.sh` (blob `0b01ffa3` on main). Twelve open branches
  list that file: the 11 codex/p5-* branches hold main's blob, and `claude/p6-si9-init` holds
  `72fed5bffacc`, which still contains the `/data/releases:1003:1004:755` row it asserts.
- Linux focused legs after applying, every test UNRUN-PENDING-LINUX:
  `tests/unit/deploy/test_brain_cli_install.py` with the four r4c legs below and the lane's
  `tests/unit/deploy/test_build_claude_bundle.py` and `test_verify_claude_bundle.py`; the
  pre-gate's import-graph affected set of the applied files decides the final list. The native
  root mode needs a runner: `router-pytest --root-control` accepts only `si9-fd3`,
  `sbox-installed-role` and `sbox-installed-metadata` on main.

The base is the `origin/main` commit at build time. It moved twice during the build, both times
through HANDOFF or docs-only commits, and the target blob stayed `4286f1cc` throughout. The
measured commits are `81162dc26` (the task's measurement), `d8243a266` (the scratch worktree) and
`6485e752e` (the last re-measure). Both patches also pass `git apply --check` on `6485e752e` and on
the lane head `095e090c4`. The round-4 fix (named isolation mutant, below) re-measured `origin/main`
at `cd6b0db55`: it differs from `6485e752e` only in `docs/HANDOFF.md` and
`docs/spec/readme-answers.md`, and the target blob is still `4286f1cc`. Round 5 re-measured
`origin/main` at `c809013a9`: the target blob is still `4286f1cc`, and `git apply --check -v` of
both r4c patches is clean there.

Applied results (`git apply --cached` into a temporary index, then `git ls-files -s`), the same on
`d8243a266` and `cd6b0db55`:
- `deploy/router/trader_release.py`: blob `09466b83c0476590e0a2f283e903f191acfe19be`, 1083 lines
  (patch unchanged by the fix).
- `tests/unit/deploy/test_release_tool_cli.py`: blob `c7cd149eefad3e81005ced0f225295ea9fd68691`,
  463 lines. The first version, blob `b7eed2211`, 450 lines, named a mutant that did not bite.

### Open branches that change `deploy/router/trader_release.py`

On each of the 11 branches, `git rev-parse origin/<branch>:deploy/router/trader_release.py` gives
`4286f1cc`, the same blob as `origin/main`. The file is listed for these branches because their merge
base predates it: for example, the merge base `3283c6056` of `codex/p5-store-health` has no such
file. As an informational check, both patches were applied with `git apply --cached --check` to a
temporary index holding each branch tree, and the result was rc=0 on all 11.

| Branch | Head | Blob |
|---|---|---|
| `codex/p5-live-runtime-inputs` | `b6d936ca1a0e` | `4286f1cc` |
| `codex/p5-native-async-publication` | `fb29ff70b1ff` | `4286f1cc` |
| `codex/p5-native-contract-price` | `fcb8ab0b12a0` | `4286f1cc` |
| `codex/p5-native-order-machine` | `2d885e7b26f0` | `4286f1cc` |
| `codex/p5-native-paper-clock` | `1f21d4c807f6` | `4286f1cc` |
| `codex/p5-native-paper-funding` | `fa9fd22875b1` | `4286f1cc` |
| `codex/p5-native-paper-issuer` | `ec7b56bb20bd` | `4286f1cc` |
| `codex/p5-native-paper-plans` | `521f60f05002` | `4286f1cc` |
| `codex/p5-native-reconciliation-runtime` | `1d6f858586ee` | `4286f1cc` |
| `codex/p5-store-health` | `13884aa109eb` | `4286f1cc` |
| `codex/p5-system-startup-recovery` | `0d2ba8fdb1a7` | `4286f1cc` |

The same 11 branches also list `tests/unit/deploy/test_release_tool.py` (blob `87c81fac` there and on
main) and `tests/unit/deploy/test_brain_runner_release_access.py` (`612efdbe` there and on main).
`tests/unit/deploy/test_image_release_coupling.py` differs: `51b48c6a` on the branches against
`5888b189` on main. The patches touch none of these test files.

## Dependency order for Root

1. **r4c intake** (`deploy__router__trader_release.py.patch` and
   `tests__unit__deploy__test_release_tool_cli.py.patch`): `cli-install` and `cli-list` on the
   deploy side. It only receives and records bytes; the root side owns installed truth.
2. **The installer and the intake reader** (`deploy__router__brain_cli_install.py.patch` and
   `tests__unit__deploy__test_brain_cli_install.py.patch`, r4b plus r5a). `install_tree` does the
   authoritative verification (gzip, USTAR, manifest, tree digest) and the root-owned unpack into
   `/data/bin/<provider>/<version>/`; `install_from_intake` reads step 1's intake as untrusted
   DATA. Its test hunk needs step 1 and the lane builder and verifier applied first. Who invokes
   `install_from_intake` as root stays HELD: `main(["install"])` and `install_from_handoff()`
   still refuse `CLI_INSTALL_HANDOFF_HELD`.
3. **Image census, slice r5b** (delivered as seven patches below): copy only
   `brain_cli_install.py` into the image, update `ROUTER_FILES`, `.dockerignore`, the
   Dockerfile COPY row and the `scripts/container_checks.py` source/baked sets with their
   tests. `trader_release.py` stays out of this image change. The deploy `ForceCommand`
   and release-channel invocation remain with the Phase 5/6 owner.

`cli-activate` (L0 probe, lockdown probe, canary, `brain.cli.activate` through core) is BLOCKED,
measured on origin/main `c809013a9`: no CLI consumes a `current` link. `deciders.toml` line 25
pins `binary = "/data/bin/claude_cli/2.1.292/bin/claude"` (and its PATH row
`/data/bin/{provider}/{version}/bin`), and `spawn_profile.py` line 478 requires every profile's
binary to sit in `PurePosixPath("/data/bin") / provider / self.version / "bin"`. A version is
therefore selected by the HELD decider table and its `brain.cli.tree.v1` pin (`tree_sha256 = ""`
today), not by a link under `/data/bin/<provider>/`. `cli-activate` maps to a Root change of that
HELD decider row and its tree pin, after a measured native install; no hunk here flips a link.

## Intake contract (what the root installer reads)

- **Commands.** The SSH original-command grammar gains two forms:
  - `cli-install <provider> <version>`, with the bundle on stdin. The provider comes from the closed
    table `CLI_PROVIDERS = frozenset({"claude_cli"})`; Phase 8 extends that set in this same hunk.
    The version goes through the existing `_version`, which is `release_version` plus `flat_name`.
  - `cli-list`.
- **Location.** `/data/releases/cli-intake/<provider>/<version>/` holds exactly two files:
  `bundle.tar.gz` (the pushed bytes, unchanged) and `record.json`.
- **Ownership and modes.** The three directories are mode 0750, the files 0640, all owned by deploy
  1003 with group 1004 (`Directory.create` and `Directory.write` defaults). The existing receiver
  records use these same modes, and `supervisor_image.active_release` already reads them as root
  (`supervisor_image.py` lines 55-58 and 692-711). That is the sense in which the intake is
  root-readable. It is not world-readable.
- **Record.** The record is closed: `{"v": 1, "provider", "version", "bundle_sha256",
  "bundle_bytes", "state": "ROOT_INSTALL_PENDING"}`, written with sorted keys, compact separators,
  ASCII and a trailing LF. The state is always pending, because deploy never learns the installed
  state.
- **Deploy-side checks only.**
  - the `read_bundle` bound (`MAX_BUNDLE`, 512 MiB), re-checked in `cli_install`;
  - `type(data) is bytes`;
  - the fixed 10-byte gzip header `1f 8b 08 00 00 00 00 00 02 ff`, the same bytes as
    `scripts/deploy/verify_claude_bundle.py` `GZIP_HEADER` on the lane, and what CPython
    `gzip.compress(..., compresslevel=9, mtime=0)` writes;
  - more bytes than the header;
  - sha256 and size.

  There is no gunzip, tar, manifest or tree check here. Those stay with the r4b installer.
- **Write once.** The whole write runs under the existing `/data/releases/.transaction` flock:
  1. create the intake and provider directories if they are missing, with an fsync of the parent;
  2. create `stage-<32 hex>` in the provider directory;
  3. write the bundle and then the record (`O_EXCL`, fsync each), and fsync the stage;
  4. run `_rename_new` (renameat2 `RENAME_NOREPLACE`) to `<version>`, then fsync.

  A failure before the rename removes only that stage, through `_remove`. A crash leaves at most a
  `stage-*` directory, which `cli-list` reports as `HOLD UNPUBLISHED_INTAKE` and never adopts.
- **Idempotence.** Pushing the same sha again re-checks the record, the bundle's owned size and the
  stored bytes, then returns `"intake": "ALREADY_RECEIVED"` without writing. Other bytes for the
  same provider and version are refused with `CLI_VERSION_COLLISION`. Changed stored bytes, extra
  members or links are refused with `CLI_INTAKE_CHANGED`. An open or unbound record is refused with
  `CLI_RECORD_REFUSED` or `DIGEST_REFUSED`.
- **Outputs.**
  - `cli-install` returns the record plus `"installed": "UNKNOWN"` and an `"intake"` field, and
    exits 78 because its state is pending. The new line in `main()` sits before the unchanged
    STAGED/HOLD rule.
  - `cli-list` returns `{"cli_bundles": [record + "installed": "UNKNOWN"], "installed": "UNKNOWN",
    "incomplete_intake": [...]}` and exits 0. It never creates the intake.
  - A refusal takes the existing `{"state":"REFUSED","reason":"RELEASE_COMMAND_REFUSED"}` path and
    exits 78.
- **Root reader (round 5, r5a).** `brain_cli_install.install_from_intake(provider, version)`
  reads exactly this location and record. It checks euid 0 first, holds every directory through
  no-follow descriptors (`/` and `/data` root-owned ancestors, `/data/releases` exactly
  1003:1004 0755, each intake directory exactly 1003:1004 0750) and reads the two files only
  through held no-follow descriptors: regular, 1003:1004, exactly 0640, one link, size within
  4096 bytes (record) or the approved row's bundle bound (bundle), unchanged while read. It
  parses the record strictly (the six closed fields, the canonical bytes `_cli_write` writes,
  state `ROOT_INSTALL_PENDING`, provider and version equal to the request) and binds the
  bundle's size and SHA256 to it. Then `verify_bundle` against the IMAGE pin, which stays the
  only authority, and `install_tree`. It never writes into the intake. Its refusal codes are
  INTAKE_PARENT, INTAKE_FILE, INTAKE_SIZE, INTAKE_CHANGED, INTAKE_IO, INTAKE_RECORD,
  INTAKE_BYTES and INTAKE_DIGEST. The IMAGE module copies `CLI_INTAKE`, `CLI_BUNDLE`,
  `CLI_RECORD`, `_CLI_FIELDS`, `CLI_PENDING` and `CLI_GZIP_HEADER`, and a test asserts each copy
  equals the applied `trader_release` value (lesson 10).

## Measured facts

Source references are to `origin/main` `d8243a266` unless they say "applied".

1. **Additive only.** The patch adds 193 lines and removes 0, in 8 hunks. Two existing lines stay
   byte-identical:
   - the module docstring's "accepts no key, provider, shell, source-path or arbitrary command
     argument". A new following sentence names the one closed exception, rather than editing the
     line;
   - `return 78 if result.get("state") in {"STAGED", "HOLD"} else 0`. A new preceding `if` returns
     78 for `ROOT_INSTALL_PENDING`.
2. **`_records` skips the intake.** See `trader_release.py` lines 485-511. `cli-intake` is not a
   stage name: `_STAGE` is `stage-[0-9a-f]{32}` (line 50). It is not a version either: `_version`
   calls `rm.release_version`, whose `_VERSION` is `[0-9][A-Za-z0-9.!+_]*` (`release_manifest.py`
   lines 54 and 100-104). The leading `c` raises `BundleError`, and the loop continues (lines
   490-494). So `listing()` (status and list), `have()` and `install()`'s `_find` never open it.
   This fact comes from reading the source. The Linux tests that assert it are UNRUN-PENDING-LINUX:
   `test_intake_is_invisible_to_release_records_listing_and_have`,
   `test_release_install_and_listing_are_unchanged_beside_an_intake` and
   `test_main_status_and_list_outputs_are_unchanged_by_an_intake`.

   Each names the mutant `CLI_INTAKE = "0cli_intake"` (test constant `MUTANT_INTAKE`). Traced
   through the source, not run:
   - `_VERSION` allows `_`, and `_NAME` (`release_manifest.py` line 52) allows `_`, so
     `_version("0cli_intake")` returns the name and `Directory.create` accepts it. `cli_install`
     still writes the intake under it.
   - `_records` then reaches `root.child(name, group=root.group)` and `_record(candidate)`
     (lines 495-509). `_record`'s first step reads `_RECEIPT`, `receipt.json` (lines 49 and 445).
     The intake has no receipt, so `os.open` raises `FileNotFoundError`.
   - `_records`, `listing()`, `have()` and `install()` (through `_find`, before any stage is
     created) therefore raise instead of returning. `main()` status and list take the `OSError`
     handler (lines 881-883), print `RELEASE_COMMAND_REFUSED` and return 78.

   This is the same path the existing `empty-version` row of
   `test_empty_stage_recovery_never_masks_other_unqualified_release_directories`
   (`test_release_tool.py` lines 576-598) shows for a receipt-less version directory `1.2.3`.
   The isolation test also asserts, as a precondition, that `_version(MUTANT_INTAKE)` returns the
   name, so the control fails loudly if the grammar ever stops accepting the mutant.

   Correction (round-4 review): the first version named `CLI_INTAKE = "0cli-intake"`. That is no
   mutant of this property. `_VERSION` has no hyphen, so `_version` still raises `BundleError` and
   `_records` still skips the name. Under it, both rows of the main status and list control stay
   GREEN, and the isolation test turned RED only through its literal `"cli-intake" in
   root.names()` precondition. That precondition now reads `release.CLI_INTAKE`, so the named
   mutant reaches the `_records` line.
3. **One entry of the bound.** `Directory.names()` refuses more than `MAX_RECORDS` (256) entries
   per directory (lines 370-378). The intake takes one entry of `/data/releases`, as
   `.transaction` already does.
4. **Existing behaviour unchanged.** The patch touches no existing test. The grammar rows of
   `test_release_tool.py` (lines 104-141) and its `activate` HOLD test (lines 423-432) do not meet
   the new verbs. `mypy --strict` on `test_release_tool.py`, `test_brain_runner_release_access.py`
   and `test_image_release_coupling.py` against the applied module found no issues.
5. **`supervisor_image` never sees the intake.** `supervisor_image.active_release` reads only
   `current` and the version it names (lines 681-711). It never enumerates `/data/releases`.
6. **Not reachable today.** The image's `/usr/local/sbin/trader-release` is the refusing stub:
   - `Dockerfile` line 127 copies `supervisor_image.py` to that path;
   - `sshd_config` lines 60-61 hold `Match User deploy` and
     `ForceCommand /usr/local/sbin/trader-release`;
   - `supervisor_image.py` lines 3635-3637 print "release channel integration required" and
     return 78;
   - `trader_release.py` is in neither `ROUTER_FILES` (`build_image_context.py` lines 44-66) nor
     `.dockerignore`.

   So `cli-install` and `cli-list` are unreachable on the router until Root's release-channel
   integration (step 3 above).
7. **The brain role has the same directories.** It creates `/data/releases` as 1003:1004 0755 and
   `/data/inbox` as 1003:1003 0700 (`entrypoint.sh` lines 373-374), so the intake path exists in
   both roles.

## Host verification of slice r4c (static only)

- `git apply --check -v` of both patches on a detached `d8243a266` scratch worktree: OK. After
  `git apply`, the files hashed to `09466b83` and the first test version `b7eed2211`.
- `git apply --cached --check` on `6485e752e` (main), on `095e090c4` (lane head) and on the 11
  branches above: rc=0 everywhere.
- ruff 0.16.10 `check` and `format --check` on both applied files: clean. mypy 2.4.0 `--strict`
  (run with `--cache-dir=nul`) on both applied files: no issues in 2 source files. The same check on
  the 3 existing importers: no issues.
- `pregate.py --check-controls` on the new test file: `CONTROLS-CHECK GREEN 0`.
- Round-4 fix, test patch only (the `trader_release.py` patch is byte-identical): the harness
  allows git only in the lane worktree, so each check used a temporary index there.
  - `git apply --cached --check -v` of both patches on `cd6b0db55` (main) and on `095e090c4`
    (lane head): OK. Applied, the files are the blobs above.
  - The 11 branches: each still holds `trader_release.py` blob `4286f1cc`, the same as main, and
    `git cat-file --batch-check` shows `tests/unit/deploy/test_release_tool_cli.py` missing on
    each. So the result on each branch equals main's.
  - ruff 0.16.10 `check --no-cache` and `format --no-cache --check` on both applied files: clean.
    mypy 2.4.0 `--strict --cache-dir=nul`: no issues in 2 source files.
    `pregate.py --check-controls`: `CONTROLS-CHECK GREEN 0`.
- The Linux focused legs to run after applying, every test UNRUN-PENDING-LINUX:
  - `tests/unit/deploy/test_release_tool_cli.py`
  - `tests/unit/deploy/test_release_tool.py`
  - `tests/unit/deploy/test_brain_runner_release_access.py`
  - `tests/unit/deploy/test_image_release_coupling.py`

  The pre-gate's import-graph affected set for the applied `trader_release.py` decides the final
  list.

## Controls in `test_release_tool_cli.py` and their named mutants

Each control runs `trader_release` on a concrete input, and its comment names the source mutant
that turns it RED.

| Control | Mutant that turns it RED |
|---|---|
| grammar accept (3 rows) | the `("cli-list",)` row or the `cli-install` TRIPLE branch removed |
| grammar refuse (14 rows) | any word count accepted; `_version(words[2])` dropped; `cli-list` matched by its first word only |
| provider table (3 foreign names, checked as a precondition) | `value not in CLI_PROVIDERS` dropped |
| bound | the `len(data) > rm.MAX_BUNDLE` check or the `type(data) is bytes` check in `cli_install` dropped |
| header pin | any changed byte |
| other envelopes (7 rows) | the header comparison dropped; only the magic bytes compared; the length term dropped |
| write-once location, record and modes | the record's state or size omitted; installed not reported as UNKNOWN; the stage not renamed |
| idempotence (inode, mtime and ctime unchanged) | the `version in versions.names()` branch dropped |
| collision | the sha comparison dropped |
| changed stored bytes | the stored-bytes digest dropped |
| record fields (8 rows) | each record clause dropped |
| member and link guards (3 rows) | the member-name check dropped; `follow_symlinks=True`; the `st_nlink` check dropped |
| `_records`, listing and `have` isolation | `CLI_INTAKE = "0cli_intake"`: `_records` opens it as a release and `_record`'s read of the absent `receipt.json` raises `FileNotFoundError` |
| release install beside an intake | `CLI_INTAKE = "0cli_intake"`: `install()`'s `_find` raises the same `FileNotFoundError` before any stage is created |
| `cli-list` listing | the listing creates the intake; installed not UNKNOWN; a stage adopted |
| foreign provider directory | the provider directory read without `_cli_provider` |
| `main()` `cli-install` | the CLI_PENDING exit line or the `elif` dropped |
| `main()` foreign envelope | the header comparison dropped |
| `main()` `cli-list` | the `elif` dropped |
| `main()` status and list unchanged | `CLI_INTAKE = "0cli_intake"`: `listing()` raises `FileNotFoundError`, and `main()` prints `RELEASE_COMMAND_REFUSED` and returns 78 |

The three isolation rows share one mutant on purpose: each consumer of `_records` is checked
separately. The earlier spelling `"0cli-intake"` did not bite (see measured fact 2).


## Current cleanup corrections (2026-11-17)

Installer F1-F4 repair is integrated in `e334a046`/`1dc8ff111`, with independent source
review `7fb49645` closed. Current1032-line module and2463-line test identities are in
RECORD-r4b, superseding the earlier r5a counts above. Runtime of the repair remains UNRUN.
Intake R4C-F1 initial correction `61bb0b784` is documented in RECORD-r4c-intake-cleanup.md.
Its follow-up review `8e394fd2` still requires full outer/file/transaction/root close
custody and create-before-try handling. That repair is active and not yet accepted.

The first applied hunk baseline `7c4d2f08f` passed205 cases in four files on LinuxA,
with DIAGNOSTIC_NOT_QUALIFYING receipt. It predates these cleanup changes and is not their
runtime result. The offline verifier's changed file passed84 cases on `7a6b86a5`; B follows
on the same source. Neither result is whole-phase acceptance.


Final intake R2 (`840229f513`, integrated on `fe75fa2688`) closes the remaining source
findings under independent review `a2434a54`. Applied source SHA256 is
`4792c874d2456b767aefa50e95d3c60bfa9a4c80ad5bcb94e7e9290b9a9e7427`; all twelve patches
were assembled and both reviewed producer identities matched. StrictMypy2 passes on the
final intake source/test. Runtime remains UNRUN for both repaired producers.

The final `deploy__router__trader_release.py.patch` is zero-context after a whitespace-only
packaging correction. Apply only that patch with `git apply --unidiff-zero`; all other patches
use the standard command. Its applied target bytes are exactly the reviewed source above.
Original standard patch and failed intermediate packaging attempts remain in shared cache.


## Current test-only contract-pin repair, 2026-11-17

The three CLI test patches now include independently literal-pinned contract values.
Current source/patch identities and the preserved original pre-gate RED are recorded
in `RECORD-literal-guard-repair.md`. Product installer/intake bytes are unchanged.
No runtime or whole-phase acceptance follows from this source-only repair.


Evidence compaction2026-11-24: canonical continuation-20261124/source-preparation.zip preserves original helper s1/s2 source, candidates, manifests and logs with identical member bytes; SHA256ea82a03cf700d877f1fbfd1e79c8e4ffa9beb6250118b712b0bd732ed234b288. Raw owned preparation folders were removed; paths stated above refer to their archive member paths. Current root test-import correction/hunk hashes and applied-source-proof.json supersede old helper-delivery manifest rows.


Final bounded qualification2026-11-24: exact applied5473b3f73 x86B2168/A350 and native test2B2168/A350 GREEN, all receipts clean/byte archives/owned cleanup proven; source review0 and4 new causal mutants killed. All owned temporary source/run trees removed, exact source preserved in origin/codex/p7-simplification-candidate-20261124. Full Root/native55/role/default/activation/account/prior-phase/whole-gate/release acceptance stays OPEN; see ../report.md current checkpoint and canonical qualification-summary.json.
