# RECORD r4b: B10 IMAGE CLI bundle verifier and tree installer (new-file hunk set)

Status: DELIVERED AS HUNKS ONLY. Every test is **UNRUN-PENDING-LINUX**. The evidence in this
record is static only: git apply, ruff, ruff format, mypy and an AST census, run in a scratch
worktree on the Windows host (no pytest, no product-code execution). The first draft of this
record also cited a stdlib probe run on the Windows host; that probe is WITHDRAWN and is not
evidence (NO-WINDOWS-TESTS-20261112); the assumptions it covered are UNMEASURED-PENDING-LINUX
(Verification, below).
Lane `claude/p07-lane`, round 4, slice branch `claude/p07-cli-install-image-r4b` from lane head
`095e090c4bfbe6c7108cc639aecced2edeec5715`. Root release (c), ANSWER 2026-11-12 18:51 UTC:
bundle intake and cli-install are delivered as hunks; no PR, merge, native window, provider
execution, sign-in, tree-pin publication or phase acceptance follows from this record.

Plan reference: `.cache/brain-design/PLAN.md` B10 "CLI bundles" (lines 1112-1117) and
"Must NOT" (1132-1136); `deploy/router/brain_root_policy.py` docstring lines 11-14 ("The bundle
producer and installer must use this exact versioned algorithm"); report.md round 2 pins.

## The hunk set

| patch | target (new file) | patch SHA256 | applied blob | applied file SHA256 | lines |
|---|---|---|---|---|---|
| `deploy__router__brain_cli_install.py.patch` | `deploy/router/brain_cli_install.py` | `a856a284e041ff07138ca84fcfcbb3353783ce2b15aae6d4e325fb64487fd028` | `ee593f104a4b170594f05228464fe3dbf1ae1bcd` | `5edf72ba13e44da3e92dc10ba80dbd9671eb1cf85f22ca4e05b49f09b6fec643` | 745 |
| `tests__unit__deploy__test_brain_cli_install.py.patch` | `tests/unit/deploy/test_brain_cli_install.py` | `8cd3a22cd2273efd299a855ab789c19ae51cbd39abc999bc59b03c96df9fbb3b` | `2208425e72bd3975acdeb3e6b63608b22c6fb9a0` | `bc17dd6222a2e203cd8d7f9a5e538680f2ca38e7ee7839b68e421df366bb1fe2` | 1171 |

The module patch is unchanged since the first draft; the test patch was regenerated in the
review fix of round 4 (exact-0755 parent controls, below).

Hunk index entries (the content rule 9 asks of `hunks/README.md`; that shared index is left
to the lane integrator so parallel round-4 slices do not write the same file):

- Base commit: origin/main `715900d76001902193533e55603a92724bd564ae`, measured with
  `git fetch origin main` immediately before the review-fix verification. The first draft was
  verified on origin/main `bde66fb9ea0fbae1177a58e616c5f375a99fefd8` and drafted on
  `abb1feacdd61ce9ca694f1984f30043d89d3bef4`; every consumed dependency blob below is identical
  on all three (`git ls-tree`).
- Blob of each target on that base: none. Both paths are absent on origin/main (and on the
  lane), so both patches are pure new-file diffs; no existing line is removed or changed.
- Open branches in `open_branch_files.txt` that change either target path: none (no row for
  `deploy/router/brain_cli_install.py` or `tests/unit/deploy/test_brain_cli_install.py`).
- Tests covering the module: `tests/unit/deploy/test_brain_cli_install.py` (this hunk set),
  25 test functions, 71 cases by static count of the parametrize lists, plus the explicit
  native root mode `--root-native-cli-install`. All UNRUN-PENDING-LINUX.

## Consumed inputs and their open branches (measured, read only)

The module reads, never edits: `deploy/router/brain_root_policy.py` (`tree_sha256`, blob
`8b87bd694e190bc62dab7d38fb0763a996a882df`), `deploy/router/brain_spawn_helper.py`
(`HelperError`, blob `566f881c233d026f4d4959598029c8f06dd65db0`), and through the policy module
`deploy/router/brain_account_homes.py` (blob `b1d234313bff8699f1a765b43be9bac258559d6b`). The
tests read `src/trader_safebox/attestd/data/deciders.toml` (blob
`9438e478a067846064c78ef454d93e6cf002ff93`). All four are HELD or Phase 5/6 files; none is edited.

Eleven open branches list these files in `open_branch_files.txt`: codex/p5-live-runtime-inputs,
p5-native-async-publication, p5-native-contract-price, p5-native-order-machine,
p5-native-paper-clock, p5-native-paper-funding, p5-native-paper-issuer, p5-native-paper-plans,
p5-native-reconciliation-runtime, p5-store-health, p5-system-startup-recovery. Their three-dot
diffs are uninformative (multiple merge bases; the whole file shows as added), so the branch-head
blobs were compared directly: helper, account homes and deciders.toml are byte-identical to main
on all eleven; `brain_root_policy.py` is blob `833002d9b3996c739a795481c3198a8348da96a4` on all
eleven, which differs from main by exactly one line (`_PRODUCTION_PROBE_SHA`). `tree_sha256`,
`_tree_file` and the ancestor rules this installer consumes are unchanged on every one of them.

## Dependency: the lane builder must be on the integration base

The IMAGE module imports nothing from the laptop builder: canonical form is pinned by the tar
SHA256. The TEST hunk imports `scripts.deploy.build_claude_bundle` (lane blob
`933947b3a016d2bf76cdee81adfdcd4c85dca449`) and `scripts.deploy.verify_claude_bundle` (lane blob
`c9a6d4e26a3d8bf0518ca2186ecb7d26fa1eb541`) to build synthetic bundles and bind constants. Neither
exists on origin/main `bde66fb9e` or `715900d76`. The test hunk can therefore be integrated only on a base that
already contains the lane builder and verifier (and their tests); applied to bare origin/main it
fails collection and mypy, as measured below.

## Verification (own scratch only, static checks only)

Review-fix verification, scratch worktree
`git worktree add --detach .../scratchpad/p07r4b-fix4-verify 715900d76` (origin/main):

- `git apply --check -v` of both patches: exit 0 ("Checking patch ..." for both); `git apply -v`:
  exit 0, "Applied patch ... cleanly" for both; `git hash-object` of the applied files gives the
  blobs of the table above (`ee593f104a`, `2208425e72`).
- `ruff 0.16.10 check --no-cache` on the two applied files: `All checks passed!`, exit 0.
- `ruff format --no-cache --check`: `2 files already formatted`, exit 0.
- `mypy 2.4.0 --cache-dir=nul` (strict project config) on the two applied files, bare
  origin/main: **RED, exit 1, `Found 4 errors in 1 file (checked 2 source files)`**:
  test lines 41 and 42 `Module "scripts.deploy" has no attribute "build_claude_bundle"` /
  `"verify_claude_bundle"` [attr-defined], and lines 148 and 479 `Returning Any from function
  declared to return "bytes"` [no-any-return] (calls into the missing builder). All four are the
  missing dependency above; the module itself has none.
- The same mypy with the two lane files copied into the scratch tree (blobs `933947b3a0`,
  `c9a6d4e26a`, verified with `git hash-object`): `Success: no issues found in 2 source files`,
  exit 0; ruff check unchanged, exit 0.
- `--cache-dir=nul` because the venv launcher cannot create a directory in the session
  scratchpad (`PermissionError: [WinError 5] Access is denied: '.cache'`, measured in the first
  draft; the same limit round 1 recorded). It disables the cache only; config and strictness
  are unchanged.
- Static AST census of the applied files (parse only, nothing imported): 33 literal refusal
  codes raised = the 33 of `REFUSALS` = the 33 keys of the test's `_CONTROLS`; every named control
  function exists; 25 test functions, 71 cases by the parametrize lists; the native root mode
  names 23 distinct actual controls (21 before the review fix, plus the two exact-0755 ones).

UNMEASURED-PENDING-LINUX (no host run is cited for any of them). The verifier and its tests
rest on these assumptions; each is measured only by the Linux test named after it:

- Python's tarfile writes USTAR regular members with devmajor/devminor, uname, gname and prefix
  all NUL (bytes 265-511), as the strict `_header` requires of the builder's tar:
  `test_builder_bundle_verifies_to_the_reported_tar_identity` (the builder's own tar passes the
  strict parse) and `test_mutation_helpers_are_identities_on_the_built_bundle` (the repack
  helpers reproduce the builder's tar byte for byte).
- The builder's `GzipFile(filename="", mtime=0)` header equals `GZIP_HEADER`
  `1f8b08000000000002ff`, and the hand-built member equals the builder's gzip:
  `test_mutation_helpers_are_identities_on_the_built_bundle` (`_header() == install.GZIP_HEADER
  == built.bundle[:10]`, `_reencoded(...) == built.bundle`).
- What zlib yields for a stream cut by nine bytes (the eight-byte trailer and the last deflate
  byte): the control requires GZIP_TRUNCATED, i.e. `eof` still False after the bounded inflation;
  whether the inflated prefix is already the whole tar depends on the zlib build (system zlib on
  the Linux legs and the router): `test_gzip_is_one_complete_member`. The GZIP_TRUNCATED mutant
  below is RED either way.
- The production installed-tree pin `4e07572b...5238` re-derives from the artifact pins alone
  (bin 0755 row plus bin/claude 0555, 250798072 bytes, `24caa9e6...67e0`):
  `test_production_row_binds_builder_pins_report_and_decider_profile`.

The first draft's scratch worktrees (`p07r4b-main`, `p07r4b-verify`) were removed after it; the
review-fix scratch worktree `p07r4b-fix4-verify` is removed after this record; nothing else was
touched.

## Design

`verify_bundle(data, provider, version) -> VerifiedBundle`, pure, no filesystem effect:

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
4. Strict USTAR parse of exactly `artifact/claude_linux_arm64` then `manifest.json`: whole blocks
   and end-of-archive (TAR_TRUNCATED), header checksum and octal fields (TAR_HEADER),
   `ustar\0` `00` (TAR_NOT_USTAR), typeflag `0` only (TAR_MEMBER_TYPE), mode 0644, uid/gid 0,
   mtime 0, empty linkname, owner names, device fields and prefix (TAR_MEMBER_META), exact names,
   order and count (TAR_MEMBER_SET), nothing but zeros after the end (TAR_TRAILING_DATA).
5. Artifact size and SHA256 pins (ARTIFACT_SIZE, ARTIFACT_DIGEST); static ELF64 little-endian
   ident (ELF_HEADER) and executable/shared type, AArch64 machine 183, version 1, header size 64
   (ELF_TARGET). The ELF is read, never executed.
6. The embedded manifest must be ASCII JSON without duplicate keys, floats or constants
   (MANIFEST_INVALID) and name exactly this row: format, provider, version, artifact path, bytes,
   SHA256, installed-tree format and candidate tree pin, type-exact (MANIFEST_BINDING).

`install_tree(verified) -> report`, root-only:

- Pure recheck of the `VerifiedBundle` against the same pinned row, re-hashing the artifact
  (INSTALL_INPUT), then `euid == 0` (INSTALL_NOT_ROOT) before any filesystem call.
- `/data/bin` is held through no-follow `O_DIRECTORY` descriptors from `/`: every component root,
  0711/0755, `/data/bin` exactly 0755 (INSTALL_PARENT); one non-blocking `flock` on that
  descriptor serialises installers without adding a file to `/data/bin` (INSTALL_BUSY).
- `/data/bin/<provider>` is created root 0755 when absent (entrypoint.sh:372-380 provisions only
  `/data/bin`), recorded, else must be a root 0755 directory (INSTALL_PARENT).
- Existing `/data/bin/<provider>/<version>`: measured; equal pin is the idempotent
  `CLI_TREE_ALREADY_INSTALLED`, anything else (other digest, symlink, foreign owner, refused
  measurement) is INSTALL_TARGET_DIFFERS and the target is never written.
- Otherwise `.staging-<version>-<32 hex>` (0700) in the provider directory, `bin` (0700) and
  `bin/<binary>` via `O_CREAT|O_EXCL|O_NOFOLLOW` 0600, written, fchmod 0555, fsync; then `bin`
  and the stage widened to 0755 and fsynced. Each created name is recorded with its inode.
- Measured with the protected sibling `brain_root_policy.tree_sha256` (INSTALL_TREE_DIGEST),
  published with `renameat2(RENAME_NOREPLACE)` (INSTALL_TARGET_RACE: never even an empty
  directory is replaced), measured again at the final name (INSTALL_TREE_DIGEST).
- Any OSError is INSTALL_IO. On every failure the recorded names are removed newest first, only
  while still the recorded inode; anything not removed is returned in `CliInstallError.residue`.
- Loading: inside the `deploy.router` package it imports the policy and helper modules; as an
  IMAGE script it loads `brain_spawn_helper.py` then `brain_root_policy.py` by path with the
  root-owned, non-writable ancestor and file checks of `brain_root_policy._load_kernel` (the
  `brain_startup.py` structure), so policy and installer share one helper instance.
- Memory is about compressed bundle + tar + one artifact copy (~110 + 251 + 251 MB for the real
  pins) during verification; not measured.

`list_installed()`: read-only cli-list DATA; `/data/bin` checked as above (LIST_PARENT); one row
per IMAGE-approved `(provider, version)` with state ABSENT, INSTALLED, DIFFERS (with the measured
digest) or REFUSED. No foreign directory names are listed; activation state is not reported.

HELD seam: `install_from_handoff()` and `main(["install"])` refuse `CLI_INSTALL_HANDOFF_HELD`
(exit 1, `{"reason":"CLI_INSTALL_HANDOFF_HELD","status":"REFUSED"}`); `install` takes no path, an
extra argument is an argparse exit 2. Where root receives a deployed bundle and who calls
`install_tree` are Root decisions. `main(["list"])` prints the listing.

Out of scope and never done here: cli-activate, the `current` link, any ai-uid ownership, the
L0/lockdown/canary probes, execution of the CLI, publication of the `deciders.toml` tree pin
(still `""`; Root-accepted only after a measured native install).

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
| GZIP_TRUNCATED | test_gzip_is_one_complete_member | drop the `eof` check: the inflated prefix of the stream cut by nine bytes either is the whole tar (it then passes TAR_DIGEST and verifies) or is shorter (TAR_DIGEST); which one depends on the zlib build and is not measured; RED in both cases, the control expects GZIP_TRUNCATED |
| GZIP_SECOND_MEMBER | test_gzip_is_one_complete_member | drop the magic branch: GZIP_TRAILING_BYTES instead |
| GZIP_TRAILING_BYTES | test_gzip_is_one_complete_member | drop the `unused_data` check: bundle + NUL verifies |
| TAR_SIZE | test_decompression_is_bounded_by_the_pinned_tar_size | drop `len(payload) > tar_bytes`: the 1-byte-short pin verifies; the 10 MiB payload becomes GZIP_TRUNCATED |
| TAR_DIGEST | test_unapproved_tar_is_refused_before_any_parse | move the digest after the parse: the zero tar refuses TAR_MEMBER_SET |
| TAR_TRUNCATED | test_tar_blocks_and_end_of_archive_are_strict | drop the whole-block check: the tar cut by one byte verifies |
| TAR_HEADER | test_tar_blocks_and_end_of_archive_are_strict | drop the checksum comparison: the flipped digit verifies |
| TAR_TRAILING_DATA | test_tar_blocks_and_end_of_archive_are_strict | drop the zero-tail strip: the non-zero last byte verifies |
| TAR_NOT_USTAR | test_pax_and_gnu_archives_are_refused | drop the magic check: the GNU archive verifies |
| TAR_MEMBER_TYPE | test_member_mutation_is_refused_with_its_own_code (+ PAX) | drop the typeflag check: symlink/hardlink refuse TAR_MEMBER_META, directory/fifo other codes |
| TAR_MEMBER_META | test_member_mutation_is_refused_with_its_own_code | drop the metadata check: mode 0755, uid, gid, owner names, mtime, linkname verify |
| TAR_MEMBER_SET | test_member_mutation_is_refused_with_its_own_code | drop the name comparison: the renamed manifest verifies |
| ARTIFACT_SIZE | test_artifact_size_and_digest_pins_hold_inside_an_approved_tar | drop the size check: ARTIFACT_DIGEST instead |
| ARTIFACT_DIGEST | test_artifact_size_and_digest_pins_hold_inside_an_approved_tar | drop the digest check: the changed artifact verifies |
| ELF_HEADER | test_elf_header_is_read_even_for_an_approved_artifact | drop the ident check: the bad-magic/32-bit/big-endian artifact verifies |
| ELF_TARGET | test_elf_header_is_read_even_for_an_approved_artifact | drop the target check: MANIFEST_BINDING instead |
| MANIFEST_INVALID | test_manifest_mutation_is_refused_with_its_own_code | drop the JSON error mapping: a raw JSONDecodeError escapes |
| MANIFEST_BINDING | test_manifest_mutation_is_refused_with_its_own_code | drop the binding loop: the edited manifests verify |
| INSTALL_INPUT | test_install_rechecks_the_verified_bundle_before_any_effect | skip the artifact re-hash in `_issued`: INSTALL_NOT_ROOT instead on uid 1000 |
| INSTALL_NOT_ROOT | test_install_refuses_nonroot_before_any_filesystem_effect | move `_root()` after `_directory(...)`: `os.open` is recorded, code becomes INSTALL_PARENT |
| INSTALL_PARENT | _native_parent_refusals (its 0711 cases in _native_exact_parent_mode) | `_PARENT_MODES = _ANCESTOR_MODES`: the 0711 bin root passes `_directory` and the 0711 root-owned provider directory passes `_provider`; the policy's `_root_parents` (helper `_ancestor_refusal`, {0711, 0755}) admits both, so each of the two install calls returns CLI_TREE_INSTALLED instead of raising INSTALL_PARENT (by reading the source; UNRUN). Further cases, one biting mutant each: 0775 bin root, drop the mode clause of `_check_directory` (it then reaches tree_sha256, whose ancestor check refuses group write: INSTALL_TREE_DIGEST); symlinked bin root and symlinked provider directory, drop `O_NOFOLLOW` from `_DIRECTORY_FLAGS` (the link is followed and the staging tree, for the bin root case also the provider directory, is created under the link's target; then the policy's lstat ancestor check refuses the link: INSTALL_TREE_DIGEST); foreign-owned provider directory, drop the `st_uid != 0` clause of `_check_directory` (INSTALL_TREE_DIGEST at the policy's owner check); missing bin root, drop the `except OSError` mapping in `_directory` (a raw FileNotFoundError escapes) |
| INSTALL_BUSY | _native_busy_and_digest | drop `_lock`: the install proceeds under a held lock |
| INSTALL_TARGET_DIFFERS | _native_existing_target | report an existing target as installed without measuring: the tampered tree is accepted |
| INSTALL_TREE_DIGEST | _native_busy_and_digest (+ uid-1000 test_installer_measures_with_the_protected_policy_sibling) | drop the pin comparison in `_measure`: the zero pin installs |
| INSTALL_TARGET_RACE | test_publication_never_replaces_an_existing_name (+ _native_race) | replace renameat2 NOREPLACE by os.rename: the empty directory is replaced |
| INSTALL_IO | _native_io_cleanup | drop the OSError mapping: a raw OSError escapes |
| LIST_PARENT | test_listing_refuses_an_unprotected_bin_root (+ the 0711 and symlink listing cases of _native_parent_refusals) | drop the `_directory` check in list_installed: rows are returned. Natively, the listing calls of the 0711 and the symlinked bin root cases would return rows under `_PARENT_MODES = _ANCESTOR_MODES` and under dropping `O_NOFOLLOW` respectively; the install call before each is RED first under the same mutant |
| CLI_INSTALL_HANDOFF_HELD | test_root_handoff_and_invocation_point_are_held | make the seam return a report: `main(["install"])` exits 0 |

Correction in the round-4 review fix (lesson 46, equivalent mutant): the first draft named
"drop the final 0755 check: the 0775 root reaches tree_sha256" for INSTALL_PARENT. That mutant
does not bite. `_directory` checks every component, the last one included, against
`_ANCESTOR_MODES` {0711, 0755} inside its loop, so a 0775 bin root is refused there before the
final `_check_directory(current, _PARENT_MODES, ...)` runs; the control stays GREEN under it.
The exact-0755 guard (`_PARENT_MODES`) therefore had no control at either site, `_directory`
for /data/bin and `_provider` for /data/bin/<provider>, and `_PARENT_MODES = _ANCESTOR_MODES`
survived every test while a 0711 bin root or provider directory would install. The fix adds
`_native_exact_parent_mode` (called first by `_native_parent_refusals`): a 0711 bin root must
refuse INSTALL_PARENT for install and LIST_PARENT for the listing with zero effects (no entry,
directory mtime unchanged, empty residue), and a 0711 root-owned provider directory must refuse
INSTALL_PARENT and stay empty. The 0775 case is kept; it is refused by two checks (in the loop
and the final one), so neither single-check deletion bites it, and the mode-clause mutant named
above does. "Drop the final 0755 check" now bites the 0711 bin root case (not the provider case,
which `_provider` checks).

Further controls: `test_cleanup_removes_only_recorded_inodes` (mutant: drop the inode comparison
in `_remove`, the replaced foreign file is deleted); the builder binding
(`test_builder_bundle_verifies_to_the_reported_tar_identity`, every positive: mutant "builder
reports the SHA256 of the gzip bytes" makes every positive TAR_DIGEST);
`test_production_row_binds_builder_pins_report_and_decider_profile` (builder APPROVED_* pins,
member names, formats, verifier GZIP_HEADER, report.md literals, the re-derived tree pin and the
deciders.toml claude_cli binary path); `test_refusal_codes_are_closed_and_each_has_a_named_control`
(AST census, codes = REFUSALS = controls).

## Native root control (UNRUN)

`_native_cli_install_main`, entered only by `python tests/unit/deploy/test_brain_cli_install.py
--root-native-cli-install` as actual Linux root with the repository on the import path (the
`--root-native-policy` convention of test_brain_root_policy.py lines 871-908; no skip:
`ROOT_NATIVE_INFRA` otherwise). It works under a fresh `/run/brain-cli-install-fixture-*` 0755
with `_BIN_ROOT` moved there, a builder-made synthetic bundle and the matching synthetic pins:
bin root 0711 (install and listing, zero effects) / 0775 / symlink / missing and provider
directory 0711 (left empty) / foreign-owned / symlink refused, each changed root-directory mode
measured with lstat before its call (lesson 75); the positive install with modes, owners, single link, content, no staging residue and
`policy.tree_sha256 == builder candidate pin`; listing ABSENT then INSTALLED; equal-digest rerun
idempotent with the same inodes; tampered and foreign-owned targets never overwritten (DIFFERS,
REFUSED); concurrent flock BUSY; staged and published digest mismatch cleanups; a planted empty
target never replaced; an I/O failure removing every recorded name including a created provider
directory; a replaced name never removed and reported as residue; a clean reinstall. Which runner
executes it natively is Root's choice; no router or Docker leg ran here.

## Census follow-ups for the next round (HELD files, hunks only, not in this slice)

Measured on origin/main `bde66fb9e`; none of these files changed up to `715900d76`
(`git diff --stat`, empty):

- `deploy/router/Dockerfile`: add `brain_cli_install.py` to `/usr/local/lib/trader-vps/` like its
  siblings (line 95 copies `brain_spawn_helper.py brain_root_policy.py brain_release.py` with
  `--chmod=0644`); the by-path loader needs root owner and no group/other write.
- `scripts/deploy/build_image_context.py` `ROUTER_FILES` (lines 44-66, 21 entries): add
  `"brain_cli_install.py"` between `brain_account_operations.py` and `brain_clock_probe.py`.
- `scripts/container_checks.py`: `SOURCE_FILES` (line 65) and `BAKED_FILES` (line 88:
  `"/usr/local/lib/trader-vps/brain_cli_install.py": "deploy/router/brain_cli_install.py"`);
  plus the C8-C14 checks and M82-M84 mutations of PLAN B10.
- `deploy/router/README.md` line 348 states "17 router files ... (23 files total)"; `ROUTER_FILES`
  already has 21 entries on this base, so the count needs requalifying, then +1.
- Tests that pin those censuses (context manifest and container-check maps) move in the same
  commits (rule 6, pins move with their files).
- `deploy/router/trader_release.py` `cli-install`/`cli-list` wiring and the deploy-to-root bundle
  handoff stay behind the HELD seam until Root decides them; `release_manifest.py` rows and the
  `brain.cli.tree.v1` pin in `deciders.toml` likewise.

OPEN: Linux x86 focused legs and native router legs of the test module (including the native root
mode), integration of the lane builder before this test hunk, Root's integration of both hunks
after the Phase 5/6 input and role qualification, the census hunks above, cli-activate, account
custody, sign-in, canary, B12, phase gates, integrated review, merge and release. No gate, phase
or native GREEN is claimed.
