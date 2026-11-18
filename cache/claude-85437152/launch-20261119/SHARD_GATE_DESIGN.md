# Design: `router-gate --shards N` (read-only Plan agent, 2026-11-18; not implemented)

Source: a read-only design pass over scripts/linux_gate.py on main ef714de8a0 after the measured shard3 baseline
(.cache/claude-85437152/shard3-20261118/). Line numbers refer to that tree.

## Prerequisites found
- PytestRecorder (1161) records outcomes, failures and skip ids only: no node ids, so a node-level partition cannot be
  proven today. Add a pytest_collection_finish hook recording session.items ids; pytest_deselected (1268) keeps ids;
  document() gains sorted `collected` and `deselected_ids` (additive keys; observe 1141 and _counts 1792 ignore them).
- git_head (1659) returns "unknown" when .git is a file (linked worktree): GATE-MAIN-BASE-EF71 and every shard summary
  say head "unknown". Follow `gitdir:` and `commondir`. (A real defect: fix with its own test.)
- Each _router_run (4879) packs the tree again (snapshot_files 4715, write_pack 4765): shard runs do not provably test
  the same bytes. Split write_pack into read_snapshot(root, names) -> PackSource (+ tree_sha256) and a writer; pass
  source= into _router_run (default unchanged).
- Byte weights did not balance time (A shards 7,622 / 5,962 / 13,640 s); allow measured per-file seconds as weights.
- Shards must never pass -m (pyproject's -m "not probes and not soak" deselects tests/probes).
- RouterTargetBusy(InfraError) raised at 4910; move router_main's judge-and-write (5623-5676) into a shared helper.

## Command
`router-gate --label L --shards 3 [--targets test test2 test3] [--x86-run .cache/linux-gate/<label>/run-NNNN]
[--weights <prior sharded run>]`; --targets choices=ROUTER_TEST_TARGETS (374), no repeats, at most
ROUTER_SHARD_MAX_TARGETS = 3, exclusive with --target; dispatch in _dispatch (5749) before _router_job_of (5773).

## Data
ROUTER_ALONE_TESTS (the two test_si5c_system.py ids, reviewed constant with the measurement note); PackSource;
Shard(index, paths, files, weight, deselect) whose args() add `-k "not <a> and not <b>"` only where needed (passes
validate_router_pytest_args 1976 unchanged); ShardPlan(n, candidates, shards, alone, tree_sha256, weights_sha256).proof();
JobOutcome; X86Reference read with find_result (810).

## Run
Preflight check_target (4808) on every target; phase 1: one worker thread per target (the _run_parallel 1747 pattern)
over a queue ordered (leg, -weight), each job RouterJob("pytest", leg, shard.args(), target=t) (1919) through
_router_run(source=pack), derived labels L-A0..; barrier on the worker threads (never a derived count); phase 2: each
alone id once per leg, serially, on the first target. An alone pass never rescues a shard failure.

## Verdict
Per job: complete result, router_findings (5544) with ROUTER_ALLOWED_SKIPS (516). Per leg coverage: ids disjoint,
each shard's ids inside its planned files, alone runs collect exactly their id, union == the x86 leg's collected set,
deselected sets match, passed >= PASSED_FLOOR (272), x86 head == this head and neither "unknown". Leg GREEN only if
every job GREEN and coverage proven. One summary.json (new_run_directory 1687). Failure mapping: shard INFRA -> overall
INFRA exit 3 (precedence as gate_main 1842); busy -> requeue with a bounded wait then INFRA; coverage mismatch -> RED
exit 1; x86 reference missing -> INFRA "coverage not reconciled".

## Tests (tests/unit/scaffold/test_linux_gate_router.py, literal pins)
Exact plan for a fixed list, order-independent; proof() findings; exact -k string and unchanged ROUTER_PYTEST_FLAGS;
threaded fake router (one start per target, <= 3 at once, own literal host, alone runs after all shards); exit codes
0/1/3 for green / shard INFRA / shard RED / busy requeue / busy too long; one test per coverage finding; identical
upload members and tree_sha256 even if a file changes mid-run; recorder collected/deselected; git_head in a linked
worktree (test_linux_gate.py); base-label length; pins for ROUTER_ALONE_TESTS, ROUTER_SHARD_MAX_TARGETS == 3, schema
string, busy poll/wait values.

## Open questions
Whether summing pytest report.duration breaks the module's "no clock is read here" rule (GLOSSARY 0.5); whether
aarch64 and x86 collect id for id (only counts compared); sibling-container load during "alone" runs; mixed A/B
concurrency; real report size; laptop sleep during 5-8 h runs.
