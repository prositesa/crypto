from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent / 'historical-pg'
Q.mkdir(exist_ok=True)
TOOLS = ['_wf/claude-85437152/pregate.py', '_wf/claude-85437152/run_with_receipt.py']
PLANS = ['.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md',
         'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md']


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()


def identity() -> dict[str, object]:
    return {
        'head': git('rev-parse', 'HEAD'), 'tree': git('rev-parse', 'HEAD^{tree}'),
        'status': git('status', '--porcelain=v1'), 'origin_main': git('rev-parse', 'origin/main'),
        'mergebase': git('merge-base', 'HEAD', 'origin/main'),
        'index': hashlib.sha256(subprocess.check_output(['git', '-C', str(WT), 'ls-files', '--stage'])).hexdigest(),
        'source_blobs': hashlib.sha256(subprocess.check_output(['git', '-C', str(WT), 'ls-tree', '-r', 'HEAD', '--', 'src'])).hexdigest(),
        'test_sha256': digest(WT / 'tests/unit/service/test_native_system_query_receiver.py'),
        'tools': {path: digest(ROOT / path) for path in TOOLS},
        'canonical_plans': {path: digest(ROOT / path) for path in PLANS},
        'worktree_decisions': {path: digest(WT / path) for path in PLANS[2:] + ['AGENTS.md']},
    }


before = identity()
assert before['head'] == '014b8459e9b384401fedcabf9b83794f8a7974c0'
assert before['status'] == '', before['status']
assert before['canonical_plans']['.cache/p5-design/PLAN.md'] == 'd89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
assert before['canonical_plans']['.cache/brain-design/PLAN.md'] == '0b990ed7e9893675b4855a37992e328b795a8c2efad1e03d796a7762717dd216'
(Q / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
argv = ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(ROOT / TOOLS[0]), str(WT)]
with (Q / 'PREGATE.log').open('wb') as log:
    result = subprocess.run(argv, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
after = identity()
receipt = {
    'argv': argv, 'no_overrides': True, 'before': before, 'after': after,
    'source_command_exit': result.returncode, 'clean_unchanged': before == after,
    'grade': 'DEFAULT_STATIC_PREGATE_ONLY_NEW_ONE_NATIVE_UNRUN',
    'log_sha256': digest(Q / 'PREGATE.log'),
}
(Q / 'PG_RECEIPT.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt, indent=2))
print((Q / 'PREGATE.log').read_text(encoding='utf-8', errors='replace')[-5000:])
raise SystemExit(0 if result.returncode == 0 and before == after else 1)
