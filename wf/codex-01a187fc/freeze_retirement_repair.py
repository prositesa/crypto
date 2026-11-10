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
base = 'dcacaa67596290319002348604fec75e22b4c4ef'
src_path = 'src/trader/sys/service/execution_bootstrap.py'
test_path = 'tests/unit/service/test_default_paper_bootstrap.py'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)

src, test = (W / src_path).read_bytes(), (W / test_path).read_bytes()
old = ast.parse(git('show', base + ':' + src_path).decode('utf-8'))
new = ast.parse(src.decode('utf-8'))
old_class = next(n for n in old.body if isinstance(n, ast.ClassDef) and n.name == 'ProductionExecutionBootstrap')
new_class = next(n for n in new.body if isinstance(n, ast.ClassDef) and n.name == old_class.name)
old_methods = {n.name: n for n in old_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_methods = {n.name: n for n in new_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert old_methods.keys() == new_methods.keys()
changed = {name for name in old_methods if ast.dump(old_methods[name], include_attributes=False) != ast.dump(new_methods[name], include_attributes=False)}
assert changed == {'_retire_paper', '_reap'}
retire = copy.deepcopy(new_methods['_retire_paper'])
assert isinstance(retire.body[0], ast.AnnAssign) and isinstance(retire.body[0].target, ast.Name) and retire.body[0].target.id == 'cancelled_start'
retire.body.pop(0)
assert isinstance(retire.body[-1], ast.Return) and isinstance(retire.body[-1].value, ast.Name) and retire.body[-1].value.id == 'cancelled_start'
retire.body.pop()
retire.returns = copy.deepcopy(old_methods['_retire_paper'].returns)
for node in ast.walk(retire):
    if isinstance(node, ast.Try):
        node.handlers = [handler for handler in node.handlers if not (isinstance(handler.type, ast.Attribute) and handler.type.attr == 'CancelledError')]
assert ast.dump(retire, include_attributes=False) == ast.dump(old_methods['_retire_paper'], include_attributes=False)
reap = copy.deepcopy(new_methods['_reap'])
assert isinstance(reap.body[2], ast.Assign) and isinstance(reap.body[2].value, ast.Await)
assert isinstance(reap.body[3], ast.Expr) and isinstance(reap.body[3].value, ast.Call) and isinstance(reap.body[3].value.func, ast.Attribute) and reap.body[3].value.func.attr == 'extend'
reap.body[2] = ast.Expr(value=reap.body[2].value)
reap.body.pop(3)
assert ast.dump(reap, include_attributes=False) == ast.dump(old_methods['_reap'], include_attributes=False)
restored = copy.deepcopy(new)
restored_class = next(n for n in restored.body if isinstance(n, ast.ClassDef) and n.name == old_class.name)
restored_class.body = [copy.deepcopy(old_methods[n.name]) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in changed else n for n in restored_class.body]
assert ast.dump(restored, include_attributes=False) == ast.dump(old, include_attributes=False)
test_tree = ast.parse(test.decode('utf-8'))
test_old = ast.parse(git('show', base + ':' + test_path).decode('utf-8'))
before_funcs = {n.name: n for n in test_old.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
after_funcs = {n.name: n for n in test_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
positive = 'test_actual_default_runtime_reaches_one_original_paper_constructor_without_live_root'
assert set(after_funcs) - set(before_funcs) == {'_cancel_reaper_after_original_close', '_retire_failed_test_graph', '_observe_original_runtime_exit'}
for name, node in before_funcs.items():
    if name != positive:
        assert ast.dump(node, include_attributes=False) == ast.dump(after_funcs[name], include_attributes=False), name
for node in ast.walk(test_tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
        assert 'request' not in {v.strip() for v in node.args[0].value.split(',')}
start = json.loads((O / 'ROOT_DEFAULT4_DIAG_START.json').read_text(encoding='utf-8'))
run = Path(start['worktree']) / '.cache/linux-gate' / start['label'] / 'run-0001'
receipts = R / '.cache/integration/receipts'
receipt = json.loads((receipts / (start['label'] + '.json')).read_text(encoding='utf-8'))
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and summary['router']['removed']
assert summary['steps']['pytest-A']['report']['outcomes'] == {'failed': 1, 'passed': 3}
line = next(line for line in summary['steps']['pytest-A']['report']['failures'][0]['lines'] if 'DEFAULT_PAPER_RETIREMENT_OBSERVATION ' in line)
actual = json.loads(line.split('DEFAULT_PAPER_RETIREMENT_OBSERVATION ', 1)[1])
assert actual['paper_close'] == actual['paper_public_read'] == 'SUCCEEDED'
assert actual['paper_startup'] == actual['reaping'] == 'CANCELLED'
assert actual['service_original'] and not actual['workers_retired']
for name, suffix in [('router-pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json'), ('router-result.json', '.native-result.json'), ('failures.json', '.failures.json'), ('observed-results.json', '.observed-results.json')]:
    data = (run / name).read_bytes()
    target = receipts / (start['label'] + suffix)
    if target.exists():
        assert target.read_bytes() == data
    else:
        target.write_bytes(data)
proof = {'base': base, 'changed_product_methods_only': sorted(changed), 'whole_module_AST_inverse_exact_after_declared_cancel_return_cofactor': True, 'original_close_publicread_join_and_all_other_method_bodies_order_exact': True, 'no_existing_product_move_split_rename_or_new_helper': True, 'old_test_functions_except_actualpositive_AST_exact': sorted(set(before_funcs) - {positive}), 'new_test_helpers': sorted(set(after_funcs) - set(before_funcs)), 'actual_af50_observation': actual, 'af50_actual': '3PASS1FAIL/CLEAN/removed;3Codecontrols retained, notrerun', 'existing_source_preflight': 'RECON_DEFAULT_RETIREMENT_PREFLIGHT9d8b4813', 'static': 'Ruff/check+format/strictMypy2 GREEN after no-waiver C901 and testcontext corrections', 'native': 'Actualrepairedpositive/newphysicalcancelnegative/affectedretainedobserver UNRUN'}
proof_path = O / 'ROOT_RETIREMENT_FIX_SOURCE_PROOF.json'
assert not proof_path.exists()
proof_path.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
agents = W / 'AGENTS.md'
agents_before = agents.read_bytes()
rule = '\nA retained startup Task cancellation may be remembered after its original Service.close and full public-read physical joins finish, so independent channels can retire; preserve that exact cancellation in the existing failure group. Never consume a cancellation request on the actual retained reaper: require original current reaping Task identity, zero cancelling count and a terminal canceled startup at the exact await boundary. Failed/pending close or unexpected public-read failures still stop before borrowed graph disposal. Negative controls cancel the genuine reaper once from its original close Task return; explicit test teardown never resets the canceled owner Task or claims disposal readiness.\n'
ledger = W / 'docs/spec/mistakes-ledger.md'
ledger_before = ledger.read_bytes()
ls = ledger_before.decode('utf-8').replace('\r\n', '\n')
anchor = '### Tests and gates\n\n| Date | Who | Mistake | Cost | Cause | Prevention now | Source |\n|---|---|---|---|---|---|---|\n'
assert ls.count(anchor) == 1
rows = '| 2026-11-10 | Codex/Root | Retained canceled startup was raised before independent metadata channels could retire although Service.close/publicread succeeded | Actualaf50:3PASS1FAIL/CLEAN; canceledreaper and read/stream/profile release=false measured | Treating known startup result as unfinished physical PAPER drain | Catch only terminal startup cancellation at its actual await after successful close, verify own reaper/no cancel request, complete original read join, preserve exacterror for finalgroup and retire otherchannels; real close-return reaper-cancel negative | ROOT_DEFAULT4_DIAG_START/actualraw; ROOT_RETIREMENT_FIX_SOURCE_PROOF.json |\n'
rows += '| 2026-11-10 | Codex/Root | First inline lifecycle guard exceeded C901 and expanded test exceeded statement limit; generic context union failed typing | Source/static preflight RED only, no native replay or acceptedsource | Guard placed too high and test branches inline; missing explicit shared context protocol | Keep new handling at existing startup await/private result in originalcallsite; no existing productfunction move/split/waiver; extract test-only witness/teardown, annotate standard AbstractContextManager | measured-retirement lease; current Ruff/Mypy2 |\n'
ls = ls.replace(anchor, anchor + rows, 1)
hf = W / 'docs/HANDOFF.md'
hf_before = hf.read_bytes()
s = hf_before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/UID/E11/RECON: MeasuredRootretirement repair frozen next on dcacaa annotationunion. Actualaf50 failed4 now3PASS1FAIL/CLEAN/removed andexact4Task/6release metadata saved; 3asyncCodecontrols fixedqualifiedboundedseparate, no repeat. ProductONLYtwoexistingprivatebodies: _retire_paper catchesactualterminalstartupCancel at originalawait AFTERservice.close, owncurrentreaper+cancelcount0 beforeconsuming, completesUNCHANGEDpublicread join/typedabsence, returns sameactualerror; _reap retains it inexistingfailures thenUNCHANGEDotherchannelorder/finalGroup. WholemoduleASTinverse exact, no productfuncmove/split/newhelper/flags/policychange. Existingpositive strengthened errorgroup+physicalretirement; NEWnegative cancelsgenuine retainedreaper ONEtime fromsameoriginalService.close Task PY_RETURN/call_soon, requiresfailure/channelsHTTPheld, actualmanualtestcleanupwithoutreset/no disposalReady. Allotheroldtestfuncs/coldstrings held; type/check/format2GREEN, firstC901/teststatement/contexttypingRED preserved/correctedwithoutwaiver. Focused3pending: changedpositive2cases +existingactualretainedobserver1, no87pastpassreplay. CurrentField47 sourcecacb reviewed/Domain16UNRUN andE11fixtures2+clock1 source581e waitingordinarycurrentintegration. No SourceREADY/default/trading/fullphase acceptance. STOP98 allClaudework nowRoot/UID/E11, no activeClaudeclaim.\n'
now = '## Now (current entries only)\n'
assert s.count(now) == 1
s = s.replace(now, now + '\n' + entry, 1)
assert agents.read_bytes() == agents_before and ledger.read_bytes() == ledger_before and hf.read_bytes() == hf_before
agents.write_bytes(agents_before + rule.encode('utf-8'))
ledger.write_text(ls, encoding='utf-8', newline='\n')
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', src_path, test_path, 'AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md'], ['commit', '-m', 'Retire independent channels after a physically closed canceled PAPER startup'], ['push', 'origin', 'HEAD']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
selectors = [test_path + '::' + positive, test_path + '::test_cancelled_public_observer_keeps_same_original_readiness_until_physical_retirement']
packet = {'status': 'FROZEN_MEASURED_RETIREMENT_SOURCE_ONLY_NATIVE3_UNRUN', 'head': head, 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'base': base, 'worktree': str(W), 'source_sha256': hashlib.sha256(src).hexdigest(), 'test_sha256': hashlib.sha256(test).hexdigest(), 'proof_sha256': hashlib.sha256(proof_path.read_bytes()).hexdigest(), 'selectors': selectors, 'cases': 3, 'holds': 'Nativeaf50 3Codepasses/old84 held, actualcancelresult and pendingrealnegative notREADY; allproductclock/math/permissions/otherinputs exactdcacaa'}
target = O / 'ROOT_RETIREMENT_FIX_FROZEN.json'
assert not target.exists()
target.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8', newline='\n')
(O / 'ROOT_RETIREMENT_FIX.patch').write_bytes(git('diff', base, head, '--', src_path, test_path))
print('MEASURED_RETIREMENT_SOURCE_FROZEN', head, hashlib.sha256(target.read_bytes()).hexdigest())
