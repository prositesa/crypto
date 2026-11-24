# RECORD r4b: B10 IMAGE CLI bundle verifier and tree installer (new-file hunk set)

Status: DELIVERED AS HUNKS ONLY. The current cleanup repair addresses the four full-review
findings; its independent delta review and Linux/native checks remain OPEN. Earlier round-6
control results are retained below. Every test is
**UNRUN-PENDING-LINUX**. The evidence in this record is static only: git apply, ruff, ruff
format, mypy, `pregate.py --check-controls` and an AST census, run in scratch worktrees on the
Windows host (no pytest, no product-code execution). The first draft of this record also cited
a stdlib probe run on the Windows host; that probe is WITHDRAWN and is not evidence
(NO-WINDOWS-TESTS-20261112); the assumptions it covered are UNMEASURED-PENDING-LINUX
(Verification, below).
Lane `claude/p07-lane`. Round 4 slice branch `claude/p07-cli-install-image-r4b` from lane head
`095e090c4bfbe6c7108cc639aecced2edeec5715`; round 5 slice branch
`claude/p07-cli-install-intake-r5a` from lane head `cbde3ecffafe070d0c64176a8f7c9f62f0fe1af8`
with r4b (`5bbb6a940`) merged in. Root release (c), ANSWER 2026-11-12 18:51 UTC: bundle intake
and cli-install are delivered as hunks; no PR, merge, native window, provider execution,
sign-in, tree-pin publication or phase acceptance follows from this record.

Plan reference: `.cache/brain-design/PLAN.md` B10 "CLI bundles" (lines 1112-1117) and
"Must NOT" (1132-1136); `deploy/router/brain_root_policy.py` docstring lines 11-14 ("The bundle
producer and installer must use this exact versioned algorithm"); report.md round 2 pins; the
r4c intake contract in [README.md](README.md) ("Intake contract").

## The hunk set (current cleanup repair)

| patch | target (new file) | patch SHA256 | applied blob | applied file SHA256 | lines |
|---|---|---|---|---|---|
| `deploy__router__brain_cli_install.py.patch` | `deploy/router/brain_cli_install.py` | `ff75b6f0ece7b76d2e8a7e595722532254a6da6bcb4de3a80240097438c56947` | `c7079fa0a96d0b6c6faf35642fddb54e21e57acb` | `9d430f8feb1e95d6d113b0796e032a969d771259b77ed4e052e24cb42b35d2d1` | 1032 |
| `tests__unit__deploy__test_brain_cli_install.py.patch` | `tests/unit/deploy/test_brain_cli_install.py` | `94e894f6aa785a01a77370ebbfc1dc7f701c54f2d49677023fcd9e2356408934` | `899613e78a910e73d5965556aa1f783474dd4c3e` | `0c14dc3999855fc72008db24aee6c9109ac2e29df49db2b21ad55f43ad1e1055` | 2463 |

Superseded round-4 identities (history only): module patch `a856a284...d028`, blob
`ee593f104a`, 745 lines; test patch `8cd3a22c...fb3b`, blob `2208425e72`, 1171 lines.

Hunk index entries (the content rule 9 asks of `hunks/README.md`, which carries the same rows):

- Base commit: origin/main `c809013a99a856f2077d34b8cb06f768d1c493e4`, measured with
  `git fetch origin main` immediately before the round-5 verification. It differs from the
  round-5 drafting base `e5db4c059` only in `AGENTS.md`, `docs/HANDOFF.md`,
  `docs/spec/mistakes-ledger.md` and `docs/spec/readme-answers.md` (`git diff --stat`).
- Blob of each target on that base: none. Both paths are absent on origin/main and on the lane
  head, so both patches are pure new-file diffs; no existing line is removed or changed.
- Open branches in `open_branch_files.txt` that change either target path: none.
- Tests covering the module: `tests/unit/deploy/test_brain_cli_install.py` (this hunk set),
  43 test functions, 129 cases by static count of the parametrize lists, plus the explicit
  native root mode `--root-native-cli-install` with 55 named native controls. All
  UNRUN-PENDING-LINUX.

## Consumed inputs and their open branches (measured, read only)

The IMAGE module reads, never edits: `deploy/router/brain_root_policy.py` (`tree_sha256`, blob
`8b87bd694e190bc62dab7d38fb0763a996a882df`), `deploy/router/brain_spawn_helper.py`
(`HelperError`, blob `566f881c233d026f4d4959598029c8f06dd65db0`), and through the policy module
`deploy/router/brain_account_homes.py` (blob `b1d234313bff8699f1a765b43be9bac258559d6b`). It
imports nothing from `deploy/router/trader_release.py`: the six r4c intake names are copied as
IMAGE constants and bound by a test (lesson 10). The tests read
`src/trader_safebox/attestd/data/deciders.toml` (blob `9438e478a067846064c78ef454d93e6cf002ff93`)
and `deploy/router/entrypoint.sh` (blob `0b01ffa33e00e522fbb76b86f8c91d32b9efc3b6`, the
`/data/releases:1003:1004:755` provisioning row), and import `deploy/router/trader_release.py`
with the r4c hunk applied (applied blob `09466b83c0476590e0a2f283e903f191acfe19be`; main blob
`4286f1cceb78c84c61b0652dfebc62ab147f29c7`). All are HELD or Phase 5/6 files; none is edited.
Every blob above is the one on origin/main `c809013a9`.

Eleven open codex/p5-* branches list the policy, helper, account-homes, deciders.toml and
trader_release.py files in `open_branch_files.txt` (codex/p5-live-runtime-inputs,
p5-native-async-publication, p5-native-contract-price, p5-native-order-machine,
p5-native-paper-clock, p5-native-paper-funding, p5-native-paper-issuer, p5-native-paper-plans,
p5-native-reconciliation-runtime, p5-store-health, p5-system-startup-recovery). As measured in
round 4: helper, account homes and deciders.toml are byte-identical to main on all eleven;
`brain_root_policy.py` there is blob `833002d9b3996c739a795481c3198a8348da96a4`, one line
(`_PRODUCTION_PROBE_SHA`) from main, with `tree_sha256`, `_tree_file` and the ancestor rules
unchanged; `trader_release.py` is `4286f1cc` (README.md, r4c). `deploy/router/entrypoint.sh` is
listed by 12 open branches (round 5, `git cat-file --batch-check` on each branch head): the 11
codex branches hold main's blob `0b01ffa3`; `claude/p6-si9-init` holds `72fed5bffacc` and still
contains the `/data/releases:1003:1004:755` row once (`grep -c` = 1).

## Dependencies of the test hunk

The IMAGE module imports nothing from the laptop builder: canonical form is pinned by the tar
SHA256. The TEST hunk needs, on the integration base, before it:

1. The lane builder and verifier: it imports `scripts.deploy.build_claude_bundle` (lane blob
   `933947b3a016d2bf76cdee81adfdcd4c85dca449`) and `scripts.deploy.verify_claude_bundle` (lane
   blob `c9a6d4e26a3d8bf0518ca2186ecb7d26fa1eb541`) to build synthetic bundles and bind
   constants. Neither exists on origin/main.
2. The r4c `deploy__router__trader_release.py.patch` applied: the intake constants binding
   test reads `release.CLI_INTAKE`, `CLI_BUNDLE`, `CLI_RECORD`, `CLI_PENDING`, `_CLI_FIELDS`
   and `CLI_GZIP_HEADER`, and the producer test and the native intake controls write the intake
   with the real `Receiver.cli_install`. On a base without it, mypy fails (below) and those
   tests fail with AttributeError.

The module hunk alone has neither dependency.

## Verification (own scratch only, static checks only, round 5)

Scratch worktrees (each `git worktree add --detach` in the session scratchpad):
`p07r5a-src` (origin/main `e5db4c059` + r4b + r4c patches + lane builder/verifier, where the
files were edited), `p07r5a-main` (origin/main `c809013a9`) and `p07r5a-lane` (lane head
`cbde3ecff` with both r4c patches applied first).

- On `c809013a9`: `git apply --check -v` of both patches: "Checking patch ..." for both, exit 0;
  `git apply -v`: "Applied patch ... cleanly" for both; `git hash-object` gives the blobs of the
  table; `sha256sum` gives the file SHA256s of the table.
- On `cbde3ecff` + r4c (applied blobs `09466b83` and `c7cd149e`, builder `933947b3`, verifier
  `c9a6d4e2`, measured with `git hash-object`): `git apply --check -v` and `git apply -v` of
  both patches clean, the same two blobs.
- ruff 0.16.10 `check --no-cache` on the two applied files: `All checks passed!` on both bases;
  `ruff format --no-cache --check`: `2 files already formatted` on both bases.
- mypy 2.4.0 `--cache-dir=nul` (strict project config) on bare origin/main: **RED, exit 1,
  `Found 12 errors in 1 file (checked 2 source files)`**, every one a missing dependency of the
  test hunk: lines 50 and 51 `Module "scripts.deploy" has no attribute "build_claude_bundle"` /
  `"verify_claude_bundle"`, lines 160 and 491 `Returning Any from function declared to return
  "bytes"` (calls into the missing builder), lines 831-836 `Module has no attribute
  "CLI_INTAKE"` ... `"CLI_GZIP_HEADER"` (the r4c constants), lines 898 and 1672 `"Receiver"
  has no attribute "cli_install"`. The module itself has none.
- The same mypy on the lane head + r4c: `Success: no issues found in 5 source files`
  (`brain_cli_install.py`, `test_brain_cli_install.py`, `test_release_tool_cli.py`,
  `test_build_claude_bundle.py`, `test_verify_claude_bundle.py`). In `p07r5a-src` also with
  `trader_release.py` and both lane scripts: no issues in 8 source files. The canonical checkout
  has no `CLI_INTAKE` in its `trader_release.py` (grep count 0), so the passing mypy resolved the
  scratch tree, not a shared venv path (lesson 36).
- `pregate.py --check-controls tests/unit/deploy/test_brain_cli_install.py`:
  `CONTROLS-CHECK GREEN 0` on both edit and lane scratch.
- Static AST census of the applied files (parse only, nothing imported): 41 literal refusal
  codes raised = the 41 of `REFUSALS` = the 41 keys of `_CONTROLS`; every named control function
  exists; 33 test functions, 112 cases by the parametrize lists; the native root mode names 47
  distinct actual controls (23 in round 4).
- `--cache-dir=nul` because the venv launcher cannot create a directory in the session
  scratchpad (measured in round 4); it disables the cache only.

UNMEASURED-PENDING-LINUX (no host run is cited for any of them). Each is measured only by the
Linux test named after it:

- Python's tarfile writes USTAR regular members with devmajor/devminor, uname, gname and prefix
  all NUL (bytes 265-511): `test_builder_bundle_verifies_to_the_reported_tar_identity` and
  `test_mutation_helpers_are_identities_on_the_built_bundle`.
- The builder's `GzipFile(filename="", mtime=0)` header equals `GZIP_HEADER`
  `1f8b08000000000002ff`, and the hand-built member equals the builder's gzip:
  `test_mutation_helpers_are_identities_on_the_built_bundle`.
- What zlib yields for a stream cut by nine bytes: `test_gzip_is_one_complete_member` (the
  GZIP_TRUNCATED mutant below is RED either way).
- The production installed-tree pin `4e07572b...5238` re-derives from the artifact pins alone:
  `test_production_row_binds_builder_pins_report_and_decider_profile`.
- New in round 5: `json.loads` of 200000 nested `[` raises RecursionError on the Linux legs'
  Python 3.14 (row `deep-nesting` of the record test; the row is refused either way, the
  RecursionError mutant bites only if it is raised); `/` is a root directory at 0711/0755 and
  `/usr` root 0755 on every leg (asserted as preconditions by
  `test_bin_root_walk_refuses_open_path_shapes`); in the native mode, an `O_RDONLY|O_NONBLOCK`
  open of a FIFO without a writer returns at once and `/proc/self/fd/<n>` names the held file.
- The deploy side's umask on the router: `Directory.create` (`mkdir 0o750`) and `Directory.write`
  (`0o640`) are subject to the deploy process umask. With umask 022 or 027 they give exactly
  the 0750/0640 the root reader requires; a stricter umask would make the reader refuse
  (INTAKE_PARENT/INTAKE_FILE), never accept more. The native mode sets umask 022 for the
  producer and measures the result (`_assert_intake`). The ForceCommand umask is unmeasured.

The scratch worktrees `p07r5a-src`, `p07r5a-main` and `p07r5a-lane` are removed after this
record; nothing else was touched.

## Design

`verify_bundle(data, provider, version) -> VerifiedBundle`, pure, no filesystem effect (round 4,
unchanged except that the bundle bound is now the shared helper `_bundle_bound(row)`, the same
expression):

1. `data` must be `bytes` (BUNDLE_INPUT); `(provider, version)` must be tokens naming a row of the
   module-level `_APPROVED` table pinned in IMAGE source (BUNDLE_NOT_APPROVED). The one row:
   `claude_cli` `2.1.292`, member `artifact/claude_linux_arm64`, binary `claude`, artifact
   250798072 bytes SHA256 `24caa9e6...67e0`, tar 250808320 bytes SHA256 `ba65b816...d576`,
   installed tree `4e07572b...5238` (report.md round 2).
2. Bundle bound `tar_bytes + tar_bytes // 512 + 1 MiB` (BUNDLE_SIZE); the builder's fixed
   10-byte header (GZIP_ENVELOPE); one zlib gzip member (CRC32 and ISIZE checked, GZIP_INVALID),
   inflation bounded at `tar_bytes + 1` (TAR_SIZE), complete (GZIP_TRUNCATED), nothing after it
   (GZIP_SECOND_MEMBER, GZIP_TRAILING_BYTES).
3. SHA256 of the tar equals the pinned `tar_sha256` (TAR_DIGEST) BEFORE any parse.
4. Strict USTAR parse of exactly `artifact/claude_linux_arm64` then `manifest.json` (TAR_TRUNCATED,
   TAR_HEADER, TAR_NOT_USTAR, TAR_MEMBER_TYPE, TAR_MEMBER_META, TAR_MEMBER_SET, TAR_TRAILING_DATA).
5. Artifact size and SHA256 pins (ARTIFACT_SIZE, ARTIFACT_DIGEST); static ELF64 little-endian
   ident (ELF_HEADER) and AArch64 executable/shared target (ELF_TARGET), read, never executed.
6. The embedded manifest: ASCII JSON without duplicate keys, floats or constants
   (MANIFEST_INVALID), naming exactly this row, type-exact (MANIFEST_BINDING).

`install_tree(verified) -> report`, root-only:

- Pure recheck of the `VerifiedBundle` against the same pinned row, re-hashing the artifact
  (INSTALL_INPUT), then `euid == 0` (INSTALL_NOT_ROOT) before any filesystem call.
- `/data/bin` is held through `_directory`, which is `_walk` plus one check (round 5 structure):
  `_walk(path)` refuses a relative or non-normalized path, opens `/` and every component with
  no-follow `O_DIRECTORY` descriptors, and checks `/` and every component BEFORE THE LAST once,
  right before descending it, as a root-owned 0711/0755 directory (`_ANCESTOR_MODES`);
  `_directory` then requires the last component to be exactly root 0755 (`_PARENT_MODES`). Any
  refusal is INSTALL_PARENT (LIST_PARENT for the listing). One non-blocking `flock` on that
  descriptor serialises installers without adding a file to `/data/bin` (INSTALL_BUSY).
- `/data/bin/<provider>` is created root 0755 when absent (entrypoint.sh:372-380 provisions only
  `/data/bin`), recorded, else must be a root 0755 directory (INSTALL_PARENT).
- Existing `/data/bin/<provider>/<version>`: measured; equal pin is the idempotent
  `CLI_TREE_ALREADY_INSTALLED`, anything else is INSTALL_TARGET_DIFFERS and the target is never
  written.
- Otherwise `.staging-<version>-<32 hex>` (0700), `bin` (0700) and `bin/<binary>` via
  `O_CREAT|O_EXCL|O_NOFOLLOW` 0600, written, fchmod 0555, fsync; then `bin` and the stage widened
  to 0755 and fsynced. Each created name is recorded with its inode.
- Measured with the protected sibling `brain_root_policy.tree_sha256` (INSTALL_TREE_DIGEST),
  published with `renameat2(RENAME_NOREPLACE)` (INSTALL_TARGET_RACE), measured again at the
  final name (INSTALL_TREE_DIGEST).
- Any OSError is INSTALL_IO. On every failure the recorded names are removed newest first, only
  while still the recorded inode; anything not removed is returned in `CliInstallError.residue`.
- Loading: inside the `deploy.router` package it imports the policy and helper modules; as an
  IMAGE script it loads `brain_spawn_helper.py` then `brain_root_policy.py` by path with the
  root-owned, non-writable ancestor and file checks of `brain_root_policy._load_kernel`.
- Memory is about compressed bundle + tar + one artifact copy (~110 + 251 + 251 MB for the real
  pins) during verification; not measured.

`list_installed()`: read-only cli-list DATA; `/data/bin` held as above (LIST_PARENT); one row
per IMAGE-approved `(provider, version)` with state ABSENT, INSTALLED, DIFFERS (with the measured
digest) or REFUSED. No foreign directory names are listed; activation state is not reported.

`install_from_intake(provider, version)` (round 5), the root reader of the r4c deploy intake:

1. `_root()` FIRST (INSTALL_NOT_ROOT, before any filesystem call), then `_approved` (the IMAGE
   row and its bundle bound; BUNDLE_NOT_APPROVED).
2. `_walk("/data/releases")`: `/` and `/data` root-owned 0711/0755 ancestors; then the
   `/data/releases` descriptor must be exactly deploy 1003, group 1004, 0755 (the entrypoint
   provisioning row); `cli-intake`, `<provider>` and `<version>` each opened no-follow
   `O_DIRECTORY` from the held parent and required exactly 1003:1004 0750 (INTAKE_PARENT; a
   missing name too).
3. `record.json`, then `bundle.tar.gz`, each opened `O_RDONLY|O_NOFOLLOW|O_NONBLOCK` from the
   held version descriptor (a missing name or a link refuses INTAKE_FILE), then on the held
   descriptor: a regular file, 1003:1004, exactly 0640, one link (INTAKE_FILE);
   size within `_MAX_RECORD` (4096) or the row's bundle bound (INTAKE_SIZE); at most size + 1
   bytes read through that descriptor only; the full fstat stamp (device, inode, mode, owner,
   group, links, size, mtime, ctime) unchanged after the read (INTAKE_CHANGED).
4. The record (pure `_intake_record`): ASCII JSON (INTAKE_RECORD on a decode, JSON or recursion
   error), a dict with exactly the six r4c fields, `v` the int 1, provider and version equal to
   the request, state `ROOT_INSTALL_PENDING`, `bundle_sha256` 64 lowercase hex, `bundle_bytes`
   an int in (10, bundle bound], and the raw bytes equal to the canonical form r4c `_cli_write`
   writes (sorted keys, compact separators, ASCII, one LF). All INTAKE_RECORD.
5. The binding (pure `_intake_binding`): the bytes read have the record's size (INTAKE_BYTES),
   then its SHA256 (INTAKE_DIGEST).
6. An OSError on a held descriptor (fstat, read) is INTAKE_IO. Every descriptor is closed.
7. `verify_bundle(data, provider, version)` then `install_tree(...)`: the IMAGE pin stays the
   only authority; the record is advisory DATA. Nothing is ever opened for writing in the
   intake, renamed or removed there.

HELD seam (unchanged): `install_from_handoff()` and `main(["install"])` refuse
`CLI_INSTALL_HANDOFF_HELD` (exit 1, `{"reason":"CLI_INSTALL_HANDOFF_HELD","status":"REFUSED"}`);
`install` takes no path, an extra argument is an argparse exit 2. Nothing calls
`install_from_intake`; who runs it as root (a `main` action, a supervisor step, an operator
command) is Root's decision. `main(["list"])` prints the listing.

Out of scope and never done here: cli-activate, the `current` link, any ai-uid ownership, the
L0/lockdown/canary probes, execution of the CLI, publication of the `deciders.toml` tree pin
(still `""`; Root-accepted only after a measured native install).

## Round 5: the round-4 re-review finding and its closure

Finding (round-4 re-review of r4b): the ancestor guards of `_directory`,
`_check_directory(current, _ANCESTOR_MODES, code=code)` for `/` (round-4 module line 451) and
inside the component loop (line 456), had no biting control. The mutant that deletes both calls
survives: every existing bin-root case is still refused by the final exact-0755 check, and the
policy's own `tree_sha256` ancestor check refuses only after the staging effects.

Closure, item by item:

1. Structure. The two calls are now ONE call inside `_walk`'s loop that checks `/` and every
   component before the last, right before descending it. The last component is no longer
   checked twice (the round-4 loop also checked it against `_ANCESTOR_MODES`, which made the
   final check and the loop check overlap on the bin root). The acceptance set is unchanged:
   `_PARENT_MODES` is a subset of `_ANCESTOR_MODES` with the same type and owner clauses, so
   `/data/bin` is accepted exactly when it was before. `/` itself has no separate call left, so
   no unbitable "delete the `/` check only" mutant remains; the `/` iteration shares the one
   call, and a test cannot make the real `/` unsafe.
2. Native controls `_native_intermediate_ancestors` (called by `_native_parent_refusals` after
   `_native_exact_parent_mode`): the bin root stays root 0755 and empty while one intermediate
   ancestor (the fixture root, measured with lstat before each call, lesson 75) is made unsafe:
   group-writable 0775, owned by uid 1000, or replaced on the path by a symlink (`via -> real`,
   with `real/bin` root 0755; the bin root's own link was already `_native_parent_refusals`'
   case). Each must refuse INSTALL_PARENT for install and LIST_PARENT for the listing with zero
   effects (`_parent_refused`: the bin root's entries and mtime unchanged, empty residue). A
   0711 intermediate stays admitted (positive listing row ABSENT).
3. Biting mutant, by source trace (UNRUN): delete the `_check_directory(current,
   _ANCESTOR_MODES, code=code)` call in `_walk`'s loop. The walk then holds the 0775 or uid-1000
   fixture root; `_directory`'s final check passes the root 0755 bin root; `install_tree` locks,
   `_provider` creates `claude_cli`, `_stage` creates the staging tree, and
   `policy.tree_sha256(staging)` runs `helper._root_parents`, whose `_ancestor_refusal` lstats
   every parent with the modes {0711, 0755} and owner 0 and refuses the fixture root:
   INSTALL_TREE_DIGEST after effects (then cleaned up), not INSTALL_PARENT; the listing returns
   an ABSENT row instead of LIST_PARENT. Both RED. For the symlinked intermediate the biting
   mutant is "drop `O_NOFOLLOW` from `_DIRECTORY_FLAGS`" (the check sees the link's target): the
   walk follows `via`, stages under `real/bin/claude_cli`, and the policy's lstat of `via`
   refuses: INSTALL_TREE_DIGEST; the listing returns rows. The intake reader's
   `_walk("/data/releases")` uses the same call: `_native_intake_parent_refusals` makes the
   fixture root 0775 and requires INTAKE_PARENT (under the mutant the read passes and the
   install fails INSTALL_TREE_DIGEST at the same policy check).
4. Re-sweep of every guard of `_walk`, `_directory` and `_provider` (lesson 46); each single-check
   mutant and the control it turns RED, by source trace (UNRUN):

   | guard | single-check mutant | control that turns RED |
   |---|---|---|
   | `_walk`: `not path.is_absolute()` | drop the clause | `test_bin_root_walk_refuses_open_path_shapes[relative]`: `Path("relative/usr")`, `parts[1:]` is `("usr",)`, the walk holds `/usr` (root 0755, measured), the listing returns an ABSENT row |
   | `_walk`: normpath equality | drop the clause | `[not-normalized]`: `/usr/../usr` walks `/`, `usr`, `..`, `usr`, all admitted; rows returned |
   | `_walk`: `os.open("/")` OSError mapping | drop the `except` | `test_bin_root_walk_maps_an_unopenable_root`: injected EMFILE escapes raw |
   | `_walk`: loop `_check_directory(..., _ANCESTOR_MODES)` | delete the call | `_native_intermediate_ancestors` 0775 and uid-1000 cases (item 3) and `_native_intake_parent_refusals` 0775 |
   | `_walk`: component open OSError mapping | drop the `except OSError` | `[missing-component]` (raw FileNotFoundError, uid 1000) and native `actual_bin_root_missing_refused` |
   | `_DIRECTORY_FLAGS`: `O_NOFOLLOW` | drop the flag | native symlinked bin root, symlinked intermediate, symlinked provider directory, symlinked intake directory |
   | `_DIRECTORY_FLAGS`: `O_DIRECTORY` and `_check_directory`: `S_ISDIR` | overlapping pair: each single deletion is EQUIVALENT (the other refuses with the same code); deleting both bites | `_native_regular_file_parents`: a root 0755 regular file as the bin root (then INSTALL_IO for install, a REFUSED row for the listing) and as the provider directory (INSTALL_IO) |
   | `_check_directory`: `st_uid != 0` | drop the clause | native uid-1000 intermediate (INSTALL_TREE_DIGEST at the policy owner check) and foreign-owned provider directory |
   | `_check_directory`: mode not in set | drop the clause | native 0775 bin root, 0775 intermediate, 0711 bin root and provider |
   | `_directory`: final `_check_directory(..., _PARENT_MODES)` | delete the call | native 0711 bin root (installs) and, since the round-5 structure, the 0775 bin root (INSTALL_TREE_DIGEST); the round-4 note that this mutant did not bite the 0775 case no longer applies |
   | `_PARENT_MODES` | `= _ANCESTOR_MODES` | native 0711 bin root and 0711 provider directory install (round 4) |
   | `_ANCESTOR_MODES` | add 0o775 | native 0775 intermediate |
   | `_ANCESTOR_MODES` | drop 0o711 (narrowing) | `actual_intermediate_ancestor_0711_admitted_for_list` (the listing then refuses) |
   | `_provider`: open OSError mapping | drop the `except` | native symlinked provider directory (raw ELOOP, then INSTALL_IO in `install_tree`) |
   | `_provider`: `_check_directory(..., _PARENT_MODES)` | delete the call | native 0711 provider directory (installs) and foreign-owned provider directory (INSTALL_TREE_DIGEST) |
5. Census: the six new names are in `_native_*` returns, and the AST census counts 47 distinct
   native controls.

## Refusal codes, controls and named mutants (all UNRUN)

Each control changes one property and asserts the exact code. The mutant is the source change
that should turn that control RED (lesson 81); none was executed.

| code | control | named mutant that turns it RED |
|---|---|---|
| BUNDLE_INPUT | test_request_and_input_types_are_closed | drop the `type(data) is not bytes` guard: a bytearray verifies |
| BUNDLE_NOT_APPROVED | test_request_and_input_types_are_closed | drop the `_TOKEN` fullmatch: row `../2.1.292` is selected, refusal becomes MANIFEST_BINDING |
| BUNDLE_SIZE | test_bundle_bound_follows_the_pinned_tar_size | drop the length bound: limit+1 refuses GZIP_TRAILING_BYTES instead |
| GZIP_ENVELOPE | test_gzip_header_is_the_fixed_builder_envelope | drop the header comparison: zlib accepts the mtime/xfl/os/name/comment/extra variants |
| GZIP_INVALID | test_gzip_is_one_complete_member | drop the `zlib.error` mapping: a raw zlib.error escapes |
| GZIP_TRUNCATED | test_gzip_is_one_complete_member | drop the `eof` check: RED whichever prefix the zlib build yields (TAR_DIGEST or a verified bundle) |
| GZIP_SECOND_MEMBER | test_gzip_is_one_complete_member | drop the magic branch: GZIP_TRAILING_BYTES instead |
| GZIP_TRAILING_BYTES | test_gzip_is_one_complete_member | drop the `unused_data` check: bundle + NUL verifies |
| TAR_SIZE | test_decompression_is_bounded_by_the_pinned_tar_size | drop `len(payload) > tar_bytes`: the 1-byte-short pin verifies |
| TAR_DIGEST | test_unapproved_tar_is_refused_before_any_parse | move the digest after the parse: the zero tar refuses TAR_MEMBER_SET |
| TAR_TRUNCATED | test_tar_blocks_and_end_of_archive_are_strict | drop the whole-block check: the tar cut by one byte verifies |
| TAR_HEADER | test_tar_blocks_and_end_of_archive_are_strict | drop the checksum comparison: the flipped digit verifies |
| TAR_TRAILING_DATA | test_tar_blocks_and_end_of_archive_are_strict | drop the zero-tail strip: the non-zero last byte verifies |
| TAR_NOT_USTAR | test_pax_and_gnu_archives_are_refused | drop the magic check: the GNU archive verifies |
| TAR_MEMBER_TYPE | test_member_mutation_is_refused_with_its_own_code (+ PAX) | drop the typeflag check |
| TAR_MEMBER_META | test_member_mutation_is_refused_with_its_own_code | drop the metadata check |
| TAR_MEMBER_SET | test_member_mutation_is_refused_with_its_own_code | drop the name comparison: the renamed manifest verifies |
| ARTIFACT_SIZE | test_artifact_size_and_digest_pins_hold_inside_an_approved_tar | drop the size check: ARTIFACT_DIGEST instead |
| ARTIFACT_DIGEST | test_artifact_size_and_digest_pins_hold_inside_an_approved_tar | drop the digest check: the changed artifact verifies |
| ELF_HEADER | test_elf_header_is_read_even_for_an_approved_artifact | drop the ident check |
| ELF_TARGET | test_elf_header_is_read_even_for_an_approved_artifact | drop the target check: MANIFEST_BINDING instead |
| MANIFEST_INVALID | test_manifest_mutation_is_refused_with_its_own_code | drop the JSON error mapping |
| MANIFEST_BINDING | test_manifest_mutation_is_refused_with_its_own_code | drop the binding loop |
| INSTALL_INPUT | test_install_rechecks_the_verified_bundle_before_any_effect | skip the artifact re-hash in `_issued` |
| INSTALL_NOT_ROOT | test_install_refuses_nonroot_before_any_filesystem_effect (+ test_install_from_intake_refuses_nonroot_before_any_effect) | move `_root()` after `_directory(...)`: `os.open` is recorded, code becomes INSTALL_PARENT. For the intake: call `_root()` after `_read_intake` (os.open recorded, INTAKE_PARENT) or after `_approved` (the `agy_cli` request refuses BUNDLE_NOT_APPROVED) |
| INSTALL_PARENT | _native_parent_refusals (with _native_exact_parent_mode, _native_intermediate_ancestors, _native_regular_file_parents) | the round-5 sweep table above, one biting mutant per guard |
| INSTALL_BUSY | _native_busy_and_digest | drop `_lock` |
| INSTALL_TARGET_DIFFERS | _native_existing_target | report an existing target as installed without measuring |
| INSTALL_TREE_DIGEST | _native_busy_and_digest (+ uid-1000 test_installer_measures_with_the_protected_policy_sibling) | drop the pin comparison in `_measure` |
| INSTALL_TARGET_RACE | test_publication_never_replaces_an_existing_name (+ _native_race) | replace renameat2 NOREPLACE by os.rename |
| INSTALL_IO | _native_io_cleanup | drop the OSError mapping |
| LIST_PARENT | test_listing_refuses_an_unprotected_bin_root (+ test_bin_root_walk_refuses_open_path_shapes, test_bin_root_walk_maps_an_unopenable_root and the listing calls of the native parent cases) | drop the `_directory` check in list_installed; the walk-clause mutants of the sweep table |
| INTAKE_PARENT | test_intake_directory_maps_open_and_owner_refusals + test_intake_entries_are_exactly_deploy_owned (+ native `_native_intake_parent_refusals`) | drop the type, owner, group or mode clause of `_deploy_owned` (the type-file, owner-directory, group-directory and mode-directory rows). Natively: delete the `_deploy_owned` call on the releases descriptor (foreign-owned releases installs), the call in `_intake_directory` (0755 version installs), `O_NOFOLLOW` (the symlinked intake installs), the `_intake_open` mapping (missing version becomes INTAKE_IO), the `_walk` loop check (0775 ancestor becomes INSTALL_TREE_DIGEST) |
| INTAKE_FILE | test_intake_file_maps_open_and_owner_refusals + test_intake_entries_are_exactly_deploy_owned (+ native `_native_intake_file_refusals`) | drop each clause of `_deploy_owned`: type (FIFO row), owner, group, mode 0644 and 0600, the file-link clause (links-file row); applying the link clause to directories turns the directory and releases rows RED. Natively: mode 0644 and second link install; `O_NOFOLLOW` dropped from `_INTAKE_FILE_FLAGS` follows the link to a valid bundle and installs; the FIFO with the type clause dropped is read empty (INTAKE_BYTES); `O_NONBLOCK` dropped blocks the open until the 10 s watchdog fails the run; the `_intake_open` mapping dropped turns the missing record into INTAKE_IO |
| INTAKE_SIZE | _native_intake_read_refusals and _native_intake_record_size | drop `before.st_size > maximum`: bundle bound+1 is read and refuses INTAKE_BYTES; record `_MAX_RECORD+1` is read and refuses INTAKE_RECORD |
| INTAKE_CHANGED | _native_intake_read_refusals | drop the stamp comparison: the bundle grown by one byte during the read is read as size + 1 bytes and refuses INTAKE_BYTES |
| INTAKE_IO | test_read_intake_maps_parent_and_read_refusals + _native_intake_read_refusals | drop the `except OSError` of `_read_intake`: the injected EIO escapes raw |
| INTAKE_RECORD | test_intake_record_is_closed_canonical_and_bound_to_the_request (21 rows; + native other-state record) | one row per clause, each canonical except its own property: `v` value, `v` type (true), provider, version, state, digest fullmatch (uppercase, short), digest type (int: raw TypeError), size type (float), size lower and upper bound, field set (extra field; missing field raises a raw KeyError), dict type (an array of the six names: raw TypeError), canonical bytes (spaced, unsorted, no LF, CRLF), the ValueError mapping (non-ASCII, not JSON), the RecursionError mapping (deep nesting, see UNMEASURED) |
| INTAKE_BYTES | test_intake_binding_refuses_other_bytes | drop the size comparison: the appended and the shortened bundle refuse INTAKE_DIGEST instead |
| INTAKE_DIGEST | test_intake_binding_refuses_other_bytes (+ native same-size changed byte) | drop the digest comparison: the flipped bundle of the same size is accepted (natively it then reaches verify_bundle and refuses GZIP_INVALID) |
| CLI_INSTALL_HANDOFF_HELD | test_root_handoff_and_invocation_point_are_held | make the seam return a report: `main(["install"])` exits 0 |

Further controls: `test_cleanup_removes_only_recorded_inodes` (drop the inode comparison in
`_remove`); the builder binding (`test_builder_bundle_verifies_to_the_reported_tar_identity`);
`test_production_row_binds_builder_pins_report_and_decider_profile`;
`test_refusal_codes_are_closed_and_each_has_a_named_control` (AST census, codes = REFUSALS =
controls); round 5: `test_intake_constants_equal_the_deploy_intake_producer` (lesson 10: the six
r4c constants, `RELEASES`, `DEPLOY_UID`, `RELEASE_GROUP`, `Directory.write`'s default 0o640 and
`Directory.create`'s `mkdir` literal 0o750, and the entrypoint row `/data/releases:1003:1004:755`;
mutant: change any copied value) and `test_deploy_producer_intake_is_accepted_by_the_root_reader`
(the real r4c `Receiver.cli_install` writes the intake at uid 1000; `_intake_record`,
`_intake_binding` and `verify_bundle` accept exactly its bytes; mutant: `_canonical_record`
without the final LF or with spaced separators; `sort_keys=False` is no mutant of this control,
since the parsed dict keeps the producer's sorted order, and the record test's `unsorted` row
bites it).

## Native root control (UNRUN)

`_native_cli_install_main`, entered only by `python tests/unit/deploy/test_brain_cli_install.py
--root-native-cli-install` as actual Linux root with the repository on the import path (the
`--root-native-policy` convention of test_brain_root_policy.py; no skip: `ROOT_NATIVE_INFRA`
otherwise). It works under a fresh `/run/brain-cli-install-fixture-*` 0755 with `_BIN_ROOT` and,
for the intake, `_RELEASES` moved there, a builder-made synthetic bundle and the matching
synthetic pins. In order:

- parents: bin root 0711 (install and listing, zero effects) and provider directory 0711; an
  intermediate ancestor 0775, uid 1000 or symlinked (install and listing, zero effects) and 0711
  admitted; a root 0755 regular file as bin root (install and listing) and as provider; bin root
  0775 / symlink / missing; provider foreign-owned / symlink. Each changed mode or owner is
  measured with lstat before its call (lesson 75);
- the positive install with modes, owners, single link, content, no staging residue and
  `policy.tree_sha256 == builder candidate pin`; listing ABSENT then INSTALLED; equal-digest
  rerun idempotent with the same inodes; tampered and foreign-owned targets never overwritten;
  concurrent flock BUSY; staged and published digest mismatch cleanups; a planted empty target
  never replaced; I/O failure cleanup and residue; a clean reinstall;
- the intake (round 5): the tree removed, the real r4c producer writes the intake as root under
  umask 022 with the deploy owner, group and modes (the `.transaction` lock pre-created as the
  deploy's), measured by `_assert_intake`; then INTAKE_PARENT (0775 intermediate ancestor,
  foreign-owned `/data/releases`, version directory 0755, symlinked `cli-intake`, missing
  version), INTAKE_FILE (bundle 0644, second link, symlink to a valid bundle, FIFO under a 10 s
  SIGALRM watchdog, missing record), INTAKE_SIZE (bundle over the row bound), INTAKE_DIGEST (one
  byte changed, same size), INTAKE_RECORD (canonical record of another state), INTAKE_CHANGED
  (the bundle grows while read), INTAKE_IO (EIO injected on the bundle read). Each refusal:
  exact code, empty residue, the whole intake tree's lstat stamps and file bytes unchanged
  (the reader writes nothing), the bin root empty with its mtime unchanged. Then the positive
  `install_from_intake`: CLI_TREE_INSTALLED with the pin and the builder content, the intake
  unchanged; the rerun is CLI_TREE_ALREADY_INSTALLED; the listing INSTALLED.

Its current cleanup-repair report carries 55 control names (47 before round 6, 48 after
the first r6a change). Which runner executes it natively is
Root's choice: `scripts/linux_gate.py router-pytest --root-control` accepts only `si9-fd3`,
`sbox-installed-role` and `sbox-installed-metadata` on main (lines 1899-1900), so no existing
runner mode starts it; no router or Docker leg ran here.

## Census follow-ups (HELD files, hunks only, not in this slice)

Unchanged from round 4 (measured on origin/main `bde66fb9e`; still unchanged up to `c809013a9`):

- `deploy/router/Dockerfile`: add `brain_cli_install.py` to `/usr/local/lib/trader-vps/` like its
  siblings (line 95, `--chmod=0644`).
- `scripts/deploy/build_image_context.py` `ROUTER_FILES` (lines 44-66, 21 entries): add
  `"brain_cli_install.py"` between `brain_account_operations.py` and `brain_clock_probe.py`.
- `scripts/container_checks.py`: `SOURCE_FILES` (line 65) and `BAKED_FILES` (line 88); plus the
  C8-C14 checks and M82-M84 mutations of PLAN B10.
- `deploy/router/README.md` line 348 router-file count: requalify, then +1.
- Tests that pin those censuses move in the same commits (rule 6).
- The `trader_release.py` `cli-install`/`cli-list` wiring is the r4c hunk; the root invocation of
  `install_from_intake` stays behind the HELD seam until Root decides it; `release_manifest.py`
  rows and the `brain.cli.tree.v1` pin in `deciders.toml` likewise.

OPEN: Linux x86 focused legs and native router legs of the test module (including the native root
mode and a runner for it), integration of the lane builder and the r4c hunk before this test
hunk, Root's integration of both hunks after the Phase 5/6 input and role qualification, the
root invocation point of `install_from_intake`, the census hunks above, cli-activate (BLOCKED,
see README.md), account custody, sign-in, canary, B12, phase gates, integrated review, merge and
release. No gate, phase or native GREEN is claimed.

## Round 6 r6a continuation (2026-11-17)

Owner: Codex P7 01a1e726-55ac / win-naji, installer-control helper. Continues the stopped
`claude/p07-intake-controls-r6a` at `0eb40fd6b48ab87676304630aea007ffb550fb2f` under Root's
Phase 7 continuation claim. Only this record and the existing test hunk change; the 945-line
installer hunk is byte-identical. The round-5 identities and results above remain historical.

The source-only review MINORs are now addressed by these unrun controls:

- `test_intake_directory_maps_open_and_owner_refusals` (2 cases) calls the real
  `_intake_directory` with an open failure and a wrong-owner descriptor. Changing either
  caller's `INTAKE_PARENT` code makes its exact-code assertion fail; a retained descriptor
  is recorded in `held`, so the enclosing owner can close it.
- `test_intake_file_maps_open_and_owner_refusals` (2 cases) calls the real `_intake_file`
  with those failure sites and asserts `INTAKE_FILE`, plus closure of the descriptor opened
  before the owner refusal. This covers each call site's code instead of supplying the
  expected code directly to `_deploy_owned`.
- `test_read_intake_maps_parent_and_read_refusals` (3 cases) exercises the releases walk,
  releases-owner check and a held read's OSError. It asserts `INTAKE_PARENT` or `INTAKE_IO`
  at the original sites and their descriptor retirement. The walk double explicitly binds
  the caller's original code; the read uses the actual original outer error mapping.
- The existing `_deploy_owned` table gains `group-directory`, the missing concrete
  directory-group witness. Its original body and all original cases remain unchanged.
- `_native_intake_record_size` writes exactly `_MAX_RECORD+1` bytes to the existing real
  producer's `record.json`, checks the actual size, requires `INTAKE_SIZE` without effects,
  restores the original bytes and rechecks the whole intake. Dropping the size guard reaches
  the parser and returns `INTAKE_RECORD` instead. It is distinct from the kept bundle cap
  control. Native control count is now 48.
- `_native_cli_install_main` checks `/` and `/run` by `lstat` before `mkdtemp`: both must be
  actual directories owned by uid 0 at 0711 or 0755, the original ancestor modes. A failure
  is `ROOT_NATIVE_INFRA`, never a product refusal or an implicit chmod of the environment.

Static proof: all 101 original top-level definitions are unchanged except the existing
owner-table decorator (one added row, original function body intact) and the native main's
new preconditions/call. Four new definitions; the three refusal-map entries now point at
their new call-site controls, while their original controls remain present. 36 pytest
functions / 120 cases by literal
AST count; every literal parametrize name excludes reserved `request`. Ruff and formatting
pass using the actual target path via `--stdin-filename`; no test or product module was
imported or executed on Windows. The first lint used a scratch `.cache` pathname and missed
the existing test-file overrides; that refusal, the two subsequent source lint findings
and a too-narrow proof expectation are preserved with the corrected outputs.

Evidence: `.cache/p7-claude-provider/continuation-20261108/r6a-intake-controls/` holds the
original bytes, proposed test source, `STATIC_PROOF.json`, and command outputs. Strict
mypy with the ten explicit transitive source inputs passed (`Success: no issues found in
10 source files`). The earlier two incomplete-input attempts failed on eight missing-import
/type findings and stay preserved; they are not product failures. The earlier 1521-pass Linux A/B and
native B receipts cover the lane's original 3-path scope, not this unapplied test hunk.
All eight added ordinary cases and the added native control remain UNRUN-PENDING-LINUX;
Root must assemble the r4c intake and installer hunks before affected checks. Native root
runner selection, actual install, activation and whole-phase acceptance remain OPEN.


## Full-review cleanup repair (2026-11-17)

The independent whole-installer review found four MAJOR issues in the original implementation.
Its complete findings remain in
`.cache/p7-claude-provider/continuation-20261117/full-installer-review.json`.
This repair changes only the existing installer and control hunks. Original refusal codes,
IMAGE approval rows, tar/ELF validation, no-follow flags, root ownership and modes, no-replace
publication, intake contract and the HELD invocation point remain fixed.

- **F1: cancellation cleanup debt.** `install_tree` keeps the original `BaseException` object.
  Cleanup runs newest-first and merges unresolved owned names into a fixed
  `CLI_INSTALL_CLEANUP_RESIDUE:` JSON note; `CliInstallError.residue` keeps the same public
  shape and original code. A cleanup interruption is noted as `CLI_INSTALL_REMOVE_FAILED`
  and subsequent recorded names are still attempted. No bundle bytes or arbitrary paths
  are added to a note. OSError retains its existing public INSTALL_IO mapping and its
  original suppressed context; previously attached fixed cleanup notes survive that mapping.
- **F2: creation bookkeeping.** Before exclusive mkdir/open, `_Created` records an unresolved
  obligation with no inode identity. Successful metadata binds it to the actual inode. If
  metadata fails persistently, the name remains explicit residue, never an empty-success
  result and never an unconditional unlink/rmdir. If creation itself may have failed, the
  same conservative obligation is reported unless absence is actually observed.
- **F3: the rename boundary.** Before rename, the staged inode record carries its possible
  final name. Cleanup checks the staged name and then the final name, deleting only the
  recorded inode. An unrelated final name is preserved and reported; if both names are
  absent after an attempted rename the final name remains uncertain debt. Normal successful
  return converts the record to the final name as before.
- **F4: descriptor retirement.** `_close_all` attempts every owned descriptor once and never
  retries a numeric descriptor after ambiguous close. The first operation error is retained;
  fixed `CLI_INSTALL_CLOSE_FAILED` notes record retirement failures. A successful operation
  followed by a close failure raises instead of reporting success, retaining the names that
  may remain. `_walk` transfers its new descriptor before retiring the prior one; on failure
  the new descriptor is also retired. The same pattern covers directory checks, created
  files/directories, provider opens, intake files and the full intake descriptor stack.

The new ordinary controls cover actual close-then-error retirement, preserving cancellation,
refusing success after a failed close, intake stack retirement on success and failure,
unknown-identity debt without blind deletion, dual-name uncertainty, the actual walk transfer
with one or both close calls failing after retirement, and a successful publish
followed by failed retirement. Seven native control results cover actual staging cancellation
with and without failed unlink, persistent metadata failures after mkdir and file creation,
cancellation immediately after the real no-replace rename, preservation of an unrelated final
name, and continued retirement of every descriptor including the flock owner. The metadata
fault uses actual created descriptor identities rather than reading `/proc` recursively from
the global fstat replacement. These controls are **UNRUN-PENDING-LINUX**; their mutant claims
are source traces, not measured runtime results.

Evidence: `.cache/p7-claude-provider/continuation-20261117/installer-cleanup-repair/` contains
original bytes, exact proposed source, `CANDIDATE_SOURCE_PROOF.json`, lint/type outputs and
original failed drafting checks. Ruff is clean on both source files. The final strict mypy
run passed with ten explicit transitive source files. Independent review and all new
runtime checks remain OPEN; the previous 1521-pass legs do not qualify this changed source.


Independent cleanup-repair source review: CLOSED0 on the exact installer source SHA256
`9d430f8feb1e95d6d113b0796e032a969d771259b77ed4e052e24cb42b35d2d1` and test source SHA256
`0c14dc3999855fc72008db24aee6c9109ac2e29df49db2b21ad55f43ad1e1055`, preserved in
`installer-cleanup-repair-review.json`, SHA256
`7fb49645d72f007ed81c280c95945341c0cfe95ca427a704be181f3c812c42b0` at the existing
continuation-20261117 evidence path. Source commit `e334a046b7f5d32e44095c8ecbcf40c770e733dd`.
The final strict mypy run passed on ten source files. Runtime checks remain UNRUN.


## Current literal contract assertions (2026-11-17)

Current canonical pre-gate `42f09de2` with self-oracle guard `d01b18e0` rejected
unpinned subject constants on frozen `6fd22da8`; its terminal RED remains recorded.
The earlier pre-gate GREEN is historical under its earlier tool. This repair adds
independent literal expectations; product bytes and all native55 function ASTs
remain unchanged. Independent source review is PASS_SOURCE_ONLY in
`literal-guard-repair/literal-pin-review.json`. All runtime evidence remains pending.

Current applied test (2491 lines): `ce2576801aa00edce6a0c12a500b8a861683ba9137e646e250312281e2764953`.
Current new-file patch: `cb19b2e14d00fe1b90473633d921e8c948454cdece4d618287edadc1fb8d05ee`.
Qualification source: `10e4d2f89a342df962dc9592c120db443d112292`; tree `3eaaee21f8809d335fb97ecd2d8f406454349420`.
Current pre-gate completed GREEN (static); no Linux/native execution is claimed here.


2026-11-24 supersession: the former current source/count/hash rows above are historical. Approved P7-S1/S2 and the property refusal-set cross-impact now use the exact identities and retained-control accounting in [RECORD-p7-s2-20261124.md](RECORD-p7-s2-20261124.md). Original source review and GREEN proof stay bound to their original bytes; new runtime remains pending its receipt.
