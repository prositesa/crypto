For Root's same-fix canonical rule/ledger update:

Four original Git `fsmonitor--daemon stop` commands exceeded the initial20-second orchestration bound. Their exit codes remain UNKNOWN; no PID was killed and stop was not repeated. Subsequent read-only checks proved that those command PIDs were absent and the same owned worktree/git-directory identities had effective `core.fsmonitor=false` and no daemon. Preserve both facts separately: a later current-state proof does not manufacture an earlier successful exit receipt.

Root authorized a finite60-second bound for subsequent Git stop commands, with concurrency still4. This changes an orchestration timeout only, not any product/test acceptance deadline. Continuation-v3 retains424 prior normal completions plus the four actual post-check completions and operates only on remaining/currently registered owned worktrees. New or unreadable targets still require the same ownership proof; no PID kill, stale-lock action, deletion or broad process sweep is allowed.

Report final current-registration completion separately from historical completed worktrees that other owners removed from the registry during the repair. Keep uncompleted entries explicit; do not attribute prior product failures to fsmonitor resource pressure without causal evidence.
