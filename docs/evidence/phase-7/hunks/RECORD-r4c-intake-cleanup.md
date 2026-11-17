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
