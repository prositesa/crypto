from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/SI5-verified-main-merge-20261031/Gate71-integration-v1/PR70-merge'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


def sha(data):
    return hashlib.sha256(data).hexdigest()


assert git('branch', '--show-current') == 'codex/p6-status-intent'
assert not git('status', '--porcelain')
main = git('rev-parse', 'main')
head = git('rev-parse', 'HEAD')
assert git('rev-parse', '--short=9', 'HEAD') == '8d3fdb081'
subprocess.run(['git', 'merge-base', '--is-ancestor', '13db000fba55b4ed4cfe37cfa81db7ee5b904e2c', main], cwd=WORK, check=True)
BASE.mkdir(parents=True)
ours = subprocess.check_output(['git', 'show', head + ':docs/HANDOFF.md'], cwd=WORK)
theirs = subprocess.check_output(['git', 'show', main + ':docs/HANDOFF.md'], cwd=WORK)
base = git('merge-base', head, main)
(BASE / 'ours-HANDOFF.md').write_bytes(ours)
(BASE / 'main-HANDOFF.md').write_bytes(theirs)
(BASE / 'base-HANDOFF.md').write_bytes(subprocess.check_output(['git', 'show', base + ':docs/HANDOFF.md'], cwd=WORK))
completed = subprocess.run(['git', 'merge', '--no-ff', '--no-commit', main], cwd=WORK, capture_output=True)
(BASE / 'merge.stdout.txt').write_bytes(completed.stdout)
(BASE / 'merge.stderr.txt').write_bytes(completed.stderr)
unmerged = git('diff', '--name-only', '--diff-filter=U').splitlines()
if completed.returncode and unmerged != ['docs/HANDOFF.md']:
    (BASE / 'STOP.json').write_text(json.dumps({'state': 'UNEXPECTED_MERGE_STOP_NO_RESOLUTION', 'exit': completed.returncode, 'unmerged': unmerged}, indent=2) + '\n', encoding='utf-8')
    raise SystemExit(1)
if unmerged:
    (BASE / 'unmerged-HANDOFF.md').write_bytes((WORK / 'docs/HANDOFF.md').read_bytes())
incoming = theirs.decode('utf-8').splitlines()
own = ours.decode('utf-8').splitlines()
for prefix in ('- **P6 R12 Core STATUS CURRENT', '| P6 R12 protected Core STATUS intent |', '- 2026-10-30 (ROOT الحالي'):
    value = next(line for line in own if line.startswith(prefix))
    indexes = [i for i, line in enumerate(incoming) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    incoming[indexes[0]] = value
prefix = '- **P6 R12 Core STATUS CURRENT'
at = next(i for i, line in enumerate(incoming) if line.startswith(prefix))
incoming[at] += (' Gate71ordinarymainintegration THISmerge: verifiedPR71 main13db/head23365, Gate178b6c94 androutertestsource adopted EXACTfrommain '
                 'without RootGate edits. HANDOFF conflict preserves allincomingforeignrows/Now plus latestownR12/Arabic, originalthreeversionssaved '
                 'Gate71-integration-v1/PR70-merge. Existingfrozenreceiptsremainoriginalfc59; NEWGate common _run_parts/router/private-dirs inputs '
                 'notqualified byunchangedGateclass alone. NEXT savedsource impact/affectedarchitecture and x86 meaningfulchanged-input checks before '
                 'expensivewholegate/target/release; currentintegration isNOTfullgateGREEN. ProductionKernel/Runner/SBox/Root/factory/SIZE/SI925/phaseOPEN.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = next(i for i, line in enumerate(incoming) if line.startswith(prefix))
incoming[at] = incoming[at][:-2] + ' Gate71ordinarymainimport inTHISmerge/Gate178b exact, affectedinput/architecturequalificationNEXT/open; originalfc59receiptsunchanged. |'
path = WORK / 'docs/HANDOFF.md'
path.write_text('\n'.join(incoming) + '\n', encoding='utf-8', newline='\n')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=WORK, check=True)
assert not git('diff', '--name-only', '--diff-filter=U')
staged = set(git('diff', '--cached', '--name-only').splitlines())
assert staged <= {'docs/HANDOFF.md', 'scripts/linux_gate.py', 'tests/unit/scaffold/test_linux_gate_router.py'}, staged
gate = WORK / 'scripts/linux_gate.py'
assert hashlib.sha256(gate.read_bytes()).hexdigest() == '178b6c94c525a5b996c9fa0c0a6440eafa49ffa9ffb518865175609aed5e8107'
for name in ('scripts/linux_gate.py', 'tests/unit/scaffold/test_linux_gate_router.py'):
    assert (WORK / name).read_bytes() == subprocess.check_output(['git', 'show', main + ':' + name], cwd=WORK)
for args in (['commit', '-m', 'merge: integrate verified Gate71 dependency for Phase 6 validation'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
receipt = {'state': 'ORDINARY_GATE71_DEPENDENCY_MERGED_CHECKS_OPEN', 'before': head, 'main': main, 'merge': git('rev-parse', 'HEAD'),
    'Gate_sha256': hashlib.sha256(gate.read_bytes()).hexdigest(), 'HANDOFF_ours_sha256': sha(ours), 'HANDOFF_main_sha256': sha(theirs),
    'conflicts': unmerged, 'changed_files': sorted(staged), 'owner': 'ROOT01a187fc integration only; ClaudeownsGate',
    'remaining': 'Current newGate affectedAST+architecture/native inputqualification beforeauthoritativewholegates/target/release; no readiness fromordinarymerge.'}
(BASE / 'RESULT.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt), flush=True)
