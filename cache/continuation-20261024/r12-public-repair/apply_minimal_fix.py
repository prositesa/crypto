"""Apply released exact fix, extracting only the listing loop to meet native complexity limits."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
REL = 'src/trader/admin/ctl/risk_wiring.py'
target = WT / REL
original = target.read_bytes()
assert hashlib.sha256(original).hexdigest() == '9799ca8b87f3c2cef01e573977073d759ac56f240dffcd35ecf9b6157f8cb67b'
v1 = (HERE / 'minimal-fix-proposal/risk_wiring.py').read_bytes()
assert hashlib.sha256(v1).hexdigest() == '2e4f26e6668c233eed4575ab1a9307f2d0b25b0ff7218a2a4530b06b70602497'
text = v1.decode('utf-8')
start = text.index('    rest = runtime.clock_bundle.market\n', text.index('async def _bootstrap_market('))
stop = text.index('    inputs.schedule = await _optional_public(', start)
listing_body = text[start:stop]
assert listing_body.count('for _attempt in range(MAX_RISK_LISTING_READ_ATTEMPTS)') == 1
helper = '''async def _bootstrap_risk_listings(
    keys: set[InstrumentKey],
    deadline: int,
    resources: CheckResources,
    runtime: VirtualAccountRuntime,
    inputs: HubRiskInputs,
) -> None:
''' + listing_body + '\n\n'
text = text[:start] + '    await _bootstrap_risk_listings(keys, deadline, resources, runtime, inputs)\n    rest = runtime.clock_bundle.market\n' + text[stop:]
position = text.index('async def _bootstrap_market(')
text = text[:position] + helper + text[position:]
candidate = text.encode('utf-8')
compile(candidate, REL, 'exec')
tree = ast.parse(candidate)
main = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == '_bootstrap_risk_listings')
expected_body = ast.parse('if True:\n' + listing_body).body[0].body
assert ast.dump(ast.Module(body=main.body, type_ignores=[]), include_attributes=False) == ast.dump(ast.Module(body=expected_body, type_ignores=[]), include_attributes=False)
v2 = HERE / 'minimal-fix-v2'
v2.mkdir(exist_ok=False)
(v2 / 'risk_wiring.py').write_bytes(candidate)
(v2 / 'minimal.patch').write_text(''.join(difflib.unified_diff(original.decode().splitlines(keepends=True), text.splitlines(keepends=True), fromfile='a/' + REL, tofile='b/' + REL)), encoding='utf-8', newline='')
target.write_bytes(candidate)
receipt = {'status': 'ROOT_RELEASED_MINIMAL_FIX_APPLIED', 'base_sha256': hashlib.sha256(original).hexdigest(), 'approved_v1_sha256': hashlib.sha256(v1).hexdigest(), 'applied_preformat_sha256': hashlib.sha256(candidate).hexdigest(), 'complexity_refactor': 'The exact v1 listing-loop body was moved unchanged into one five-argument async helper; original sequential await, shared deadline/budgets, native owned rows and retry guards remain. No noqa/limits relaxed.', 'only_tracked_product_path': REL, 'original_operator_ValueError_cause_not_claimed': True, 'no_network_or_tests_run': True}
(v2 / 'apply-receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(receipt))
