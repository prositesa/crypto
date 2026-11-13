from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-postcommit-source-v1'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env, check=True, capture_output=True).stdout

result_raw = (B / 'DIAG-WORK-LIFETIME-487C-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(result_raw).hexdigest() == '478562a805f66dd18c866b39537769f737f8bd1e2328ed08ddb399efc1481b66'
actual = json.loads(result_raw)
assert actual['exit'] == 1 and actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
claim = {'status': 'CLAIMED_BEFORE_SOURCE_EDIT', 'owner': 'SoleRoot01a187fc / win-naji / SAME PR181', 'file': 'tests/unit/service/test_native_paper_initial_state.py', 'source_base': '487cc2df05271e5ee62dbb0034ef602a32ac430d', 'observed': 'Actual original funding _point clause9: source root changed, all clock flags true; financial/head/clock references same; market governing/observations/fences changed, native_quality same. Lifetime observer rows empty: previous publication failure remains unmeasured.', 'source_cause': 'InitialCase fake period_frame honors emitting=False only for markPrice; original bootstrap observer sets this flag, leaving other public frames emitted despite intended quiescence. Proposed test-fixture-only gate for all synthetic frames, same original bootstrap point/clock/deadlines/transport/guards.', 'runtime_evidence': hashlib.sha256(result_raw).hexdigest(), 'next': 'Narrow fixture edit, whole old-function inverse except declared predicate, static/current qualification and only previously failed genuine scenario. No pass/solecause/full acceptance claim.'}
(B / 'BOOTSTRAP_FIXTURE_CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
positive = {'status': 'WIP_STATIC_PASS_RUNTIME_UNRUN', 'files': ['tests/unit/service/test_native_paper_system_journal.py', 'tests/unit/service/test_native_paper_primary_observed.py'], 'scope': 'Only actual post-FULL source publication equality and registry retirement assertions in original genuine producers; no donated source', 'ruff': {'exit': 0, 'chunk': '346112'}, 'format': {'exit': 0, 'chunk': 'a72215'}, 'mypy': {'exit': 0, 'chunk': '22fa49'}, 'initial_refusal': 'positive-controls-static1.json'}
(E / 'GENUINE_POSITIVE_SOURCE_WIP.json').write_text(json.dumps(positive, indent=2) + '\n', encoding='utf-8')
note = 'ANSWER 2026-11-13 TO ROOT: One lifetime diagnostic487c TERMINAL RED1/CLEAN actual478562a805f66dd18c866b39537769f737f8bd1e2328ed08ddb399efc1481b66,12.8s. It failed earlier during genuine GENESIS; original existing setup observer proves funding _point clause9, clock usable/stable and unchanged, only market root/observations/fences moved. New lifetime observer retired with rows0; original58e9 preapproval failure remains UNMEASURED, not fixed. SoleRoot claims SAME InitialCase test-fixture period_frame: original bootstrap emitting=False currently stops mark only while other fake frames continue; gate all declared fake frames at that same original bootstrap point, no product clock/root/guard/budget change. Genuine S5 source/retirement positive assertions added to existing two producers, static2 PASS/runtime UNRUN; original statement-count refusal preserved and only new assertions placed in existing coordinate helper. NEXT narrow fixture repair then only failed genuine scenario. Original native deploy96519 still pending mutex; whole5/6 OPEN.'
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
    text = text.replace(rows[0], prefix + ' SoleRoot01a187fc / win-naji; PR181 | Engine1 PASS retained. Original publication RED58e9; current487c earlier GENESIS RED1 actual market-root churn with valid clock. Narrow original fake-peer quiescence claim active; product guards held. S5 source/positive controls static PASS, runtime/error controls unfinished. Full5/6 OPEN. |', 1)
    assert not git(root, 'diff', '--cached', '--name-only')
    assert p.read_bytes() == raw
    p.write_bytes(text.encode('utf-8'))
    files = ['docs/HANDOFF.md'] + (positive['files'] if root == W else [])
    git(root, 'diff', '--check', '--', *files)
    git(root, 'add', '--', *files)
    git(root, 'commit', '-m', 'Preserve genuine source controls and claim measured bootstrap peer repair')
    head = git(root, 'rev-parse', 'HEAD').decode().strip()
    branch = git(root, 'branch', '--show-current').decode().strip()
    git(root, 'push', 'origin', branch)
    assert git(root, 'ls-remote', 'origin', 'refs/heads/' + branch).decode().split()[0] == head
    print(branch, head, flush=True)
