import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p4-impl/R11/resume-20261019'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
frozen_path = cache / 'market-sibling-before-linux-v3.json'
frozen = json.loads(frozen_path.read_bytes())
assert len(frozen['pins']) == 948
changed = [name for name, pin in frozen['pins'].items() if sha((root / name).read_bytes()) != pin]
assert not changed, changed
name = 'tests/unit/ctl/test_paper_guard_wiring.py'
old = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', 'f51f88e7:' + name], cwd=root)
assert sha(old) == 'c779b5ee33b3ed08185e77f3e757b576dbeaf83a781c474dce578c5c22f81d25'
new = (root / name).read_bytes()
def functions(raw):
    text = raw.decode('utf-8')
    return {node.name: (ast.dump(node, include_attributes=False), ast.get_source_segment(text, node)) for node in ast.parse(text).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
before, after = functions(old), functions(new)
assert len(before) == 18
assert all(after[key] == value for key, value in before.items())
assert len(after) == 22
run = root / '.cache/linux-gate/R11-MARKET-SIBLING/run-0002'
summary = json.loads((run / 'summary.json').read_bytes())
log = (run / 'pytest-B.log').read_text()
marker = 'LINUX-GATE-RESULT '
raw_report = json.loads(next(line[len(marker):] for line in log.splitlines() if line.startswith(marker)))
assert summary['verdict'] == 'GREEN' and summary['findings'] == []
assert summary['head'] == frozen['head'] == 'f51f88e7291daef21edca2d060944398a0673dea'
assert raw_report['steps'] == summary['steps']
step = summary['steps']['pytest-B']
assert step['exit'] == 0
assert step['report'] == {'exit_status': 0, 'outcomes': {'passed': 38}, 'deselected': 0, 'failures': [], 'skips': {}}
assert summary['machine'] == 'x86_64' and summary['python'].startswith('3.14.')
raw_paths = [run / 'summary.json', run / 'pytest-B.log', root / '.cache/linux-gate/R11-MARKET-SIBLING/run-0001/summary.json', root / '.cache/linux-gate/R11-MARKET-SIBLING/run-0001/pytest-B.log', frozen_path]
receipt = {'schema': 'r11-genuine-market-sibling-root-proof-v1', 'at': datetime.now(timezone.utc).isoformat(), 'all948TrackedExactBeforeDocumentation': True, 'original18FunctionsASTAndSourceExact': True, 'newFunctions': sorted(set(after)-set(before)), 'finalSourceSha256': sha(new), 'linux': {'run': str(run.relative_to(root)), 'passed': 38, 'deselected': 0, 'failed': 0, 'skipped': 0, 'pytestSeconds': step['seconds'], 'python': summary['python'], 'maxRssKiB': summary['max_rss_kib']}, 'initialFocused': 'run-0001: 2 passed, 36 deselected; before helper docstring-only adjustment', 'rawPins': {str(p.relative_to(root)): {'bytes': p.stat().st_size, 'sha256': sha(p.read_bytes())} for p in raw_paths}, 'scope': 'Test-only completion of genuine market sibling prepublication and currentness controls; no production changes or full-R11 acceptance', 'independentReview': {'agent': 'market_control_review', 'status': 'CLOSED, no functional blocker; retire semantics checked; all18 original AST retained; docstring correction adopted'}, 'routineRechecksReused': ['USER-RISK-DISSENT/run-0008', 'legacy 28 canonical bytes and 200 ordered IDs at recorded epoch'], 'remaining': ['native Stage A same-bundle lifecycle bridge', 'real CoinMappingFacts producer and preserved MV2 review', 'genuine completeness observation time', 'nonflat owned book acquisition', 'effective18P/FeeSource/admission', 'durable orders/Linux vault/e-mail delivery', 'broader thread/ABA/signing/durability proof']}
out = cache / 'market-sibling-root-result-v1.json'
out.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes()), 'all948Exact': True, 'original18Exact': True, 'linuxPassed': 38}))
