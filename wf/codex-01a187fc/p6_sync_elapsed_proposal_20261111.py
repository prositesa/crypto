from pathlib import Path
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/elapsed-wait-proposal-v1'
X = Path('\\\\?\\' + str(N))
X.mkdir(parents=True, exist_ok=True)
out = X / 'SOURCE_AND_MEASURED_OWNER.json'
assert not out.exists()
record = {
    'status': 'READONLY_PROPOSAL_NO_SOURCE_CHANGE_OR_OPERATION',
    'owner': '/root/p6_sync_mutex; Root owns release and operation',
    'branch_head': 'a1192b1d8364f3e8b42bc551f5a9e80c85705950',
    'source_sha256': 'dcc3856912c0690c37bf5688e61e87463cdc634d168387a175f603b35fefbd2e',
    'branch_clean': True,
    'prior_diagnosis_reused': 'RECON_SYNC_DEPLOY_MUTEX_LIFECYCLE.json ef34426d3a2fff411008676e22564877fd1ec940cea2c1257e7a77deeacbdc01',
    'actual_observations': {
        'owner_observed_utc': '2026-11-11T00:13:31.976714+00:00',
        'owner': {'pid': 175264, 'machine': 'win-naji', 'image': 'pythonw.exe'},
        'same_pid_process_present': True,
        'process_started_local': '2026-11-04 17:30:12',
        'process_cpu_seconds_one_sample': 117440.97,
        'lock_mtime_utc_at_second_observation': '2026-11-10T22:58:02.528808+00:00',
        'second_observed_utc': '2026-11-11T00:14:07.079464+00:00',
        'watch_log_mtime_utc': '2026-11-10T22:56:02.497035+00:00',
        'last_recorded_round': 190,
        'current_stage': 'UNKNOWN; no stack or command-line inspection',
        'one_readonly_tasklist': {'pid': 175264, 'timeout_s': 5, 'elapsed_s': 4.368583099916577, 'code': 0, 'expected_pid_present': True, 'pythonw_image_present': True, 'stderr_empty': True},
        'limits': ['Snapshot of a live owner, not a stale/hung verdict', 'mtime is not authority to remove or replace a lock', 'No claim about the owner during prior failed attempts', 'One measured liveness call does not bound future calls'],
    },
    'source_findings': {
        'wait': 'acquire_lock838 uses int(wait_s / LOCK_POLL_S) poll count. Windows holder_alive774 calls pid_alive737 -> tasklist default120s per poll. Measured one call4.37s explains why nominal120s is not elapsed120s.',
        'fairness': 'O_EXCL gives mutual exclusion, no FIFO. Existing watch3557 sleeps interval120 after release. No external absence observation reserves the next turn. A long acquisition may catch natural release but cannot promise fairness.',
        'clock_contract': 'sync_state docstring44 says standalone stdlib and no host-clock reads. pyproject banned API and architecture CODE_ROOTS include scripts; time.monotonic would violate current rules. No exception proposed.',
        'unchanged': 'Original acquire/release/stale identity/takeover selected-manifest deploy guards remain frozen; no source edits.',
    },
    'recommended_operational_minimum': {
        'scope': 'Root may choose ONE explicit long acquisition budget using existing same-hold original API, after other native work releases .3; no unheld absence wait or retry.',
        'honesty': 'With unchanged source it is a nominal poll budget, not a hard elapsed deadline. Genuine current owner has held about76min, so120s is insufficient. Root must choose actual budget; no automatic operation authorized here.',
        'after_acquire': 'Fresh original-ID and absence NoOp inside SAME original hold; exactly one original selected deploy; original finally release. Failed attempt consumed, no automatic retry/adoption.',
        'fairness': 'No guarantee; no new registry, watcher intervention or FIFO claim.',
    },
    'bounded_tracked_repair_proposal': {
        'lease_needed': ['scripts/sync_state.py: pid_alive, holder_alive optional liveness timeout and acquire_lock elapsed budget only', 'tests/unit/scaffold/test_sync_state.py appended actual timeout/ownership controls', 'AGENTS.md, docs/spec/mistakes-ledger.md, branch docs/HANDOFF.md'],
        'mechanism': 'Use existing threading.Timer/Event pattern: one acquisition expiration Event, Timer elapsed wait; pass explicit finite liveness cap via existing Runner; inspect expiration before/after each blocking liveness call; use expiration.wait for poll so deadline wakes it; cancel and join owned Timer in finally.',
        'honest_bound': 'Without reading a Clock, limit is wait_s plus at most one bounded in-flight liveness probe (suggested5s), plus unavoidable filesystem/scheduler overhead. This is not exact min(remaining). Zero-wait immediate/stale policy needs explicit preservation and a separate bounded liveness cap; no hidden positive wait.',
        'fail_closed': 'Timeout/nonzero/unknown stays alive. Never infer death from deadline or lock age. No further takeover/attempt after positive deadline expires. Preserve original race-safe stale takeover and token-owned release.',
        'tests': ['Deterministic Timer/Event fixture expires during tasklist; original lock bytes unchanged and no subsequent probe or takeover', 'Actual Runner timeout passed and unknown stays alive', 'Deadline wakes poll immediately and owned Timer is cancelled/joined after success, exception and refusal', 'Original immediate zero-wait stale/reused/self-owner controls remain valid', 'Two owned child processes with events: natural release, original O_EXCL mutual exclusion, exactly one acquired owner, no overlap or nonowner release; bounded helper/session cleanup', 'Existing selected deploy guard proves no SSH/copy before acquisition; actual same-hold workflow preserves fresh preflight before original deploy'],
        'qualification': 'Source/freeze first; Root canonical pre-gate determines full affected scope. No unchanged1894 or30 repetition claim; source changes need current actual affected checks. Exact per-remaining bound would need a separately approved clock contract, not an alias or noqa.',
    },
    'no_effects': ['No source/HANDOFF changes', 'No actual lock acquisition/removal/release', 'No process control or argv/env/credential reads', 'No SSH/deploy/native/RouterOS', 'No test execution or existing result promotion'],
}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(hashlib.sha256(out.read_bytes()).hexdigest())
print(N.relative_to(R).as_posix() + '/SOURCE_AND_MEASURED_OWNER.json')
