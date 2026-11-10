from pathlib import Path
import ast
import copy
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-current-integration'
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
base = '7307604d8f95cb285c48d468d74a5dcb69f6adae'
test_name = 'tests/unit/service/test_default_paper_bootstrap.py'
helper_name = 'tests/support/native_paper_cold.py'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)

assert git('rev-parse', 'HEAD').decode().strip() == '503e00250b5b85d363ce53ba99cfb9c3b6aee4b3'
assert not git('diff', '--name-only', base, '--', 'src')
old = ast.parse(git('show', base + ':' + test_name).decode('utf-8'))
new_test = (W / test_name).read_bytes()
new = ast.parse(new_test.decode('utf-8'))
node_types = (ast.FunctionDef, ast.AsyncFunctionDef)
old_funcs = {n.name: n for n in old.body if isinstance(n, node_types)}
new_funcs = {n.name: copy.deepcopy(n) for n in new.body if isinstance(n, node_types)}
assert old_funcs.keys() == new_funcs.keys()
for name, before in old_funcs.items():
    after = new_funcs[name]
    if name == '_declared_peer_inputs':
        after.body = [n for n in after.body if not (
            isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'original_read_settings' for t in n.targets)
            or isinstance(n, ast.FunctionDef) and n.name in ('read_transport_settings', 'declared_stream_settings')
        )]
        for node in after.body:
            if isinstance(node, ast.With):
                node.body = [n for n in node.body if not (
                    isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                    and len(n.value.args) > 1 and isinstance(n.value.args[1], ast.Constant)
                    and n.value.args[1].value in ('transport_settings', 'StreamSettings')
                )]
    assert ast.dump(after, include_attributes=False) == ast.dump(before, include_attributes=False), name

def strings(tree: ast.Module) -> dict[str, str]:
    return {n.targets[0].id: n.value.value for n in tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}

old_strings, new_strings = strings(old), strings(new)
assert old_strings.keys() == new_strings.keys()
for name, before in old_strings.items():
    after = new_strings[name]
    if name in ('_COLD_CONSUMER', '_MODULE_CONSUMER'):
        after = after.replace('tests.support.native_paper_cold', 'tests.unit.service.test_native_paper_financial_source')
    assert before == after, name
    if name.startswith('_COLD') or name == '_MODULE_CONSUMER':
        ast.parse(new_strings[name])
for node in ast.walk(new):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
        assert 'request' not in {v.strip() for v in node.args[0].value.split(',')}
helper_bytes = (W / helper_name).read_bytes()
helper_ast = ast.parse(helper_bytes.decode('utf-8'))
helper_funcs = {n.name: n for n in helper_ast.body if isinstance(n, node_types)}
assert set(helper_funcs) == {'actual_core', 'actual_unstarted_public_source'}
warm = ast.parse((W / 'tests/unit/service/test_native_paper_financial_source.py').read_text(encoding='utf-8'))
warm_source = next(n for n in warm.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'actual_unstarted_public_source')
actual_source = copy.deepcopy(helper_funcs['actual_unstarted_public_source'])
assert isinstance(actual_source.body[0], ast.Expr) and isinstance(actual_source.body[0].value, ast.Constant)
actual_source.body.pop(0)
assert ast.dump(actual_source, include_attributes=False) == ast.dump(warm_source, include_attributes=False)
imports = [n.module for n in helper_ast.body if isinstance(n, ast.ImportFrom)]
assert not any(n and ('test_app' in n or 'test_paper_profiles' in n or 'execution_bootstrap' in n or 'test_native_paper_financial_source' in n) for n in imports)
actual_result = json.loads((O / 'ROOT_E4_ACTUAL_NATIVE41_RESULT.json').read_text(encoding='utf-8'))
assert len(actual_result['failed_selectors']) == 15
proof = {'base': base, 'product_src_exact_base': True, 'all_old_test_functions_inverse_exact': sorted(old_funcs), 'all_old_child_constants_inverse_exact': sorted(old_strings), 'only_two_cold_helper_imports_replaced': True, 'actual_public_source_fixture_AST_exact_warm_after_docstring': True, 'fixture_imports': imports, 'native_cold_import_closure_proof': 'PENDING actual unchanged absent assertion in failed14; no HOST Linux import performed', 'physical_core': 'Same load_settings/bootstrap fourpaths/20s shutdown, original two ConfigRows/sharedFUNCTIONAL_JOURNAL_WAIT_MS/audited _seed_data, original ExecutionStoreRuntime/Writer and close. No fake physical ownership/publication.'}
proof_path = O / 'FAILED15_FIXTURE_SOURCE_INVERSE.json'
proof_bytes = (json.dumps(proof, indent=2) + '\n').encode('utf-8')
if proof_path.exists():
    assert json.loads(proof_path.read_text(encoding='utf-8')) == proof
else:
    proof_path.write_bytes(proof_bytes)
agents = W / 'AGENTS.md'
agents_before = agents.read_bytes()
rule = '\nCold first-import controls must keep the entire fixture import graph cold, including test-helper dependencies that import app or execution bootstrap. Use a finite import-safe physical fixture; never delete sys.modules entries, remove the absent-module assertion, or substitute fake owners. Loopback origins must receive their explicit test-only plaintext flag while constructing validated HTTP/stream settings, before an original transport factory; a factory wrapper cannot repair settings already rejected. Production flags, origin checks and defining-original guards remain unchanged.\n'
ledger = W / 'docs/spec/mistakes-ledger.md'
ledger_before = ledger.read_bytes()
ls = ledger_before.decode('utf-8').replace('\r\n', '\n')
separator = '|---|---|---|---|---|---|---|\n'
ledger_anchor = '### Tests and gates\n\n| Date | Who | Mistake | Cost | Cause | Prevention now | Source |\n' + separator
assert ls.count(ledger_anchor) == 1
rows = '| 2026-11-10 | Codex/Root + UID source | Fourteen cold controls imported financial_source helpers whose transitive paper_profiles/test_app imports loaded their consumer first | Actual e4 native41:26PASS15FAIL/CLEAN; fourteen before-mutation absent assertions | Earlier import review covered direct imports only | Keep absent/donor0/restore assertions and use finite physical fixture without app/bootstrap imports; original public Source body exact | DIAG-DEFAULT-SERVICE41-E4A9-ARM-A; ROOT_E4_ACTUAL_NATIVE41_RESULT.json |\n'
rows += '| 2026-11-10 | Codex/Root + UID source | Loopback positive patched factories after runtime already constructed settings with explicit plaintext=False | Actual positive refused original TransportSettings policy before callback | Test wire DATA flag applied at wrong boundary | Explicit test-only HTTP/stream settings construction flags with original factories; all product flags/policy unchanged | Same actual e4 receipt; failed15 fixture source inverse |\n'
rows += '| 2026-11-10 | Codex/Root | Fixture preparation assumed LF and a global count of two repeated child imports | Guards stopped before test/source writes; HF-only claim503e preserved | Whole-file literal count was not scoped to its child constant | Preserve existing line endings in claim and select exact named child AST range before replacement; dependent checks stopped on nonzero | prepare_default_fixture_repair.py; original native failure unchanged |\n'
ls = ls.replace(ledger_anchor, ledger_anchor + rows, 1)
hf = W / 'docs/HANDOFF.md'
hf_before = hf.read_bytes()
s = hf_before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Root failed15 fixture successor frozen next on ordinary fundingunion7307604d. ALL product/config unchanged730; all old test functions inverse exact after ONLY declared loopback DATA construction wrappers and two cold fixture imports, all other child payloads/oracles exact. NEW finite tests/support/native_paper_cold.py uses original physical Store/config fixture and actual unstarted Source body AST exact; no app/bootstrap helper import, no sys.modules removal or fake authority. Native true cold-closure proof remains pending unchanged absent assertions. Same real loopback origins/original HTTP/stream factories, explicit plaintext test flag before validation; productionFalse unchanged. Ruff/format/strictMypy2 GREEN; first ignored-template Ruff used wrong non-test path (not Source acceptance) and prep CRLF/count guards stopped before test writes, corrected with scoped AST matching. Wholefailed15 nativeUNRUN on successor, old26 retained separately. Next ordinary copye831 exactleaf integration after source reviewa43d6ec6 then ONE current DEFAULT fullaffectedPG and firstNEW37+40 plus failed15/genuine Service positive. Full5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
lines = s.splitlines(keepends=True)
for i, line in enumerate(lines):
    if line.startswith('| P5 current PAPER consumer integration |'):
        lines[i] = '| P5 current PAPER consumer integration | Root01a187fc / win-naji | Funding730 union retained; failed15 test-fixture successor source frozen next, current bounded2 staticGREEN/all product730 held. Olde4 native26PASS15FAIL/CLEAN retained. Copye831 source-reviewed ordinary integration then current fullaffected/static/native new37+40+failed15; default operating/fullphase OPEN. |\n'
s = ''.join(lines)
assert agents.read_bytes() == agents_before and ledger.read_bytes() == ledger_before and hf.read_bytes() == hf_before
agents.write_bytes(agents_before + rule.encode('utf-8'))
ledger.write_text(ls, encoding='utf-8')
hf.write_text(s, encoding='utf-8')
for args in (['add', '--', test_name, helper_name, 'AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md'], ['commit', '-m', 'Keep native default test fixtures cold and declare loopback settings before validation'], ['push', 'origin', 'HEAD']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
packet = {'status': 'FROZEN_TEST_FIXTURE_SOURCE_ONLY_FAILED15_NATIVE_UNRUN', 'head': head, 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'base': base, 'source_product_exact_base': True, 'worktree': str(W), 'test_sha256': hashlib.sha256(new_test).hexdigest(), 'helper_sha256': hashlib.sha256(helper_bytes).hexdigest(), 'source_inverse_sha256': hashlib.sha256(proof_path.read_bytes()).hexdigest(), 'failed_selectors': actual_result['failed_selectors'], 'checks': {'ruff': 'All checks passed!', 'format': '2 files already formatted', 'strict_mypy': 'Success: no issues found in 2 source files'}, 'remaining': 'Current affected/dependency architecture, failed15 native, first37Domain+40Funding and genuine Service positive; no default operating or full phase acceptance.'}
target = O / 'FAILED15_FIXTURE_FROZEN.json'
assert not target.exists()
target.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
(O / 'FAILED15_FIXTURE.patch').write_bytes(git('diff', base, head, '--', test_name, helper_name))
print('FAILED15_FIXTURE_FROZEN', head, hashlib.sha256(target.read_bytes()).hexdigest())
