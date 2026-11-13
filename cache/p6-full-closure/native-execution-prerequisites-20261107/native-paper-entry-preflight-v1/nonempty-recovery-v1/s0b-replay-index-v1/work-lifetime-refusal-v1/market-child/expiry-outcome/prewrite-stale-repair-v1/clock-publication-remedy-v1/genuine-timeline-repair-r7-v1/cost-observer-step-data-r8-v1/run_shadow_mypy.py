"""Exact shadow Mypy qualification only; no test or product execution."""
from pathlib import Path
import hashlib
import json
import subprocess

D = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
P = D / 'candidate_primary_test.py'
logical = 'tests/unit/service/test_native_paper_primary_effect_receiver.py'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
def context():
    paths = [p for folder in ('src', 'tests', 'scripts') for p in (W / folder).rglob('*.py')]
    paths += [W / 'pyproject.toml', *W.glob('requirements*.lock')]
    return {p.relative_to(W).as_posix(): sha(p) for p in sorted(set(paths))}
assert sha(P) == '9a84247a1e8ad9815d7363b3b756567c0d9b04850255a23ca0cb7b1993f6f8fa'
assert sha(W / logical) == '227e9346e476a5df78ae7617752897dadaaea170455904b066f98d5017dcfeba'
argv = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-B', '-m', 'mypy', '--no-incremental', '--cache-dir', str(D / 'mypy-cache'), '--shadow-file', str(W / logical), str(P), str(W / logical)]
before = context()
start = {'argv': argv, 'cwd': str(W), 'physical_source_commit_reported_byRoot': '851ce87c8354ddd117774e01759313841bcd4b83', 'physical_tree_reported_byRoot': '7094f9ee168c3952a931faedf75cd13bfaef5df5', 'candidate_before': sha(P), 'context_before': before}
(D / 'MYPY1_START.json').write_bytes((json.dumps(start, indent=2) + '\n').encode('utf-8'))
with (D / 'MYPY1.stdout.log').open('wb') as out, (D / 'MYPY1.stderr.log').open('wb') as err:
    run = subprocess.run(argv, cwd=W, stdout=out, stderr=err)
after = context()
result = {'exit': run.returncode, 'identity_qualified': before == after and sha(P) == start['candidate_before'], 'candidate_after': sha(P), 'context_after': after, 'stdout': (D / 'MYPY1.stdout.log').read_text(encoding='utf-8'), 'stderr': (D / 'MYPY1.stderr.log').read_text(encoding='utf-8'), 'runtime': 'UNRUN'}
(D / 'MYPY1_RESULT.json').write_bytes((json.dumps(result, indent=2) + '\n').encode('utf-8'))
print(json.dumps({k: v for k, v in result.items() if k != 'context_after'}))
assert result['exit'] == 0 and result['identity_qualified']
