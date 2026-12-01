# P7-S3 shared install: source present, native qualification open

Status: **SOURCE_PRESENT; NATIVE_ACCEPTANCE_OPEN**. The released Phase6/197e installer,
trader_release cli-install intake, Supervisor and IMAGE install chain are already on P7
source4d557. These CLI/install blobs also match PR217 b6cd1378; no new privileged request
owner is missing. Shared runtime ownership remains with Phase6; P7 consumes explicit
releases on its isolated carrier. The earlier adoption/run logs stay in Git history.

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
| Operation/process lifetime | The actual CLI path uses Supervisor `_ReleaseRun`, `_release_request`, `_fork_exec` and bounded `_release_tick`, then IMAGE `_release_job`/`_release_cli_job` and `install_from_intake`. Preserve its pidfd/process-group/slot custody and cleanup under #333. `_InstallationRun` is the separate activation lifecycle; do not add a duplicate install owner. |
| Installation | `install_from_intake` validates external bytes once against the IMAGE approval (P7-S2); the root-owned installer then performs its no-follow/UID/mode/lock/no-replace/fsync/tree checks. Staging follows P7-S1 and row P6-BRAIN/B10/CLI-BUNDLES: write to an own temporary name, rename, clean up only this job's temporary name, no new inode ledger, measure the staged tree once before the atomic rename and no post-rename re-measure in the same job (the startup L0 probe re-checks the installed-tree digest). Reconcile the physical installed result after an interrupted completion; never promote a partial or unknown tree; keep rollback. |
| Activation | The real Claude consumer pins `/data/bin/claude_cli/2.1.292/bin/claude`; it does not consume a `current` link. The empty decider tree pin comes from an actual approved installed-tree measurement and the original release admission; the offline candidate digest is not that measurement. |
| Account/canary | Once the image/UID/no-tools/portal path is ready, the one official portal sign-in session at Phase 7/8 acceptance (SIGNIN-AT-P7-P8-ACCEPTANCE-20261113, BUILD-ALL-THEN-PORTAL-SIGNIN-20261126). Credential isolation, budgets, classified status and the first canary stay; no early sign-in or provider request. |

The official native installer component already passed its 55 controls on test2 at e0c1066910
(component evidence only; report.md). The production invocation, release channel, default
composition, S01-S26/security/mutations, B12 role/container checks, restart/recovery and
rollback, the final-train gates, integrated review, verified merge/release/deploy and the
user-only RouterOS/account/LIVE acts remain required.

Source inspection confirms P7-S1/S2 already implemented: `_publish` creates its own unique
staging name, measures before no-replace rename/fsync, and reconciles an existing tree
without a second measurement of that newly installed job. `install_from_intake` verifies
the external bundle once. Their required runtime/control evidence still needs exact-source
association; this is not an accepted native result. Reuse unchanged S1 late-created and S2
drop-tar controls. The changed `install_tree` subject needs the one narrow S2-extra-hash
control, unless its owner supplies an exact successor result.

The current official `brain-cli-approved-installed` judge already measures the approved
vendor and installed tree, restarts Supervisor/the child and checks unchanged installed
inode plus ALREADY_INSTALLED. Run that existing native case on the admitted source;
then publish the actual measured Claude tree pin through the original release path.
The current empty decider pin is still refused by RootPolicy/startup; it is not repaired
by using an offline candidate hash. B12's actual rollback remains separate evidence.

The remaining B10 code gap is the one common laptop CLI builder and retirement of the
old standalone Claude builder/offline verifier. P8's common builder lane6851d620c1 has no
Claude adapter; its release and a bounded raw-ELF adapter/caller handover are requested
from Phase6. Preserve approved Claude2.1.292 manifest/member/USTAR/vendor bytes and modes,
and reuse existing `verify_bundle` plus independent external-input negatives. Changing
that builder or its inputs requires one exact-source two-build proof. Neither Phase6 nor
Phase9 formal closure is a prerequisite under PHASE-EXIT-DEPENDENCY-ONLY-20261202.
