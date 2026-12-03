# Closed offline Node candidate

**CACHE ONLY. Not adopted, executed, qualified, or authorized to launch.** P6 must review,
release and compose the named Gate/canonical workflow hunks before any official run. The
existing reviewer-frozen `portal-v2-workflow` packet, P7/browser image/profile, default/native
runner and production source remain untouched. The workflow patches target the actual
canonical parents recorded in `base-records.json`; compose serially with the browser proposal.

The proposed sole public qualification call is the original `qualify.py SOURCE NEW_LABEL
--leg B --target x86 --node-case portal-v2-contracts`. No manual selectors, DIAG, native
target, arbitrary command, alternate profile/path or mixed browser/native/final-train mode
is admitted. This is `PORTAL_V2_NODE_CONTRACTS_ONLY`; `pytest_leg_accepted` and
`phase_accepted` stay false. P6's ordinary capacity/lock admission remains necessary.

The original qualifier still creates the clean detached source, runs the complete original
pre-gate, retains the original receipt marker/worktree lock and verifies the archive before
owned worktree cleanup. Unknown Node container/session retirement retains that marker/lock.
No second receipt runner or frozen-source factory is introduced.

The separate descendant image uses the original parent image ID and original Browser
artifact fd capture/image observer, with `--platform linux/amd64`, `--network=none`,
`--pull=false`. Its Dockerfile verifies Node archive/SHA/LICENSE association, Node ELF64
little-endian x86-64 binary and mode, bundled npm identity, all twelve exact npm SHA256/SRI
values, package identities, notices and native esbuild/TypeScript ELF inputs. Missing or
changed inputs refuse; there is no acquisition/resolution fallback. Two upstream package
license fallbacks are copied into this owned cache packet and tied to frozen public license
bytes. The installed Node/npm archives supply the remaining notices.

The captured public profile is based on unchanged `portal-v2-workflow/node-input-profile.json`
SHA256 `da332c978a60292a5025e2e95311eb51a38dc3ee1d99497ff926000f0905a61f`.
Its frozen frontend originates at `5bb02bfdf17103d378fdc90192eb68faa19f4431`, production manifest
`58f64a09cddf373ea07f27b2d15427f47364f396a9229861ac48b989543b3548` and catalog
`fc1ca19f6324d307cfe2c4fa15cfffceb6be359a8fd3cd08398504d29ebdde73`.
The original eighty source bindings are preserved. Four actual Git-byte inputs are added:
`frontend/portal/tests/entry.ts`, `tests/support/owned_subprocess.py`, `tests/__init__.py`,
`tests/support/__init__.py`. The old profile omitted the entry imported by tests/build.mjs.
Only these verified files are copied into owned scratch, with no host node_modules/config.
The frozen source mount remains read-only, including the source manifest/catalog.

The current package's test script already includes both files. The fixed sequence executes
them exactly once with separate actual TAP totals, using absolute pinned Node/npm paths:

1. `NODE --version` and `NODE NPM_CLI --version` (exact 26.5.1 / 11.17.0).
2. `NODE NPM_CLI cache add --offline --ignore-scripts` with the twelve captured tarballs.
3. `NODE NPM_CLI ci --offline --ignore-scripts --include=optional --no-audit --no-fund`.
4. `NODE NPM_CLI run typecheck`, then `run build`, then `run build:checks`.
5. `NODE --test --test-reporter=tap tests/contracts.test.mjs`.
6. `NODE --test --test-reporter=tap tests/untrusted_text.test.mjs`.

The environment is freshly constructed: private scratch HOME/cache, `/dev/null` user/global
npm config, offline/scripts-disabled/audit-disabled settings; no inherited NODE_OPTIONS or
credentials. Native platform optional packages and all twelve installed versions/SRI values
are checked against the original lock before the actual typecheck/build/tests. The original
`run_owned` and `DescendantOwner` retain each real Linux SID/descendants, with their existing
functional wait. An embedded, syntax-compiled relay bounds capture to 4 MiB per fixed step.
Raw bytes remain in the managed Docker log even when an overflow cuts a UTF-8 sequence.
Overflow/timeout or owner cleanup error stays INFRA; no timing value is increased or measured
performance claimed. Native dynamic-library/install behavior remains UNRUN.

Success requires every fixed step, no skipped/cancelled/todo tests, one complete nonzero
TAP plan per file, exact exit/count agreement and all 95 original untrusted tests. The
contracts total comes from actual TAP, never a guessed count. Rebuilt dist member bytes,
manifest and generated Python catalog must match the frozen release exactly. The actual
Docker daemon must show no remaining container under this invocation's unique original
label/step; the original `--rm` container owns its anonymous work/scratch volumes. A reused
slot name is never signalled or removed. All missing/partial/inconsistent facts remain
UNKNOWN/INFRA, never a substitute GREEN.

`controllers/` contains UNRUN paired closed-command, missing/duplicate/skip/partial TAP,
95-case, source/build/cleanup/refusal controls plus a real Linux owned-session output-bound
control. The workflow controller also compares original default/browser options and argv;
the new argparse field is suppressed when absent so existing namespaces remain unchanged.
Controller telemetry is explicitly synthetic unit DATA and grants no product/image result.

Only AST/embedded syntax compilation and Ruff are performed during this Windows task.
`static-results.json` reports the exact result: new helper/controllers/Gate are checked;
canonical workflow parents have existing Ruff diagnostics and are compared for introduced
diagnostics. No behavioral controller, npm, Node, Docker, browser, SSH or qualification is run.
`proposal.json` and `packet.manifest.json` bind the immutable candidate files/patches and
record the still-required P6 adoption, Linux controller checks and actual official Node run.
