# TRAIN7B-db48a8918 RED 1: diagnosis (Claude 85437152, 2026-11-08)

## Result (receipt PROVEN_CLEAN_AND_UNCHANGED, carrier claude/train-20261108c db48a8918)
- tools GREEN; pytest-A 56483 passed + 1 router-only skip (SI5 latency).
- pytest-B 1 failed / 56482 passed / 1 skip:
  `tests/unit/service/test_brain_account_status.py::test_actual_lifecycle_retires_only_its_pending_status_intent[signout]`
  `StatusContextIOError: STATUS_CONTEXT_IO_UNCONFIRMED` raised `from None` at
  `src/trader/sys/service/brain_account_context.py:642` (publish_post_signin_status, `_failed` set).
  Traceback: TRAIN7B-legB-failure-traceback.txt.

## Intermittent (measured)
Focused reruns of the whole file on the same db48a8918, receipts clean:
DIAG7B-B1 (leg B) 49/49, DIAG7B-B2 (leg B) 49/49, DIAG7B-A1 (leg A) 49/49 GREEN.
The router leg train7b-db48-arm (GREEN 11522) also ran this file.

## Why only [signout]
`signout` is the only parametrization with `physical=True`; only it builds the publisher through
`tests/unit/brain/test_admin.py::operation_controller_data`, which uses the REAL
`brain._CoreContextIdentityReader` (boot id + `brain_installation._time_namespace()`).
cancel/detach/switch use the `IdentityData()` stub.

## Cause (measured in the gate image trader-linux-test:c4c2f8cdce5c, uid 1000)
`brain_installation._clock_identity` returns `(st_dev, st_ino, st_mode, st_uid, st_gid, st_nlink)` and
`_clock_context` compares the `/proc` root identity (fstat of the held fd vs lstat, and before vs after
in `_clock_domain`). procfs root `st_nlink` = fixed entries + `nr_processes()`, kernel-wide (every
container on the same kernel). Probe probe_proc_nlink.py, two runs (run 1 in the session transcript,
run 2 = probe-run2.txt):

| measurement | run 1 | run 2 |
|---|---|---|
| /proc st_nlink before / with one child / after exit | 323 / 324 / 321 | 313 / 314 / 313 |
| `_clock_domain()` no churn | 3000/3000 OK | 3000/3000 OK |
| `_clock_domain()` with process churn | 1179/3000 `_ClockDomainError` | 1227/3000 |
| same churn, identity minus st_nlink | 0/3000 | 0/3000 |
| `_time_namespace()` with churn | 1184/3000 `InstallationUnavailableError BRAIN_INSTALLATION_TIME_NAMESPACE_DIFFERS` | 1191/3000 |

`InstallationUnavailableError` is a `RuntimeError`, so `publish_post_signin_status` / `_publish`
catch it, set `self._failed = True` (latched) and raise `StatusContextIOError`. In the full gate leg A
runs concurrently on the same kernel and spawns processes, which is the churn.

## Same defect elsewhere
`src/trader_harness/supervisor/account_control.py:737` `_clock_identity` (identical; used by
`_clock_context` 992-1000 on the `/proc` root). Correct copies already exclude nlink for directories:
attestd `helper_client._local_inode`, gate `server._identity(...)[:5]` for the parent,
`brain_account_context._directory_identity`.

## Production impact (inference from the same kernel code; not router-measured)
On the router any process start/exit in any container during a measurement window makes Core refuse
with TIME_NAMESPACE_DIFFERS, and the AccountContextPublisher stays failed afterwards.

## Owner and next step
Both files are in Root's exact lease (HANDOFF work board, Root's 43-path lease; PR136). Minimal fix:
drop st_nlink from both `_clock_identity` (procfs files/links keep nlink 1; a directory's identity is
dev/ino/mode/uid/gid), plus a native causal test that starts a real child process between the two
context measurements (RED before, GREEN after), no stat faking. Then a new train 7b carrier with the
new PR136 head, affected focused legs, one x86 full gate. No RED relabelled; no merge on this receipt.
