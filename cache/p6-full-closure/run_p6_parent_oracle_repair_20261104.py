from pathlib import Path
import json
import subprocess
import sys
import time

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p6-full-closure'
work = root / '.claude/worktrees/wf_9d669769-6a3-9'
target = root / '.cache/p6-worker-parent-death-oracle-repair1'
selector = 'tests/unit/deploy/test_brain_worker_parent_death.py::test_native_worker_parent_death_guard_in_isolated_coordinator'
assert json.loads((target / 'manifest.json').read_text(encoding='utf-8'))['head'] == '532111c43814b777e1715b2c3a17d0ae8edbd067'
if sys.argv[1] == 'arm':
    prior = root / '.cache/p5-e11-execution-config-first1/P5-E11-CONFIG-FIRST-ARM-router-result.json'
    print(json.dumps({'state': 'QUEUED_NOT_EXECUTING_TESTS', 'waiting_for': str(prior)}), flush=True)
    while True:
        current = json.loads(prior.read_text(encoding='utf-8'))
        if current.get('state') != 'RUNNING':
            break
        time.sleep(20)
    assert current.get('summary', {}).get('router', {}).get('removed') is True
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip() == '532111c43814b777e1715b2c3a17d0ae8edbd067'
    for name in ('docs/HANDOFF.md', 'tests/unit/deploy/test_brain_worker_parent_death.py'):
        path = work / name
        committed = subprocess.check_output(['git', 'show', 'HEAD:' + name], cwd=work)
        assert path.read_bytes().replace(b'\r\n', b'\n') == committed
        path.write_bytes(committed)
    subprocess.run(['git', 'add', '--renormalize', '--', 'docs/HANDOFF.md', 'tests/unit/deploy/test_brain_worker_parent_death.py'], cwd=work, check=True)
    command = [sys.executable, '-I', '-B', str(cache / 'p6-worker-parent-death-20261104/frozen_router.py'), str(work), str(target), 'P6-PARENT-ORACLE-REPAIR-ARM', selector]
else:
    assert sys.argv[1] == 'x86'
    command = [sys.executable, '-I', '-B', str(cache / 'frozen_native.py'), 'pytest', str(target), 'P6-PARENT-ORACLE-REPAIR-X86', 'B', selector]
subprocess.run(command, cwd=root, check=True)
