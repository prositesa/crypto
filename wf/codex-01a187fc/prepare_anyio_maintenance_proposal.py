from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-http-cleanup-676'
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1'
X = Path('\\\\?\\' + str(N))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('rev-parse', 'HEAD').strip() == 'e872efb497431c7f4799a969863b6d7f1c9c26ec'
assert not git('status', '--porcelain=v1', '-uno').strip()
baseline = X / 'DIAG-P5-ANYIOE872-ARM-A/ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(baseline.read_bytes()).hexdigest() == '899dcc730b28146192a38bf551fd64f696caa6869f00a269fb43159caab3d117'
locks = []
for p in [W / 'requirements.lock', W / 'requirements-dev.lock', *sorted((W / 'deps/locks').glob('*.lock'))]:
    raw = p.read_bytes()
    s = raw.decode('utf-8')
    if 'anyio==4.15.1' in s:
        assert 'typing-extensions==4.16.0' in s
        locks.append({'path': p.relative_to(W).as_posix(), 'before_sha256': hashlib.sha256(raw).hexdigest()})
assert len(locks) == 6
record = {
    'status': 'CONCRETE_MAINTENANCE_CANDIDATE_PREPARED_NOT_ADOPTED',
    'prepared_utc': datetime.now(timezone.utc).isoformat(),
    'task': 'P5 original HTTP cancellation leak',
    'source_head': git('rev-parse', 'HEAD').strip(),
    'native_baseline': {'sha256': hashlib.sha256(baseline.read_bytes()).hexdigest(), 'outcomes': {'passed': 1, 'failed': 1}, 'failure': 'Real winning TCP stream remained usable and no peer EOF before corrective cleanup on outer cancellation', 'scope': 'Bounded dependency reproduction; historical PAPER causal link not yet proven'},
    'candidate': {'name': 'anyio', 'from': '4.15.1', 'to': '4.16.0', 'filename': 'anyio-4.16.0-py3-none-any.whl', 'sha256': 'c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026', 'bytes': 134521, 'uploaded_utc': '2026-11-01T11:20:05.590351Z', 'requires_python': '>=3.10', 'license': 'MIT', 'yanked': False, 'metadata_url': 'https://pypi.org/pypi/anyio/4.16.0/json', 'source_url': 'https://github.com/agronholm/anyio/releases/tag/4.16.0', 'fix_url': 'https://github.com/agronholm/anyio/pull/1367', 'tag_source': 'https://raw.githubusercontent.com/agronholm/anyio/4.16.0/src/anyio/_core/_sockets.py'},
    'review': ['Official released tag has BaseException handler around winning TCP task group that closes connected_stream before rethrow', 'Pinned Python3.14 satisfies requires_python; pure wheel supports both architecture names', 'Existing typing-extensions4.16.0 and idna satisfy published dependencies; no other package version bump requested', 'New release changes cancellation/socket lifecycle beyond the five-line fix, so current affected qualification and final train remain mandatory', 'Release is more than3days old at2026-11-11; existing3day minimum held and reference/cutoff evidence must move together'],
    'existing_affected_locks': locks,
    'implementation_scope_after_approval': ['One AnyIO pin move, every unrelated version and wheel hash held', 'Generated lock metadata, release-age evidence, source decisions and relevant regression controls move together', 'No vendor patch, live venv patch, runtime monkeypatch, emulated arm64 or product deployment'],
    'qualification_required': ['Verify downloaded wheel against declared SHA before any install', 'Original lock verifier and dependency closure for both Linux architectures; no fabricated resolution evidence', 'Current canonical pre-gate and actual affected development leg', 'Same failing cancellation boundary plus actual transport cleanup and PAPER scenario on router', 'One final integration train before any merge/release/production adoption'],
    'approval_basis': {'path': 'pyproject.toml:7', 'rule': 'No dependency is added or bumped without human-approved maintenance (SC section 11).', 'security_path': 'docs/SECURITY.md:348'},
    'not_claimed': ['New version downloaded or installed', 'New version tested on project', 'Dependency adoption or final approval', 'PAPER or phase acceptance'],
}
out = X / 'ANYIO_416_MAINTENANCE_PROPOSAL.json'
assert not out.exists()
out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'proposal_sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'affected_locks': len(locks), 'adopted': False}))
