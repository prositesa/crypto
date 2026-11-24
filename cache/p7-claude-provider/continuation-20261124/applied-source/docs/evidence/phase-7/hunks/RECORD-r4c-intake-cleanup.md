# R4C intake failure custody correction

Source-only correction of independent finding R4C-F1. Author: Codex P7
01a1e726 helper p7_bundle_properties / win-naji, 2026-11-17. No product/test
code was executed on Windows; every runtime control is UNRUN-PENDING-LINUX.

The independent review read frozen `7c4d2f08fc13c9ed2c817f6af8cfc0b978a4d00f`.
Its source trace found that `_cli_write` let `_remove` replace a write/fsync
exception, caught only ReleaseError around publication, and lost the distinction
between a retained stage and a renamed version whose directory fsync failed.
The original review is preserved at
`.cache/p7-claude-provider/continuation-20261117/release-intake-review.json`
(SHA256 `85db463d20f5bcf09eef7bb52dde0657129508caeef2bc66be337907790dcac4`).

The correction keeps the existing `_rename_new`, `Directory`, `_remove`,
all pre-existing Receiver methods and all 26 old test/helper ASTs unchanged.
Only the new r4c `_cli_write` and CLI error-output branch in main change.

- `_cli_close` makes one descriptor-close attempt, relinquishing its numeric
  descriptor before close, so a later reused descriptor is never retried.
- `_cli_failed` re-raises the exact primary exception object/type, including a
  BaseException cancellation. Additional close/cleanup failures are retained
  as a bounded exception group cause; an existing primary cause is retained.
- Stage cleanup requires the recorded dev/inode. If that inode is observed at
  the version name, no delete is attempted and state is
  `PUBLISHED_DURABILITY_UNKNOWN`. If it remains at its own stage, cleanup is
  attempted; refusal remains `CLEANUP_PENDING`. Missing, replaced or unreadable
  identities remain `IDENTITY_UNKNOWN`, never an absence or completed claim.
- Fixed private failure DATA accompanies the primary exception. `cli-install`
  prints only its closed fields, with `state=HOLD`,
  `reason=CLI_INTAKE_UNCONFIRMED`, `installed=UNKNOWN`, the actual phase,
  stage/version/dev+inode and cleanup/descriptor uncertainty, and returns 78.
  It prints no exception text. Other command failures retain the old generic
  output. No durable journal, completed installation or retry is claimed.

Ten added test functions (12 cases) exercise completed partial bundle/record
writes, first-error plus cleanup-error custody, exact cancellation identity,
pre-rename ordinary OSError with a competing version, post-rename fsync failure,
replaced-stage preservation, stage-fsync failure, both outward CLI failure
states, pre-existing cause retention and one-time descriptor close. The first
five named failure paths have concrete controls; none reclassifies old passes.

## Exact delivered bytes

| Item | SHA256 |
|---|---|
| Applied trader_release.py | `32ac2807c1364159fd7b3fea2da45ca7d9a19b4ee2ab66787a100eccf76613d7` |
| Applied test_release_tool_cli.py | `7428ef96d035090611b410cd94e1aa5804665370606fd4c340076fdb3c90d776` |
| deploy__router__trader_release.py.patch | `1bc0fcb96273c0b207feef73e8d31a3caac7b0f75cc003709d1c409d3db8aeb0` |
| tests__unit__deploy__test_release_tool_cli.py.patch | `c054e229903ad0550dd854963498054bb28a73a3ad588f95ec8773c739f8d809` |

The source patch remains against original `d8243a266400b89af3eb83dbeb48189ebd9e82ab`;
the test patch remains a new-file patch. Both pass `git apply --check` in the
retained lane. Target-path Ruff, format, AST and reserved-parameter checks pass.
Initial static refusals are recorded in `r4c-cleanup/STATIC_REPAIR_PROOF.json`:
BLE001 explanatory catch declarations, PT011 precise error matches, and main's
branch-count correction by extracting only new error-output formatting.

Root must apply in an unfrozen dependency-qualified review copy, run strict
Mypy against the assembled source, independently review this correction, then
run the actual new/affected Linux scope with exact source receipts. Native
qualification, release-channel composition, image/installer invocation,
activation and Phase7 acceptance remain OPEN.


## R2: complete CLI-owned resource custody (2026-11-17)

R1 `61bb0b784` remains historical, not accepted source. Review
`r4c-cleanup-review.json` (SHA256
`8e394fd21b92f9a75c45d97de5330a3a82c373f84dfbcd631de85902f3951463`)
found two remaining boundaries: file/outer directory/lock/root closes could
replace the primary, and the first stage mkdir/stat happened before the
annotated boundary. This revision resolves both in the CLI path only.

`_CliResources` owns every new CLI descriptor before dependent syscalls and
records the first exception immediately. Closing relinquishes the numeric fd
before the single close attempt; later close failures join the first error
and mark the corresponding named resource unknown. `_CliDirectory` is a
private CLI-only counterpart with the original directory/file/transaction
predicates. The shared `Directory` class and every pre-existing non-CLI
Receiver method remain exact AST matches to the original release module.

Creation records its pending name before mkdir and leaves identity null until
its first real stat succeeds. Unknown identity is never removed. Stage cleanup
retains only its original inode; successful rename followed by failed fsync
remains `PUBLISHED_DURABILITY_UNKNOWN`. The public CLI owns the final root close
and completes all retirement before emitting one result. A failed teardown is
nonzero HOLD with installed UNKNOWN and bounded resource evidence, with no
arbitrary exception text. The same primary exception and original cause remain
available to the local caller, including BaseException cancellation. Existing
unrelated exception notes are preserved.

Guard and durability parity against the actual original source:

- The transaction already used `LOCK_EX | LOCK_NB` and BUSY on contention. The
  private path uses these exact flags, regular-file/owner/single-link checks
  and exact mode0600. It adds no waiting/locking policy.
- Directory no-follow/open flags, inode/path/owner/group/write-bit checks remain;
  a child group argument is selected before the first check, as originally.
- Read retains regular-file/owner/single-link/write-bit/size checks, maximum+1
  and the original nine before/after stat fields. New guards exercise type,
  owner, mode, links, size and a changed snapshot (not nine separate witnesses).
- Write retains exclusive/no-follow creation, original0640 mode, fchown and
  fsync. Explicit bounded short-write completion replaces buffered write/flush.
- Parent fsync remains in `_cli_make`; filefsync, stagefsync and original
  `_rename_new` parentfsync remain. The shared atomic rename implementation is
  unchanged.

New R2 tests cover four failing resource classes times ordinary/cancelled
primary (8 cases), unknown first-stat creation, chown/child-open with cleanup
failure (2), root close before stdout, private read guard cases (6), private
transaction-file guard cases (3), real flock contention and exact flock flags.
R1's ten added functions keep their assertions and target the actual new
private writer where needed. All original pre-R1 test/helper ASTs stay intact.
All runtime tests remain UNRUN-PENDING-LINUX.

| R2 final item | SHA256 |
|---|---|
| Applied trader_release.py (1452 lines) | `4792c874d2456b767aefa50e95d3c60bfa9a4c80ad5bcb94e7e9290b9a9e7427` |
| Applied test_release_tool_cli.py (1109 lines) | `4e9b0ffab51592e57efa4abe63a6deee0275f4040b16372d384fb9ffa1baa2c7` |
| Source patch | `03613c278860423014261980bda9bc923cce07dfb540310789e97bbc5ac61ff9` |
| Test patch | `1e31416fd485bc9d420611f9a62b53d5662396430f9a67fa2b923e030972291c` |

Target Ruff/format, AST and apply checks pass. Strict Mypy with the actual
`deploy/router/trader_release.py` shadow path passes both source and test.
Independent R2 source review CLOSED0 is
`r4c-cleanup-r2-review.json` SHA256
`a2434a546bd30a276cb76106102685caad849f5207247a59e975b477378f6a7c`.
The original review failures and earlier source remain preserved. Next: Root
integrates into its unfrozen hunk candidate and obtains current pre-gate and
meaningful new/affected Linux/runtime evidence; no passed old scope is replayed.

Patch validation uses standard unified-diff context spaces; `git apply --check` passes.
The diff-file whitespace check ignores only those mandatory blank-context and EOF
markers; the actual source passed Ruff and format with no trailing whitespace.


Root integration: the original standard unified diff is preserved in canonical cache.
The final patch uses zero context (`git apply --unidiff-zero`) to avoid whitespace-only
context markers under the repository whitespace check. Applied source remains exactly
4792c874; final patch SHA256 `a2425ae5748a770c5bb12dcb725879478224f49ac0e69517a51753067b699557`. Intermediate
whitespace/EOF preparation refusals are preserved; no source or assertion changed.


## Current literal contract assertions (2026-11-17)

Current canonical pre-gate `42f09de2` with self-oracle guard `d01b18e0` rejected
unpinned subject constants on frozen `6fd22da8`; its terminal RED remains recorded.
The earlier pre-gate GREEN is historical under its earlier tool. This repair adds
independent literal expectations; product bytes and all native55 function ASTs
remain unchanged. Independent source review is PASS_SOURCE_ONLY in
`literal-guard-repair/literal-pin-review.json`. All runtime evidence remains pending.

Current applied test (1118 lines): `260dd50a1307a55d4df147ba332b9793355bffcb0f14e2feb6650227b0602168`.
Current new-file patch: `087613cb553bc2ad753ffb64044cce8b5a6a5cd10a291ac2ade1f24b80d4387c`.
Qualification source: `10e4d2f89a342df962dc9592c120db443d112292`; tree `3eaaee21f8809d335fb97ecd2d8f406454349420`.
Current pre-gate completed GREEN (static); no Linux/native execution is claimed here.


2026-11-24 supersession: the former current source/count/hash rows above are historical. Approved P7-S1/S2 and the property refusal-set cross-impact now use the exact identities and retained-control accounting in [RECORD-p7-s1-20261124.md](RECORD-p7-s1-20261124.md). Original source review and GREEN proof stay bound to their original bytes; new runtime remains pending its receipt.
