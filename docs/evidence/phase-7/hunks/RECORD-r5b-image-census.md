# RECORD r5b: B10 image census hunks for the root CLI installer `brain_cli_install.py`

Status: DELIVERED AS HUNKS ONLY. Every test named here is **UNRUN-PENDING-LINUX**. Under
NO-WINDOWS-TESTS-20261112 no test, probe or product code ran on the Windows host. The evidence
below is static only: `git apply`, `git hash-object`, ruff, ruff format, mypy and
`pregate.py --check-controls`, run in scratch worktrees of this slice.

Lane `claude/p07-lane`, round 5, slice branch `claude/p07-image-census-r5b` from lane head
`cbde3ecffafe070d0c64176a8f7c9f62f0fe1af8`. Root release (c), ANSWER 2026-11-12 18:51 UTC: the
Dockerfile, `scripts/container_checks.py` and `scripts/deploy/build_image_context.py` are HELD, so
the census arrives as exact hunks. Nothing here releases a PR, a merge, an image build, a native
window, a provider run, a sign-in or phase acceptance.

Plan reference: `.cache/brain-design/PLAN.md` B10 "Files" and "CLI bundles" (lines 1098-1117);
`hunks/README.md` "Dependency order for Root" step 3; the census follow-ups of
`RECORD-r4b-brain-cli-install.md` (on `claude/p07-cli-install-image-r4b`); AGENTS lessons 6, 48
and 53.

Out of scope, untouched on purpose: `trader_release.py` stays out of the image; the deploy
`ForceCommand`, `sshd_config` and the `supervisor_image.py` `trader-release` stub (Root's
release-channel integration, BLOCKED); `deploy/router/README.md` (its stale "17 router files"
line stays byte-identical); `hunks/README.md` and `report.md` (the integrator indexes this
record next round); `LEGACY_V1_SOURCE_FILES`.

## Base

- Patches made in a scratch worktree on origin/main `e5db4c059501e2168758daa4c4664ac25f57e7e4`.
- Verified in a fresh scratch worktree on origin/main `9702e44ca1bd66cfc6c22f97b9ea6df8de054816`
  (fetched immediately before verification).
- `git diff --stat 9a416db96 9702e44ca` (9a416db96 is the base the task named) touches only
  `docs/HANDOFF.md` and `docs/spec/readme-answers.md`, so every target blob below is the same on
  `9a416db96`, `e5db4c059` and `9702e44ca`.

## The hunk set

Every patch is `git diff --full-index` of one file, with 3 lines of context.

| Patch | Target | Blob on base | Applied blob | Applied sha256 | Lines (base → applied) | +/- | Patch sha256 |
|---|---|---|---|---|---|---|---|
| `deploy__router__Dockerfile.patch` | `deploy/router/Dockerfile` | `d8649cc9d4b856806519d0cfc4a3c99f6f100fa2` | `b3fb33f11f27ec2abedb374d6882363f6a76c491` | `2fd40cd2...2bfe` | 152 → 154 | +2 -0 | `90ed1c35...a5d0` |
| `deploy__router__.dockerignore.patch` | `deploy/router/.dockerignore` | `2040532ce0dacbd10fbf4fe245004a175433ab45` | `9ace9fa5339d0d015a40ffbd5d76638e59c4d891` | `9dc1ad38...b79e` | 27 → 28 | +1 -0 | `2bdce0c6...7b1a` |
| `scripts__deploy__build_image_context.py.patch` | `scripts/deploy/build_image_context.py` | `11bea3fb8662be1a9430839e9d02aeefdde3cca1` | `04c31361688fb7c4440e1857fe60d829f8e40af2` | `8fd254d0...4a70` | 723 → 724 | +1 -0 | `bb289997...f604` |
| `scripts__container_checks.py.patch` | `scripts/container_checks.py` | `3ca9de2055db760ad4f23f4e9ebb337f719b3035` | `d036f9ceab9712f21a4667034b3440f0f93620d2` | `0a278a2e...d759` | 2693 → 2695 | +2 -0 | `34613163...d8f0` |
| `tests__unit__deploy__test_image_context.py.patch` | `tests/unit/deploy/test_image_context.py` | `35f8094eb60a565d0235817c429d160c64dcc29a` | `83a14876257045c3d2bd9c497246febda62aa637` | `9725137d...6f85` | 762 → 782 | +22 -2 | `2a5aeb01...7f15` |
| `tests__unit__deploy__test_entrypoint_static.py.patch` | `tests/unit/deploy/test_entrypoint_static.py` | `33b6841eece9ba544f766c8030d8ce5c4f0a71f9` | `e29fa079806ecf459af0b0f4540004a10724ce52` | `dcc30d0d...2fe9` | 371 → 412 | +41 -0 | `90fd5e7f...0339` |
| `tests__unit__deploy__test_container_checks.py.patch` | `tests/unit/deploy/test_container_checks.py` | `6539d290f845c236d29040eeacef15c8f20e7bd6` | `26bca977c29609f90abae08f371a1968ed8eacc3` | `4030569f...8063` | 1421 → 1421 | +1 -1 | `8aab4f87...0711` |

Full sha256 values:
- Applied files:
  - Dockerfile `2fd40cd22a5ff925e7bdf66e4fa87e602f38e054adeaacdbb7e3a7f788382bfe`
  - .dockerignore `9dc1ad38447577db08b18e4c344e6e3e518766898bc5487e3478b5cb3b13b79e`
  - build_image_context.py `8fd254d0caf2164e062fc7efed2c27f859954ec7833782cf431a9fa0730b4a70`
  - container_checks.py `0a278a2e1126755a9c22dfbd0fed43baaaa63053f24f57de9b84b418ac4fd759`
  - test_image_context.py `9725137dd2e4b6abc883cd011f52d8c2fd691ea3dcacf743b06f700b425e6f85`
  - test_entrypoint_static.py `dcc30d0d697ebacf7c84724f1736d3b561bc741f387a007f31faad5f6dfe2fe9`
  - test_container_checks.py `4030569f2f2051a46cdbc969d3106f737ab0e62f2ec03743a280789a61958063`
- Patches:
  - Dockerfile `90ed1c3593a9777ce3366eddd0a4416c44b7a45a9d3298df07eea52f18a6a5d0`
  - .dockerignore `2bdce0c699c19392adf7a6c10363389667fdd0ab951ef50edb8a2249bcbe7b1a`
  - build_image_context `bb289997acbc08dec1c34b2eb64db3842987bc6d1808ba5ce2fca483dceef604`
  - container_checks `3461316339ac8d37bf8e601673a75f7d907d801ef755340fcbbe92a050e9d8f0`
  - test_image_context `2a5aeb018ab8aea8780a936e76be71e0b96b54b865d9b620fb2f3d885ec97f15`
  - test_entrypoint_static `90fd5e7f3e6200bfe88bc2e4315025b19bc20088b21220487f875921f8fd0339`
  - test_container_checks `8aab4f87fb13f0020c16c802a331e0438b7deb73d149c15a7ad4fa9407a0d711`

No whole-file sha256 of any of the seven base files is pinned anywhere in the tree:
`git grep` of the first 16 hex digits of each, on origin/main, returned nothing.

## What each row does

1. **Dockerfile** (one new row after line 99, plus one comment line):
   `COPY --chmod=0644 brain_cli_install.py /usr/local/lib/trader-vps/`.
   - Same directory as its siblings. `_load_image` (applied module lines 59-79) loads
     `brain_spawn_helper.py` and then `brain_root_policy.py` through
     `Path(__file__).absolute().with_name(name + ".py")`. Both are copied to
     `/usr/local/lib/trader-vps/` by line 95. It refuses any ancestor that is not a root-owned
     directory without group or other write. It refuses any sibling that is not a root-owned,
     single-link regular file without group or other write.
   - Mode 0644 is compatible with either of the two candidate invocation paths. Root's
     invocation decision remains HELD; this record does not choose or claim an active caller.
     - If Root chooses a direct `python3 -I -B <path>` invocation, Python needs read permission,
       not the execute bit on the module. `install_tree` still refuses `INSTALL_NOT_ROOT`
       before any effect; this does not itself authorize a direct invocation.
     - If Root chooses `supervisor_image._image_module`, its existing
       `_regular(path, 0, 0o644)` requires exactly 0644, root owner, no group or other write
       and one link. That candidate therefore requires this exact mode, unlike direct Python.
     - Existing 0644 peers are `brain_startup.py`, `brain_runtime_policy.py`,
       `brain_startup_coordinator.py` and the helper/policy row. The policy's by-path
       `_load_accounts` also needs `brain_account_homes.py` in this same library directory.
     - The two production modules pinned to 0555 by `brain_root_policy` remain
       `brain_account_homes.py` and `brain_clock_probe.py`; no installer 0555 pin exists.
   - No `--chown`. COPY's default owner is 0:0, as on the other 0644 rows.
     `container_checks._context_baked` accepts only `--chmod=0NNN` and `--chown=0:0` flags.
   - A separate row keeps line 95 byte-identical. Merging the installer into line 95 would
     change an existing line.
2. **.dockerignore**: `!brain_cli_install.py` after `!brain_root_policy.py`. It is inserted in
   the middle of the file on purpose: `test_image_registry_metadata.py` line 66 pins
   `patterns[-5:]`, and an appended line would turn that test RED.
3. **`ROUTER_FILES`**: `"brain_cli_install.py"` between `brain_account_operations.py` and
   `brain_clock_probe.py`, in the tuple's ASCII order (`cli` < `clock`).
4. **`SOURCE_FILES` and `BAKED_FILES`**: `"deploy/router/brain_cli_install.py"` and
   `"/usr/local/lib/trader-vps/brain_cli_install.py": "deploy/router/brain_cli_install.py"`,
   each placed after its `brain_root_policy.py` row (91 characters, one line).
   `LEGACY_V1_SOURCE_FILES` is untouched, so v1 receipts stay readable. As with every earlier
   growth of `SOURCE_FILES`, there is no legacy-v2 set. A v2 manifest or report pinned to the
   21-entry set is refused (`SOURCE_SCOPE` / `REPORT_SOURCE_PINS`) after integration. No tracked
   test or evidence file reads such a report: `grep source_pins docs/evidence` finds nothing, and
   the test reports are synthetic.
5. **Tests**: the exact router set, the dockerignore allow set and the three counts, plus two
   new controls (listed below).

### Non-additive lines (only these three, all literal counts)

- `tests/unit/deploy/test_image_context.py` (in
  `test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels`):
  - `assert len(router) == 21` becomes `== 22`;
  - `assert len(output) == 30` becomes `== 31`.
- `tests/unit/deploy/test_container_checks.py` (in
  `test_manifest_detects_changed_source_and_changed_build_artifact`):
  - `assert len(files) == 21` becomes `== 22`.

Why each is unavoidable:
- `router` is the exact closed `ROUTER_FILES` set. `output` is that set plus the 9 generated
  context entries (manifest, lock, bootstrap wheel, `source.json`, Core subsets, four wheels).
  `checks.manifest` returns one pin per `SOURCE_FILES` entry.
- The source census grows by one name, so each literal count grows by exactly one. Kept at 21
  or 30, each assert goes RED.
- Lesson 48: source, COPY and provenance censuses move together, with their dependent literal
  counts, in the same change. Lesson 6: pins move with their files.
- The test name's "closed25" is left as it is. Renaming it would change one more existing line,
  and the name already disagreed with the counts on main.

Every other line in the set is added. No existing line of the four source files changes.

## Every registry or census of the router library, measured

Search on origin/main:
- `git grep` of `brain_startup_coordinator.py` and `brain_runtime_policy.py`;
- the same for `brain_release.py`, `brain_account_operations.py`, `safebox_state.py`,
  `brain_startup.py` and `lib/trader-vps`;
- `ROUTER_FILES`, `SOURCE_FILES`, `BAKED_FILES` and `LEGACY_V1_SOURCE_FILES`;
- every reader of `Dockerfile`, `.dockerignore`, `container_checks` and `build_image_context`,

across `deploy/`, `scripts/`, `src/` and `tests/`.

| Census | Hunk? | Measured reason |
|---|---|---|
| `Dockerfile` COPY rows | yes | The image needs the module beside its siblings. |
| `.dockerignore` allow list | yes | It starts with `*`. Without the allow line, the new COPY row's source is excluded from the build context. |
| `build_image_context.ROUTER_FILES` (lines 44-66) | yes | `context_files` copies exactly these names into the context. The COPY source must be in the context. |
| `container_checks.SOURCE_FILES` and `BAKED_FILES` | yes | Two existing tests pin them: `test_source_identity_covers_every_actual_router_context_input` requires `SOURCE_FILES` == `ROUTER_FILES`, and `test_baked_source_identity_covers_actual_docker_copy_destinations_and_aliases` requires `BAKED_FILES` == the Dockerfile COPY map. In the source, `_context_baked` raises `CONTEXT_COPY_SCOPE` for an unmeasured COPY row. |
| `test_image_context.py` lines 185-217 (the exact 21-name router set, counts 21 and 30) | yes | Set equality and both counts go RED. |
| `test_entrypoint_static.py` line 102 (`allowed == {...}`) | yes | Set equality goes RED. The copy lists at lines 143-177 select only the account, coordinator and wildcard rows, so they are unaffected and unchanged. |
| `test_container_checks.py` line 247 (`len(files) == 21`) | yes | The count goes RED. Every other use there (lines 212, 253, 363, 1133, 1216, 1235, 1300, 1315, 1356, 1385, 1421) is generic over the tables or uses `LEGACY_V1_SOURCE_FILES`. |
| `test_image_registry_metadata.py` line 66 (`patterns[-5:]`) and its `excluded()` emulation | no | The new line is not among the last five patterns. Read through `excluded()`, `brain_cli_install.py` is admitted, because the last match is `!brain_cli_install.py`. The file is unchanged and stays GREEN; it is a covering test. |
| `scripts/linux_si9_root_control.py` `ROLE_LIBRARY_MODES` (lines 110-122) and its consumer `_role_copy_cohort` (lines 964-965) | no | This is the SBOX-role native control's library cohort: it writes exactly these 11 modules into the test container's `/usr/local/lib/trader-vps` before the role runs. It is not an image census: `safebox_state.py`, which the Dockerfile bakes at line 97, is absent from it too. `ROLE_REQUIRED_SOURCE` (line 137) derives from it, so adding the installer would make every SBOX role payload require a module the SBOX role never loads. No test compares it with the Dockerfile, `ROUTER_FILES` or `BAKED_FILES`: `test_linux_si9_root_control.py` line 390 uses `ROLE_REQUIRED_SOURCE` generically. It stays GREEN and is not stale. |
| `deploy/router/supervisor_image.py` installation anchors (lines 1200-1215, `BrainInstallationOwner.__init__`) | no | The anchors cover only the files the brain installation owner itself consumes: kernel, `supervisor_image`, helper, policy, export loader, startup, runtime policy, coordinator, the two 0555 modules, `brain_account_operations`, the policy DATA and the signed release's trust and deciders files. That owner never loads the installer, and the installer's root invocation is HELD (`CLI_INSTALL_HANDOFF_HELD`, a Root decision). `safebox_state.py`, also baked, is not anchored either. An anchor would make the owner refuse over a file it does not run. The file is also outside this slice, because Root holds the trader-release stub. |
| `tests/unit/deploy/test_brain_clock_daemon_relay.py` (lines 53-54, 748) and `test_brain_status_cancel_native.py` (lines 47-50, 612) | no | These are per-test LIB fixtures with exact sha pins for the modules their daemons load. They are not image censuses and do not load the installer. |
| `scripts/linux_gate.py` `_ROLE_HELPER_IMPORTS` (line 3209) | no | This is an import allowlist for the captured `build_image_context` source. The new `ROUTER_FILES` string adds no import. (`linux_gate.py` is also forbidden to this lane.) |
| `deploy/router/README.md` line 348 ("17 router files ... (23 files total)") | no (task) | Already stale on main, which has 21 and 30. It stays byte-identical. After this census it would read 22 router files and 31 files; Root requalifies it. |

Pre-existing gap, not repaired here:
- On main, `.dockerignore` never re-admits `brain_account_operations.py`, `safebox_state.py` or
  `release_manifest.py`, yet the Dockerfile COPYs the first two (lines 96-97). This is from
  reading, through the same last-match rules `test_image_registry_metadata.excluded()` encodes.
  No build was run.
- So on bare main plus these hunks, a Docker build that honours `.dockerignore` still stops at
  line 96, before the new row.
- HANDOFF on main records the repair on `claude/p6-si9-init` (`ef11f7bd7`, review item R8: three
  admits plus a test that every COPY source is admitted). This slice does not touch those lines.

## Dependency on the installer hunk

- **Apply order.** First apply r4b's `deploy__router__brain_cli_install.py.patch`, taken from
  `5bbb6a940` on `claude/p07-cli-install-image-r4b`:
  - patch sha256 `a856a284e041ff07138ca84fcfcbb3353783ce2b15aae6d4e325fb64487fd028`, the value
    `RECORD-r4b` gives;
  - applied blob `ee593f104a4b170594f05228464fe3dbf1ae1bcd`.

  Then apply these seven patches.
- **r5a was not used.** `claude/p07-cli-install-intake-r5a` was not on origin at build time:
  `git ls-remote` returned nothing. This census does not depend on the module's bytes, only on
  the path `deploy/router/brain_cli_install.py` existing.
- **Textually, the census does not need the module.** The seven patches alone pass
  `git apply --check` on bare main, with rc=0.
- **The real artifacts do need it:**
  - A real context build from tracked source raises `ContextError("tracked router input or
    SafeBox lock missing")` without the file.
  - `container_checks` `manifest()` and `_qualified_manifest()` read `ROOT / name` for every
    `SOURCE_FILES` entry.
  - The Docker COPY needs the file in the context.
- **The unit tests here cannot detect a missing module.** The router-file bytes in
  `test_image_context.py`'s `synthetic` fixture and in `test_container_checks.py`'s
  `pinned_manifest` are synthetic. Their Linux result does not depend on whether the module
  patch was applied. The dependency matters only for real builds and image controls.

## Open branches that change each target (`open_branch_files.txt`, blobs compared directly)

The same 12 branches list each of the seven targets, and also `scripts/linux_si9_root_control.py`
and `supervisor_image.py`. Each branch head's blob was compared directly with main's, as r4c did,
and then searched for in main's history of that path (`git log --raw --no-abbrev origin/main --
<path>`).

**The 11 `codex/p5-*` branches** hold one blob per file. On every one of them that blob is a
past origin/main version, so these branches are behind main and do not change the files:

| Branch | Head |
|---|---|
| `live-runtime-inputs` | `b6d936ca1a0e` |
| `native-async-publication` | `fb29ff70b1ff` |
| `native-contract-price` | `fcb8ab0b12a0` |
| `native-order-machine` | `2d885e7b26f0` |
| `native-paper-clock` | `1f21d4c807f6` |
| `native-paper-funding` | `fa9fd22875b1` |
| `native-paper-issuer` | `ec7b56bb20bd` |
| `native-paper-plans` | `521f60f05002` |
| `native-reconciliation-runtime` | `1d6f858586ee` |
| `store-health` | `13884aa109eb` |
| `system-startup-recovery` | `0d2ba8fdb1a7` |

**`claude/p6-si9-init`** (head `a1cadf7ad86d`) holds its own blobs, absent from main's history.
It is a real concurrent change to every census target: `adv12_keyowner.py`, `adv12_pins.py` and
`sbox_health.py` are baked, the three missing admits are added, and the counts become 24 and 33.

| Target | main | `codex/p5-*` (all 11, behind main) | `claude/p6-si9-init` |
|---|---|---|---|
| `deploy/router/Dockerfile` | `d8649cc9` | `bbd12458` | `c9a92acf` |
| `deploy/router/.dockerignore` | `2040532c` | `8c21bfda` | `66a02b66` |
| `scripts/deploy/build_image_context.py` | `11bea3fb` | `109e7bc4` | `cf25691b` |
| `scripts/container_checks.py` | `3ca9de20` | `d546e572` | `0a912018` |
| `tests/unit/deploy/test_image_context.py` | `35f8094e` | `7ac3fe75` | `ce70610c` |
| `tests/unit/deploy/test_entrypoint_static.py` | `33b6841e` | `a0568932` | `d66b2392` |
| `tests/unit/deploy/test_container_checks.py` | `6539d290` | `f06ccda1` | `fdc379c7` |
| `scripts/linux_si9_root_control.py` (no hunk) | `85f1dd63` | `1430a895`; `0f56006b` on `native-reconciliation-runtime` | `4e1319f3` |
| `deploy/router/supervisor_image.py` (no hunk) | `bc62a30d` | `51404ae5` | `22b6b04b` |
| `tests/unit/deploy/test_image_registry_metadata.py` (no hunk) | `03560c1f` | `03560c1f` (same as main) | not listed |
| `deploy/router/brain_cli_install.py` | absent | not listed | not listed |

Informational check: `git apply --cached --check` of each patch on a temporary index holding
each branch tree:
- **origin/main and `claude/p07-lane` (`cbde3ecff`):** all 8 patches give rc=0 (r4b module plus
  these 7).
- **The 11 `codex/p5-*`:** the module patch gives rc=0. All 7 census patches give rc=1, because
  each branch holds an older base. One example: the `.dockerignore` context line
  `!bootstrap.example.toml` is `!bootstrap.toml` there.
- **`claude/p6-si9-init`:** rc=0 for the module, `.dockerignore`, `build_image_context` and
  `container_checks`. rc=1 for:
  - the Dockerfile, because its ADV-12 row sits between main's lines 97 and 98, inside this
    hunk's leading context;
  - `test_image_context`, `test_container_checks` and `test_entrypoint_static`, because of the
    same count lines and set anchors.

  Whichever of the two lands second must rebase its census. The counts then become 25 and 34
  (router set and context output) and 25 (`SOURCE_FILES`). This is a measured conflict for the
  integrator, not a defect of either side.

## Covering tests (all UNRUN-PENDING-LINUX)

Changed or added by these hunks:
- `tests/unit/deploy/test_image_context.py`:
  - changed: `test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels`;
  - new: `test_cli_installer_module_is_a_required_router_context_input`.
- `tests/unit/deploy/test_entrypoint_static.py`:
  - changed: `test_image_identities_groups_directory_modes_and_closed_build_context`;
  - new: `test_cli_installer_copy_sits_beside_its_by_path_siblings_without_group_or_other_write`.
- `tests/unit/deploy/test_container_checks.py`:
  - changed: `test_manifest_detects_changed_source_and_changed_build_artifact`.

Unchanged files that cover the applied sources:
- `test_container_checks.py`:
  - `test_source_identity_covers_every_actual_router_context_input`;
  - `test_baked_source_identity_covers_actual_docker_copy_destinations_and_aliases`;
  - `test_copy_census_includes_all_seven_binary_context_inputs`.
- `test_image_context.py`: `test_pure_context_has_only_reviewed_router_and_exact_locked_arm_wheels`.
- `tests/unit/deploy/test_image_registry_metadata.py` (`.dockerignore` tail and Dockerfile).
- `tests/unit/deploy/test_brain_image.py` (imports `container_checks`).
- Dockerfile readers: `tests/unit/deploy/test_safebox_role.py`,
  `tests/unit/deploy/test_wrappers_static.py` and `tests/unit/brain/test_catalog.py`.
- `tests/unit/scaffold/test_linux_gate_router.py` (captures the `build_image_context` source).
- `tests/unit/scaffold/test_linux_si9_root_control.py` (no census of the installer; listed by
  the task).

The pre-gate's import-graph affected set of the applied Python files decides the final Linux
focused legs.

Controls and their named mutants. Each is traced through the source, not run:

| Control | Mutant that turns it RED |
|---|---|
| router set equality and count 22 (`test_image_context`) | `"brain_cli_install.py"` dropped from `ROUTER_FILES` |
| `test_cli_installer_module_is_a_required_router_context_input` | the same mutant: `output["brain_cli_install.py"]` raises `KeyError`, and the reduced source assembles without `ContextError` |
| context output count 31 | the same mutant, or one more generated entry |
| `allowed == {...}` (`test_entrypoint_static`) | `!brain_cli_install.py` dropped from `.dockerignore`, or an extra allow line added |
| `test_cli_installer_copy_sits_beside_...` | the installer row: `--chmod=0664`, `0755` or `0555`, an added `--chown`, another target directory, or a merge into a multi-source row; a sibling (helper, policy or account homes) row: copied to another directory, or given a group/other write bit; changed policy `_load_accounts` path/root-file check; changed or missing exact root-owned 0755 library creation line |
| `len(files) == 22` (`test_container_checks`) | `"deploy/router/brain_cli_install.py"` dropped from `SOURCE_FILES` |
| `SOURCE_FILES` == `ROUTER_FILES` (unchanged test) | either table moved alone |
| `BAKED_FILES` == Dockerfile COPY map (unchanged test) | the COPY row without the `BAKED_FILES` row, or the reverse |

## Verification (static only, own scratch worktrees)

All runs were on the Windows host. None was a test run.

1. **Build.** Scratch worktree `git worktree add --detach .../scratchpad/r5b/main-wt e5db4c059`:
   - r4b module patch applied, giving blob `ee593f104a`;
   - the seven files edited;
   - each patch written with `git diff --no-color --no-ext-diff --full-index -- <path>`.
2. **Verification.** Fresh scratch worktree
   `git worktree add --detach .../scratchpad/r5b/verify-wt 9702e44ca`:
   - `git apply --check -v` of the module patch plus the 7: rc=0, "Checking patch" for all 8;
   - the 7 alone: rc=0;
   - `git apply -v` of all 8: "Applied patch ... cleanly" for each;
   - `git hash-object` of each applied file equals the applied blob in the table and in each
     patch's `index` line.
3. **ruff 0.16.10.** On the module and the five applied Python files:
   - `check --no-cache`: "All checks passed!", rc=0;
   - `format --no-cache --check`: "6 files already formatted", rc=0.

   The first format check, during the build, flagged one wrapped list comprehension in the new
   `test_entrypoint_static` control. It was reflowed to ruff's layout before the patches were
   written.
4. **mypy 2.4.0.** Strict project config, `--cache-dir=nul`:
   - on `build_image_context.py`, `container_checks.py` and the three test files: "Success: no
     issues found in 5 source files", rc=0;
   - on the unchanged importers `test_brain_image.py` and `test_image_registry_metadata.py`:
     "no issues found in 2 source files", rc=0.

   `mypy -v` showed `scripts.deploy.build_image_context`, `scripts.container_checks` and
   `deploy.router.release_manifest` parsed from the scratch tree, not the canonical checkout
   (lesson 36). `--cache-dir=nul` disables the cache only; the reason is in RECORD-r4b.
5. **Controls check.** `pregate.py --check-controls` on the three applied test files:
   "CONTROLS-CHECK GREEN 0".

Both scratch worktrees are removed after this record. No other worktree, branch or file was
touched.

## OPEN

- Linux x86 focused legs and router legs of the covering tests.
- Integration of the r4b module hunk before this census.
- Reconciliation with `claude/p6-si9-init` (its admits gap fix, ADV-12 rows and counts).
- Root's integration of all of these after the Phase 5/6 input and role qualification.
- A real image build with its container checks.
- Requalification of the README count.
- The release-channel integration (ForceCommand, `trader_release.py`), cli-activate, the
  M82-M84 mutations and the C8-C14 checks of PLAN B10, B12, phase gates, integrated review,
  merge and release.

No gate, phase or native GREEN is claimed.

## Round 6 census-control completion (Codex, 2026-11-17)

Continues the released `claude/p07-census-index-r6b` worktree at `0eb40fd6b` under Root's
Phase7 claim `273df2b858`. Only this record and the entrypoint test hunk change. The seven
applied target files remain untouched; Root still owns their eventual integration.

The existing new test now includes `brain_account_homes.py` among the by-path siblings, reads
`brain_root_policy._load_accounts` by AST without importing it, and pins its actual
`Path(__file__).absolute().with_name("brain_account_homes.py")` and `helper._root_file(path)`.
It also requires the exact existing Dockerfile ancestor-creation command:
`install -d -m 0755 -o root -g root /usr/local/lib/trader-vps /etc/trader; \`.
Removing the account-home COPY, changing its destination or making it group/other writable,
changing the selected path or removing its root-file guard, or changing/removing the ancestor
creation line reaches a failing assertion by source trace. No mutation or test was executed
on Windows. Other existing functions (13) retain their prior applied-hunk ASTs; the previous
r5b allow-list addition remains exact. Literal parametrizations contain no reserved `request`.

The table and full hashes above describe the revised hunk. The original patch is retained in
Git and in `.cache/p7-claude-provider/continuation-20261108/r6b-20261117/original_entrypoint.patch`.
Current evidence is `result.json` in that same canonical cache folder: `git apply --check` is
0; Ruff check and format check are 0 with the original logical test filename via stdin.
The initial cache-path Ruff invocation lacked the `tests/` per-file configuration and reported
81 S101 findings; that refused preparation is not a source defect or accepted check. Its
corrected invocation uses `--stdin-filename tests/unit/deploy/test_entrypoint_static.py`, no
ignore flag. The initial format check returned 1 before formatting the changed function.
An initial AST comparison used the pre-r5b base and detected the existing r5b allow-list
addition; the corrected proof compares the previous applied hunk and confirms only this
new control changed. All are preparation results, not product or phase acceptance.

Next: one integrated source review, then Root's qualified applied-hunk Linux scope and
native/image checks when ownership and prerequisites permit. The original lane Linux
A/B1521 and native B1521 receipts apply to the lane files at `0eb40fd6b`; they do not execute
this unapplied revised hunk. Its new coverage remains **UNRUN-PENDING-LINUX**.
