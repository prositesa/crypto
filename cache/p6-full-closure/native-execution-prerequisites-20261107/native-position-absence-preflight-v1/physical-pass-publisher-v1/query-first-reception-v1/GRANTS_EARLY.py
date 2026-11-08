"""Run original AST scanners/tables only; no product/test execution."""
import ast
import json
import sys
from pathlib import Path

WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
sys.path[:0] = [str(WT), str(WT / 'src')]
from tests.architecture.rules import scope
from tests.architecture.rules.scope_brain import EARLY_BRAIN_GRANTS
from tests.architecture.rules.scope_kr import KR_GRANTS
from tests.architecture.rules.scope_mv import MV_GRANTS
from tests.architecture.rules.scope_sb import SB_GRANTS
from tests.architecture.rules.exec_static import scan_exec_controls, scan_exec_boundaries, scan_signing_boundary

grants = sum((getattr(scope, name) for name in (
    'PHASE_2_GRANTS', 'PHASE_3_GRANTS', 'PHASE_4_GRANTS', 'LINUX_PORT_GRANTS',
    'RUNTIME_GRANTS', 'PHASE_5_GRANTS', 'PHASE_10_GRANTS', 'PHASE_11_GRANTS', 'PHASE_19_GRANTS'
)), ()) + EARLY_BRAIN_GRANTS + KR_GRANTS + MV_GRANTS + SB_GRANTS
label = 'src/trader/store/repos/recon_runtime.py'
tree = ast.parse((WT / label).read_text(encoding='utf-8'))
raw = scope.scan_scope_law(tree, label)
results = {
    'grade': 'ORIGINAL_STATIC_AST_ONLY_NOT_NATIVE', 'source': label,
    'normal_grant_count': len(grants),
    'raw_scope': [r.render() for r in raw],
    'ungranted': [r.render() for r in scope.apply_grants(raw, grants)],
    'controls': [r.render() for r in scan_exec_controls(tree, label)],
    'boundaries': [r.render() for r in scan_exec_boundaries(tree, label)],
    'signing': [r.render() for r in scan_signing_boundary(tree, label)],
}
Path(__file__).with_suffix('.json').write_text(json.dumps(results, indent=2)+'\n', encoding='utf-8')
print(json.dumps(results))
assert not any(results[k] for k in ('ungranted','controls','boundaries','signing'))
