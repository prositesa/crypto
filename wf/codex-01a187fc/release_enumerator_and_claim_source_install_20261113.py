from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/complete-enumerator-budget-v1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-postcommit-source-v1'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))
def put(p, value):
    raw = (json.dumps(value, indent=2) + '\n').encode('utf-8')
    with io(p).open('xb') as f:
        f.write(raw)
    assert io(p).read_bytes() == raw
    return hashlib.sha256(raw).hexdigest()
head = '58e9a0022e4a36aae1bbfa1e19a33e66e5df6a43'
pg_raw = io(B / 'current-pregate/RESULT.json').read_bytes()
pg = json.loads(pg_raw)
assert pg['head'] == head and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact'] and len(pg['actual_affected_paths']) == 207
pg_sha = hashlib.sha256(pg_raw).hexdigest()
selector_sha = put(B / 'SELECTORS.json', ['tests/unit/service/test_native_paper_primary_effect_receiver.py::test_actual_primary_debts_are_refused_and_synthetic_completion_is_durable_and_reverified'])
stamp = datetime.now(timezone.utc).isoformat()
put(B / 'ROOT_RELEASE.json', {'utc': stamp, 'head': head, 'pregate_sha256': pg_sha, 'selector_sha256': selector_sha, 'label': 'DIAG-ENUMERATOR-58E9-A', 'mode': 'pytest', 'leg': 'A', 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'reason': 'One changed existing scenario adds five causal original loop cuts and unchanged retry; genuine event rows and synthetic completion DATA kept distinct', 'native': 'NONE; original ten-input deploy96519 retains exclusive .3 maintenance window'})
assert not E.exists()
E.mkdir()
put(E / 'CLAIM.json', {'utc': stamp, 'base': head, 'owner': 'SoleRoot01a187fc / win-naji', 'design_sha256': '89877738b78d6f21d03f9fa2641919b2f33dd1ba049dc2804448564c28289abd', 'scope': 'Existing R6 S5/section3.11 one registered post-FULL source installer for JOURNAL TX2/O2/observed and SYSTEM; actual current path read and source-to-receipt/error custody next. TX1 unchanged. No QUERY producer invented.', 'files': ['src/trader/risk/native_paper.py', 'src/trader/store/repos/paper.py', 'tests/unit/service/test_native_paper_system_journal.py', 'tests/unit/service/test_native_paper_primary_observed.py'], 'status': 'CLAIMED_PREFLIGHT_SOURCE_UNEDITED', 'remaining': 'M-SRC genuine producer/error/retirement proof, S1 costs, other S4, S2/S6/S7/S8/default/full gates/deploy/acceptance'})
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env, check=True, capture_output=True).stdout
assert git(W, 'rev-parse', 'HEAD').decode().strip() == head
assert not git(W, 'status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
note = f'ANSWER {stamp} TO ROOT: COMPLETE enumerator58e9 current original PG GREEN0/207, source2584metadata/2583public held, result{pg_sha}. Release exactly ONE changed existing Linux A scenario DIAG-ENUMERATOR-58E9-A with five direct-caller loop budget controls; synthetic completion DATA stays unqualified, no runtime result yet. SoleRoot claims existing R6 S5/section3.11 on SAME PR181: original post-FULL JOURNAL/SYSTEM receipt source plus original error registry and one _account_journal_physical installer; TX1 unchanged, no new QUERY producer. Source paths/constructor/verify/retirement preflight in progress before source edit. Other R6 and full5/6 OPEN; actual bootstrapPASS, ten-input native deploy96519 waits original mutex.'
for root in (W, R):
    p = root / 'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8').replace('\r\n', '\n')
    anchor = '## Now (current entries only)\n'
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + '\n' + note + '\n', 1)
    prefix = '| P5 native PAPER PRIMARY effect receiver/completion |'
    rows = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(rows) == 1
    text = text.replace(rows[0], prefix + ' SoleRoot01a187fc / win-naji; Draft PR181 | Engine1 PASS; COMPLETE enumeration source/static/defaultPG PASS, changed Linux diagnostic RELEASED. Existing S5 postcommit source-installer claim/preflight active. Remaining R6/default/whole5/6 OPEN. |', 1)
    assert not git(root, 'diff', '--cached', '--name-only')
    assert p.read_bytes() == raw
    p.write_bytes(text.encode('utf-8'))
    git(root, 'diff', '--check', '--', 'docs/HANDOFF.md')
    git(root, 'add', '--', 'docs/HANDOFF.md')
    git(root, 'commit', '-m', 'Release original enumeration control and claim postcommit source installation')
    branch = git(root, 'branch', '--show-current').decode().strip()
    current = git(root, 'rev-parse', 'HEAD').decode().strip()
    git(root, 'push', 'origin', branch)
    assert git(root, 'ls-remote', 'origin', 'refs/heads/' + branch).decode().split()[0] == current
    print(branch, current, flush=True)
print('PREGATE_SHA256', pg_sha, flush=True)
