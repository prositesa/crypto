from pathlib import Path
import ast
import datetime
import hashlib
import inspect
import json
import subprocess
import warnings

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-current-integration'
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
base = '69f9e1f2a48f0024ddc973b78375779b1b14aca0'
path = 'tests/unit/service/test_default_paper_bootstrap.py'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)

assert git('rev-parse', 'HEAD').decode().strip() == '54ff1473c615d10f2cd573f9b3354d160612b934'
assert not git('diff', '--name-only', base, '--', 'src')
before_test = git('show', base + ':' + path)
test = (W / path).read_bytes()
old, new = ast.parse(before_test.decode('utf-8')), ast.parse(test.decode('utf-8'))
old_nodes = {n.name: n for n in old.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_nodes = {n.name: n for n in new.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
positive = 'test_actual_default_runtime_reaches_one_original_paper_constructor_without_live_root'
assert set(new_nodes) - set(old_nodes) == {'_retirement_observation'}
for name, node in old_nodes.items():
    if name != positive:
        assert ast.dump(node, include_attributes=False) == ast.dump(new_nodes[name], include_attributes=False), name
def text_constants(tree: ast.Module) -> dict[str, str]:
    return {n.targets[0].id: n.value.value for n in tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}

old_texts, new_texts = text_constants(old), text_constants(new)
for name, value in old_texts.items():
    if name != '_COLD_CONSUMER':
        assert new_texts[name] == value, name
child = ast.parse(new_texts['_COLD_CONSUMER'])
plain = next(n for n in child.body if isinstance(n, ast.FunctionDef) and n.name == 'donor')
async_donor = next(n for n in child.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'async_donor')
local = {}
exec(compile(ast.Module(body=[plain, async_donor], type_ignores=[]), '<actual-donor-code-definitions-only>', 'exec'), local)
assert local['donor'].__closure__ is local['async_donor'].__closure__ is None
exec('def plain_target(*args, **kwargs):\n    return None\nasync def async_target(*args, **kwargs):\n    return None\n', local)
checks = []
for target_name, correct, wrong in [('plain_target', 'donor', 'async_donor'), ('async_target', 'async_donor', 'donor')]:
    target = local[target_name]
    original = target.__code__
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            target.__code__ = local[correct].__code__
        assert target.__code__ is local[correct].__code__
        assert inspect.iscoroutinefunction(target) == (target_name == 'async_target')
        target.__code__ = original
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error')
                target.__code__ = local[wrong].__code__
        except DeprecationWarning:
            rejected = True
        else:
            rejected = False
        assert rejected, target_name
        checks.append({'actual_code_setter': target_name, 'matching_code_accepted': True, 'wrong_flavour_mutant_rejected_by_Werror': rejected})
    finally:
        target.__code__ = original
for value in new_texts.values():
    if 'sys.argv' in value:
        ast.parse(value)
for node in ast.walk(new):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
        assert 'request' not in {v.strip() for v in node.args[0].value.split(',')}
result = json.loads((O / 'ROOT_ACTUAL_NATIVE93_RESULT.json').read_text(encoding='utf-8'))
selectors = result['groups']['Default']['failed_selectors']
assert len(selectors) == 4
proof = {'base': base, 'all_product_config_inputs_unchanged': True, 'all_old_functions_except_declared_positive_AST_exact': sorted(set(old_nodes) - {positive}), 'all_other_cold_payloads_exact': sorted(set(old_texts) - {'_COLD_CONSUMER'}), 'new_test_only_helper': '_retirement_observation; bounded4actualTaskstates+6originalownerbools, no payload or time read', 'host_controls': checks, 'host_limits': 'CP3.14.6 real local Function Code setters only. No tests/conftest/Linux runtime import, no native/gate/ownership qualification.', 'positive_measurement': 'Source _reap/_retire unchanged. Expected Group kept; escaping actual failure wrapped with exact scalar Task/release observation and original exception chain. Product repair onlyafter measured field facts.'}
proof_path = O / 'ROOT_DEFAULT4_DIAG_PROOF.json'
assert not proof_path.exists()
proof_path.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
agents = W / 'AGENTS.md'
agents_before = agents.read_bytes()
rule = '\nBefore substituting donor __code__ in a strict-warning control, preserve the actual original coroutine/generator/plain flavour and closure arity; a setter deprecation is a preparation failure, not an exercised boundary. Never suppress -Werror to reach the subject. For a startup cancellation followed by retirement failure, collect bounded original retained-Task and physical-release metadata at the actual failed boundary before changing product drain rules or expected exception grouping; keep the original exception chain and no false readiness.\n'
ledger = W / 'docs/spec/mistakes-ledger.md'
ledger_before = ledger.read_bytes()
ls = ledger_before.decode('utf-8').replace('\r\n', '\n')
anchor = '### Tests and gates\n\n| Date | Who | Mistake | Cost | Cause | Prevention now | Source |\n|---|---|---|---|---|---|---|\n'
assert ls.count(anchor) == 1
rows = '| 2026-11-10 | Codex/Root + UID fixture | Three async Code donor controls installed plain Code under strict warnings | Native69f9 three preparation failures before subject; original93 actual84P9F/CLEAN | Function Code flavour was not checked before substitution | Match actual coroutine/plain Code and keep closure proof/Werror; HOST real setter success plus wrong-flavour mutant rejection, native failed3 pending | ROOT_ACTUAL_NATIVE93_RESULT.json; ROOT_DEFAULT4_DIAG_PROOF.json |\n'
rows += '| 2026-11-10 | Codex/Root | Cancelled original service start failed actual retirement before the expected grouped result | Native default positive failed CancelledError at reap832; physical paper-close vs unrelated-channel state not yet in raw | Assuming grouped teardown without original failed-frame state | Keep expected failure and original exception; add failure-only finite retained-Task/release snapshot before any product repair | Same93 actualreceipt; test_default_paper_bootstrap retirement observation |\n'
ls = ls.replace(anchor, anchor + rows, 1)
hf = W / 'docs/HANDOFF.md'
hf_before = hf.read_bytes()
s = hf_before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Rootdefault4 TESTONLY successor frozennext from69f9, ALLproduct/config unchanged. Threeactual async-donor preparation failures fixed by matching originalcoroutine/plainCode beforeassignment (oldclosure guard/Werror held); actual HOSTCP14.6 two correctsetters+two wrongflavour-mutant warningrejections, no test/Linux import/nativecredit. Genuinecancelled-start positive STILLexpectedfailure until actualretirement facts: originalGrouporacle remains, escapingfailure now emits bounded4Taskstates+6physical-releasebools and preservesoriginalexception chain; no swallowedCancel/product _reap change. Allotheroriginalfuncs/coldpayloads exact, new helper readonlyfailureonly. Ruff/format/strictMypy1GREEN; failed4 nativeUNRUN onchangedsource, old11/whole84 held. Rootnext changed4 ONLY tojoin actualclose/startup/reaping states before productlease. UIDannotation16/sourcecacb pendingSAMEreview, E11fixture2+clockpoint1 diagnostic separate. Full5/6OPEN.\n'
now = '## Now (current entries only)\n'
assert s.count(now) == 1
s = s.replace(now, now + '\n' + entry, 1)
assert agents.read_bytes() == agents_before and ledger.read_bytes() == ledger_before and hf.read_bytes() == hf_before
agents.write_bytes(agents_before + rule.encode('utf-8'))
ledger.write_text(ls, encoding='utf-8', newline='\n')
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', path, 'AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md'], ['commit', '-m', 'Match async donor Code and observe the original failed PAPER retirement'], ['push', 'origin', 'HEAD']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
packet = {'grade': 'FROZEN_TEST_ONLY_DEFAULT4_FIXTURE_AND_CAUSAL_NOTE_NOT_PHASE_ACCEPTANCE', 'head': head, 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'base': base, 'worktree': str(W), 'source_product_config_exact_base': True, 'test_sha256': hashlib.sha256(test).hexdigest(), 'proof_sha256': hashlib.sha256(proof_path.read_bytes()).hexdigest(), 'selectors': selectors, 'cases': 4, 'static': 'Ruff/format/strictMypy1 GREEN exacttestbytes', 'remaining': 'Actual failed3 Code controls and changed cancellation metadata case nativeUNRUN, no _reap productfix/readiness.'}
target = O / 'ROOT_DEFAULT4_DIAG_FROZEN.json'
assert not target.exists()
target.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8', newline='\n')
(O / 'ROOT_DEFAULT4_DIAG.patch').write_bytes(git('diff', base, head, '--', path))
print('DEFAULT4_DIAG_FROZEN', head, hashlib.sha256(target.read_bytes()).hexdigest())
