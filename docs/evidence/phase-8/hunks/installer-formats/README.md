# Phase 8 installer format extension (patch preparation only)

These two additive patches apply **after** the Phase 7 installer/test hunks carried by
`af404bedde1d79b41a82ddbd9753b7e5698982a0`. They do not apply directly to the current
Phase 8 lane, where those held files are absent. They leave the real IMAGE files and
Phase 7 hunk artifacts untouched. Root owns their future integration.

No new operational approval row is added. The existing Claude 2.1.292 row, its positional
constructor signature, the root invocation hold, staging, ownership, no-replace publication,
cleanup and intake functions are preserved. `VerifiedBundle.artifact` still contains only
the pinned raw ELF bytes consumed by the original installer.

## Closed layouts

| IMAGE row layout | Supported provider/version | Verified content |
|---|---|---|
| `RAW_ELF` (default) | Existing protected approvals | Original artifact size/hash; appended fields must remain absent/default. |
| `SINGLE_MEMBER_TGZ` | agy 1.4.10, Kimi 2.1.1, Codex 0.162.1, Copilot 1.0.95 | Explicit raw ELF size/hash and the one exact vendor member; a bounded single gzip frame; one regular tar member and zero tail. |
| `GROK_DECODED_FOUR_MEMBER` | Grok 1.0.52 | Explicit decoded ELF size/hash, exactly the decoded member plus the two individually pinned vendor tgz files and manifest; no vendor script execution. |

Every approval row is shape-checked before gzip/tar parsing. New raw pins are mandatory
and cannot fall back to archive pins. Provider and version determine the closed name map.
Grok `artifact_*` fields still identify the platform vendor archive; decoded fields identify
the separate raw ELF. The whole uncompressed outer tar remains the primary IMAGE pin.
The nested tar bound is raw size plus 24 blocks (12 KiB), matching the pinned CLI producer;
no filesystem extraction, installation or subprocess call is introduced.

Manifest checks consume the real 51bf producer schemas: agy's `tar-gz` and installed
inventory; Kimi/Codex/Copilot `tar.gz-single-member` with raw member/size/hash; Grok's
`npm-tgz`, two vendor rows and separate decoded fields. Runtime/install flags remain false.
These are checks against trusted IMAGE rows, not a mechanism to promote a candidate manifest.

## Exact identities

All hashes below refer to LF bytes, the repository representation.

| Target | P7 input SHA256 | Applied result SHA256 | Patch SHA256 |
|---|---|---|---|
| `deploy/router/brain_cli_install.py` | `9d430f8feb1e95d6d113b0796e032a969d771259b77ed4e052e24cb42b35d2d1` | `03cc0cf82557f87b0309461226ac13c4b92c490a3827357a4b4d3bdb4c93432e` | `e2be03869e2e672bb17d35f4dbd168035d25ca7c3c0429632973fc08421ea2ae` |
| `tests/unit/deploy/test_brain_cli_install.py` | `0c14dc3999855fc72008db24aee6c9109ac2e29df49db2b21ad55f43ad1e1055` | `fd91493950560e8a97cf1ed00759633c4040355007cc4765379f4356d5490cf2` | `7a590ea2100f4b63ad76c5607762baa76486c84d16d805ba6fb940cb5ac0d25b` |

## Verification and debt

- `git apply --check` and application in a bounded ignored scratch directory passed; both
  resulting LF files matched the result hashes above.
- Ruff format/check passed for both logical target paths. Strict mypy passed for both
  targets using the exact P7 installer, Claude producer/verifier and release-intake dependency
  overlays, with the lane's required Python 3.14 configuration.
- Every original test function/class AST is unchanged. Every original source definition
  is unchanged except `ApprovedBundle`, `_approved`, `_artifact`, `_binding`,
  `verify_bundle` and `_issued`. The original `_APPROVED` AST is unchanged.
- Eleven new test functions cover all four TGZ profiles, malformed IMAGE rows and versions,
  nested gzip/tar bounds, Grok's exact census/auxiliary pins, typed manifest mutation
  controls and the unchanged literal Claude approval/default schema. The original refusal
  closure assertions remain, with six new codes mapped to their named controls.
- Independent static review found the initially missing refusal-table additions; those
  are repaired. Final independent source/test review found no remaining concrete issue.

All tests are **UNRUN-PENDING-LINUX**. Static checks do not accept the installer, a native
release, a deployed file or Phase 8. Root must integrate after the held P7 prerequisites,
run the complete original installer tests plus the new selectors, qualify actual measured
bundle/raw/tree pins, perform the required native review/gates, and separately release any
IMAGE rows and root invocation. No new row is supplied by this patch.

Detailed retained static logs, original unsuccessful preparation checks and the source/AST
receipt are under canonical `.cache/phase8-kimi-assignment-20261106/continuation-20261117/
integration/installer-join/INSTALLER_PATCH_RESULT.json`.
