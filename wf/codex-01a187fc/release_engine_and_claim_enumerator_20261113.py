from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/engine-budget-v1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-complete-enumerator-budget-v1'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))
def put(p, value):
    raw = (json.dumps(value, indent=2) + '\n').encode('utf-8')
    if io(p).exists():
        assert io(p).read_bytes() == raw
        return hashlib.sha256(raw).hexdigest()
    with io(p).open('xb') as f:
        f.write(raw)
    assert io(p).read_bytes() == raw
    return hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env, check=True, capture_output=True).stdout

head = '5ca2d0ed78dad6e2cfc0b57eb78681079b8b4d2f'
assert git(W, 'rev-parse', 'HEAD').decode().strip() == head
pg_raw = io(B / 'current-pregate/RESULT.json').read_bytes()
pg = json.loads(pg_raw)
assert pg['head'] == head and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['git_metadata_count'] == 2584 and len(pg['actual_affected_paths']) == 207
pg_sha = hashlib.sha256(pg_raw).hexdigest()
selector = 'tests/unit/service/test_native_paper_fresh_bootstrap.py::test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool'
selector_sha = put(B / 'SELECTORS.json', [selector])
stamp = json.loads(io(B / 'ROOT_RELEASE.json').read_bytes())['utc'] if io(B / 'ROOT_RELEASE.json').exists() else datetime.now(timezone.utc).isoformat()
release = {'utc': stamp, 'head': head, 'pregate_sha256': pg_sha, 'selector_sha256': selector_sha, 'label': 'DIAG-ENGINE-5CA2-A', 'mode': 'pytest', 'leg': 'A', 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'reason': 'One changed genuine GR1/SystemClock/Writer test adds causal per-engine deadline cut and unchanged retry; original assertions retained', 'native': 'NONE; original bootstrap46976 keeps exclusive .3 window'}
put(B / 'ROOT_RELEASE.json', release)
E.mkdir(exist_ok=True)
put(E / 'CLAIM.json', {'utc': stamp, 'base': head, 'owner': 'SoleRoot01a187fc / win-naji', 'scope': 'Existing R6 section7 COMPLETE enumerator read-budget checkpoints, including in-memory debt-index/completion joins; existing authentic producer controls, synthetic completion data stays explicitly unqualified', 'files': ['src/trader/store/repos/paper_risk.py', 'tests/unit/service/test_native_paper_primary_effect_receiver.py'], 'design_sha256': '89877738b78d6f21d03f9fa2641919b2f33dd1ba049dc2804448564c28289abd', 'status': 'CLAIMED_SOURCE_UNEDITED', 'remaining': 'Other S4 census/mirrors/cost/ARM and R6 producers/lifecycle/default/whole gates remain OPEN'})
note = f'ANSWER {stamp} TO ROOT: PRIMARY5ca2 current original PG GREEN0/207, source2584metadata/2583public held, receipt{pg_sha}. RELEASE exactly changed genuine GR1 empty-engine projection control Linux A DIAG-ENGINE-5CA2-A through original845/c50; no runtime result yet. SoleRoot also claims existing R6 section7 COMPLETE enumerator remaining budget loops on SAME PR181, original producer and existing synthetic DATA controls kept distinct; no authority/constructor/API expansion. Other S4/R6/full5/6 OPEN. Native bootstrap46976 continues original mutex wait exclusively on .3, no overlap.'
for root in (W, R):
    p = root / 'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8').replace('\r\n', '\n')
    lines = [line for line in text.splitlines() if not (line.startswith('ANSWER ') and 'SoleRoot claims existing R6 section7 empty-engine Core projection budget' in line)]
    text = '\n'.join(lines) + '\n'
    anchor = '## Now (current entries only)\n'
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + '\n' + note + '\n', 1)
    prefix = '| P5 native PAPER PRIMARY effect receiver/completion |'
    rows = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(rows) <= 1
    row = prefix + ' SoleRoot01a187fc / win-naji; Draft PR181 | Empty-engine source/static/defaultPG PASS, changed genuine Linux control RELEASED. COMPLETE enumerator budget source IN PROGRESS. | Remaining S4 and R6 reception/QUERY/lifecycle/default, full5/6 acceptance OPEN. |'
    if rows:
        text = text.replace(rows[0], row, 1)
    else:
        board = next(line for line in text.splitlines() if line.startswith('| P5 nonflat S9 financial/risk recovery |'))
        text = text.replace(board, board + '\n' + row, 1)
    rule = '2026-11-13 branch handoff rows: Inspect the task branch work board independently of canonical main before preparing an edit. A row present on main may be absent on an older task branch. Insert one current row at the measured board anchor when absent; replace exactly one when present. A failed preparation must preserve its immutable files and resume by byte equality, never overwrite or imply a runtime launch.'
    paths = ['docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md']
    assert not git(root, 'diff', '--cached', '--name-only')
    assert p.read_bytes() == raw
    p.write_bytes(text.encode('utf-8'))
    for name in paths[1:]:
        target = root / name
        prior = target.read_bytes()
        body = prior.decode('utf-8').replace('\r\n', '\n')
        assert rule not in body and target.read_bytes() == prior
        target.write_bytes((body + '\n\n' + rule + '\n').encode('utf-8'))
    git(root, 'diff', '--check', '--', *paths)
    git(root, 'add', '--', *paths)
    git(root, 'commit', '-m', 'Release changed engine control and claim original enumerator budget work')
    branch = git(root, 'branch', '--show-current').decode().strip()
    current = git(root, 'rev-parse', 'HEAD').decode().strip()
    git(root, 'push', 'origin', branch)
    assert git(root, 'ls-remote', 'origin', 'refs/heads/' + branch).decode().split()[0] == current
    print(branch, current, flush=True)
print(json.dumps(release), flush=True)
