# Independent review: claude/p6-proc-nlink ff528ede3..12e7dec0f (one review agent, read-only)

Verdict: CLOSED (no blocking defects). Checks it ran itself: ruff check and ruff format, a no-cache mypy, an AST
comparison, and hashing of the pins. No Docker, router or pytest run.

1. Fix correct and minimal. `_clock_identity` returns (dev, ino, mode, uid, gid, nlink), so `[:5]` removes only
   nlink. The projection is applied to the /proc root only; /proc/<pid> and ns keep all 6 fields. The proc-root
   nlink is the fixed entries plus `nr_processes()`, kernel-wide, so it never distinguished one mount from another.
   Every other check is unchanged:
   - the held FD vs path fence on dev/ino/mode/uid/gid;
   - the S_ISDIR checks;
   - the `self` link and getpid;
   - the status check;
   - the mnt/user namespace links;
   - the mountinfo device check;
   - the before/after context and mount equality;
   - the file and link `_clock_identity` checks (nlink 1).

   `_PeerView.snapshot` now matches the `_base_peer` shape and `observe_peer` still takes the dev/ino it needs.
   AST parity holds: all 21 `_clock_*` callables are identical in core, image and supervisor. The publisher's
   `_failed` latch is untouched.
2. No remaining instance of the pattern in src/ or deploy/. Every other proc-root reader already drops nlink:
   safebox_state._kernel_proc_identity, supervisor._proc_identity / _proc_group_read, helper_client._local_inode,
   gate server parent [:5], scripts/linux_si9_root_control._identity. The other directory identities also drop it.
3. The test is genuine and causal: real Popen children kept alive and always reaped; a zombie still counts. After
   the fix it is not flaky. It is RED before the fix for the right reason. ruff and mypy strict are clean.
4. Pins: all 7 new literals equal the sha256 of the new bytes. No base sha (full or 10-char) remains anywhere.
   origin/main has not touched these files since the merge-base, and the router manifest does not reference them.

Non-blocking notes and disposition (Claude 85437152):
- N1. The RED proof depends on `spawn()` only seeing nlink move in its own window; an unrelated exit could cancel
  it before the second guarded read. DISPOSITION: the actual RED on 89b2edfa9 failed 61/61 for the measured reason;
  as a regression guard the test catches a reintroduced nlink unless 8 births in a row are each exactly cancelled.
  A follow-up hardening (record the guard's own proc-root nlink at each read and assert they differ) is offered
  separately; it does not block train 7c.
- N2. Children may live up to 120 s if pytest is SIGKILLed. Harmless in trader-test. DISPOSITION: same follow-up.
- N3. The middle commit 6e5bb791a has stale pins and the narrow type until 12e7dec0f (a bisect RED). DISPOSITION:
  accepted; heads are judged at 12e7dec0f and the train carrier.
- N4. The widened type loses static arity; the runtime unpack still enforces 3 items, and ValueError means HELD.
  DISPOSITION: accepted.
- N5. Out of scope, same family: safebox_state.py:191/263 and import_legacy.py:307 compare directory snapshots that
  include nlink/size/mtime/ctime between the held FD and the path. The windows are short and fail closed, at worst
  a spurious refusal of the one-time legacy import. DISPOSITION: reported to the owner as a candidate, not
  measured, not a train blocker.
