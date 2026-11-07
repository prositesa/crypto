from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/query-first-reception-v1'
test = 'tests/unit/service/test_native_recon_adoption.py'
base = '45f4c990172b617b8fdf1c8aaa559e2303b5a9cf'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == base
old = ast.parse(subprocess.check_output(['git', 'show', base + ':' + test], cwd=W).decode('utf-8'))
new = ast.parse((W / test).read_text(encoding='utf-8'))
def functions(parsed):
    return {node.name: ast.dump(node, include_attributes=False) for node in parsed.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
old_functions, new_functions = functions(old), functions(new)
assert all(new_functions[name] == node for name, node in old_functions.items())
added = sorted(new_functions.keys() - old_functions.keys())
assert added == ['test_original_source_early_reception_survives_discard_before_later_query_commit']
for name in ['src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py', 'src/trader/store/repos/execution.py']:
    assert (W / name).read_bytes() == subprocess.check_output(['git', 'show', base + ':' + name], cwd=W)
for command in [['git', 'diff', '--check'], ['git', 'add', '--', test, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'test(recon): prepare original Source cross-pass reception causal control before fix']]:
    subprocess.run(command, cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
proof = {
    'status': 'TEST_SOURCE_ONLY/NATIVE1UNRUN/SOURCE_REVIEW_OPEN/PRODUCT_UNCHANGED',
    'head': head, 'base': base, 'owner': '/root/recon_takeover', 'reviewer': '/root/e11_takeover',
    'selector': test + '::' + added[0], 'test_sha256': hashlib.sha256((W / test).read_bytes()).hexdigest(),
    'source_trace': ['Source.capture_fills builds actual retained receipt with original Source/task/reader/result/received time', 'Source._flush_receptions_owned records admitted metadata independently of later logical pass success', 'Recon._run_pass creates new _Collected per pass and may return for unusable clock after fill capture', 'Recon.fill_receipts and capture_pass retain only current pass receipts; no cross-pass earliest forwarding found', 'current d860 consumer authenticates current exact OMS effect receipt but rejects any valid earlier historical note rather than selecting first historical reception independently'],
    'original_source_causal_control': 'Bound real Source +real keyless reader graph; original actual task capture_fills, independent native flush, no financial publication then physical quiesce; later original real OMS SQL receiver commits same actual fills with exact later receipt; consumer must retain earliest original reception and actual later association/query cause. Read/result/proof fixture DATA grants no full private Source/exchange/LIVE authority.',
    'before_after_runtime_evidence': 'NONE/UNRUN. This measured source trace is not native causal evidence. Under Root instruction no product fix before actual permitted original-source control after ClaudeF release.',
    'expected_current_frontier_not_a_run': 'RECON_QUERY_FILL_ORIGINAL_RECEPTION_REQUIRED in current consumer for earlier sameboot/fill_json note',
    'original_global_functions_exact': len(old_functions), 'new_nodes_unrun': 1, 'total_new_query_nodes_unrun': 11,
    'statics': 'ruff/check/format/mypy strict on whole changed test file exit0; original product files exact; literal new test function selector ASTchecked; no parametrized request name introduced',
    'draft_findings_retained': ['HANDOFF trailing whitespace prevented first doc commit; corrected before actual checkpoint commit. Existing authorized whole adoption test edits continued as WIP, no readiness/commit sequence fell through.', 'New causal trace statement count54 exceeded50; explicit narrow PLR0915 rationale retains actual capture/physical flush/retirement/SQL sequence.'],
    'sync': '99703 terminal exit1 LOCK_HELD; no override/cache mirror claim',
    'next': 'Root Source review OPEN and default pregateRED7 owner routing; after explicit exclusive release run this ORIGINAL control first before any product fix. Independently authenticate exact current-effect receipt, then earliest fully authenticated native historical timing. No temporal restamp or Store authority expansion.',
}
(Q / 'CROSS_PASS_QUERY_CAUSAL_PREPARED.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head': head, 'old_functions_exact': len(old_functions), 'new_native_unrun': 1}, indent=2))
