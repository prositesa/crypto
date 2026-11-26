# P7-S3 root install: open design for the shared runtime owner

Status: **OPEN**. The code is the Phase 6 owner's: open PR217 (`codex/p6-phase-join-01a20b61`)
carries `deploy/router/brain_cli_install.py`, the `trader_release.py` cli-install intake and the
installer's image census rows; this lane does not edit them. This file keeps only the still-open
P7-S3 design. The earlier adoption and run logs are in git history (NO-ARCHIVES-20261126).

The approved P7-S3 design uses the existing privileged operation owner and its child lifecycle
under RULES-REVIEW-20261120 #333: every child process is closed, cancellation finishes its
cleanup, errors are never swallowed (row P7-CLOSURE/P7-S3 of AMENDMENT
SIMPLIFY-P6-P7-P8-20261126); no separate EOF/reap/empty-group proof obligations are added. The
cached `install-invocation` proposal's terminal `UNKNOWN_HELD` latch and broad restart hold are
not imported. No new installation authority, general command transport or second ledger is
needed.

## Required producer/consumer behavior

| Boundary | Required integration |
|---|---|
| Deploy intake | The `trader_release` cli-install intake records a bounded closed Claude bundle as DATA, with `ROOT_INSTALL_PENDING`. Deploy UID 1003 cannot assert installed truth or become Root. The receipt is advisory; a pending DATA file is not an authenticated install request. |
| Explicit privileged request | The original release/control owner invokes the original brain Root supervisor through its authenticated role transport, with fixed approved provider/version/path selection and the existing request validation. No file watcher, arbitrary command/path, deploy-UID elevation, implicit startup install or retry based on intake presence. |
| Operation/process lifetime | Reuse the actual operation/child owner and the existing supervisor lifecycle (`InstallationOwner`, `_InstallationRun`, `_fork_exec` in the current shared source) under #333. Bind actual child ownership and prevent duplicate concurrent execution. The Phase 6 owner determines exact signatures on its current source. |
| Installation | `install_from_intake` validates external bytes once against the IMAGE approval (P7-S2); the root-owned installer then performs its no-follow/UID/mode/lock/no-replace/fsync/tree checks. Staging follows P7-S1 and row P6-BRAIN/B10/CLI-BUNDLES: write to an own temporary name, rename, clean up only this job's temporary name, no inode tracking, measure the staged tree once before the atomic rename and no post-rename re-measure in the same job (the startup L0 probe re-checks the installed-tree digest). Reconcile the physical installed result after an interrupted completion; never promote a partial or unknown tree; keep rollback. |
| Activation | The real Claude consumer pins `/data/bin/claude_cli/2.1.292/bin/claude`; it does not consume a `current` link. The empty decider tree pin comes from an actual approved installed-tree measurement and the original release admission; the offline candidate digest is not that measurement. |
| Account/canary | Once the image/UID/no-tools/portal path is ready, the one official portal sign-in session at Phase 7/8 acceptance (SIGNIN-AT-P7-P8-ACCEPTANCE-20261113, BUILD-ALL-THEN-PORTAL-SIGNIN-20261126). Credential isolation, budgets, classified status and the first canary stay; no early sign-in or provider request. |

The official native installer component already passed its 55 controls on test2 at e0c1066910
(component evidence only; report.md). The production invocation, release channel, default
composition, S01-S26/security/mutations, B12 role/container checks, restart/recovery and
rollback, the final-train gates, integrated review, verified merge/release/deploy and the
user-only RouterOS/account/LIVE acts remain required.
