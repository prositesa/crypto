import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
OLD = '922ebbc315f8f5276f469561a50b365ca830747e'
proof_path = Q / 'SOURCE_PROOF_E11.json'
before = proof_path.read_bytes()
assert hashlib.sha256(before).hexdigest() == '448abda4a48a39069de003732b68b5a997782f5eee3f834df9e0e7fd31708296'
(Q / 'SOURCE_PROOF_922_REVIEW_OPEN2.json').write_bytes(before)
def old(name): return subprocess.check_output(['git', 'show', OLD + ':' + name], cwd=W)
def dump(node): return ast.dump(node, include_attributes=False)
def nodes(module):
    result = {}
    def visit(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                result[name] = node
                visit(node.body, name + '.')
    visit(module.body)
    return result

# Both original native statement errors are now observed in their own failure
# branch; removing only those wrappers restores the reviewed922 whole method.
path = 'src/trader/store/connection.py'
left = nodes(ast.parse(old(path).decode('utf-8')))['WriterConnection.transaction']
current = nodes(ast.parse((W / path).read_text(encoding='utf-8')))['WriterConnection.transaction']
inverse = copy.deepcopy(current)
begin = next((i, node) for i, node in enumerate(inverse.body) if isinstance(node, ast.Try) and 'BEGIN IMMEDIATE' in ast.unparse(node))
assert len(begin[1].body) == 1
inverse.body[begin[0]:begin[0] + 1] = begin[1].body
main = next(node for node in inverse.body if isinstance(node, ast.Try))
handler = main.handlers[0]
rollback = next((i, node) for i, node in enumerate(handler.body) if isinstance(node, ast.Try) and 'ROLLBACK' in ast.unparse(node))
assert len(rollback[1].body) == 1
handler.body[rollback[0]:rollback[0] + 1] = rollback[1].body
assert dump(inverse) == dump(left)

old_test_nodes = {}
for name in ('tests/unit/store/test_native_store_health.py', 'tests/unit/service/test_native_store_operating.py'):
    original = nodes(ast.parse(old(name).decode('utf-8')))
    after = nodes(ast.parse((W / name).read_text(encoding='utf-8')))
    for key, value in original.items():
        assert dump(value) == dump(after[key]), (name, key)
    old_test_nodes[name] = sorted(original)

subprocess.run(['C:/Python314/python.exe', '-I', '-X', 'utf8', str(Q / 'prove_health_source_e11.py')], cwd=W, check=True)
proof = json.loads(proof_path.read_text(encoding='utf-8'))
assert proof['new_native_cases'] == 34
prior = json.loads(before)
unchanged3 = ('src/trader/sys/service/execution_bootstrap.py', 'src/trader/sys/service/runtime_inputs.py', 'tests/unit/service/test_native_operating_composition.py')
for name in unchanged3:
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == prior['modules'][name]['after_sha256']
proof['checks']['ruff10'] = 'CURRENT_AFFECTED7_GREEN_PLUS3_BYTEEXACT922'
proof['checks']['format10'] = 'CURRENT_AFFECTED7_GREEN_PLUS3_BYTEEXACT922'
proof['checks']['mypy10'] = 'CURRENT_AFFECTED7_GREEN_PLUS3_BYTEEXACT922'
proof['review_findings_before_native'] = {
    'source': OLD,
    'OPEN1': 'Original native BEGIN/ROLLBACK errors outside handler could be consumed before Writer owner saw them; original statement/error-only wrappers now observe first. Whole transaction inverse EXACT922 after removing only2 wrappers.',
    'OPEN2': 'Original function address alone accepted replaced Code in new snapshot/producer/observer chain. Defining Code/globals checked before every affected trusted call; actual contextmanager generator/closure retained. No broad metadata framework/registration.',
    'baseline': 'No native RED invented for either finding; Root integrated source review remaining pending on remedy.',
}
proof['current_finite_guard_inventory'] = {
    'snapshots': ['ExecutionStoreRuntime.health_snapshot', 'WriterThread.health_snapshot', 'WriterConnection._health_snapshot'],
    'binding': 'NativeOperatingReader._store_health before constructor and actual operating call; prior Reader class/Code per-use guard retained',
    'connection_defining_completion': ['_connection', 'query', 'execute', 'executemany', 'transaction wrapper', 'transaction actual generator', '_health_connection', '_health_snapshot', '_quick_check', '_append_audit', '_health_error', '_audit_chain_failed'],
    'startup': 'Actual original Writer._open authenticates finite Code/globals before original quick_check',
    'work': 'Actual original Writer._work authenticates before affected transaction/receiver lookup; original FULL and callback algorithm retained',
    'audit': 'Actual pending fixed INSERT and shared verifier authenticate affected finite Code before producer/observer; row/body/hash values never cached',
}
proof['new_controls_since22'] = ['4actual collector snapshot/binding same-function Code donor0 + constructor refusal + healthy restoration', '7actual original producer/error/chain/receiver/transaction wrapper+generator Code donor0/restored and actual startup guard for quick_check', 'Actual foreign SQLite write lock yields real BEGIN SQLITE_BUSY at unchanged functional30s; fixed local Code observer witnesses original error BEFORE inner caller consumes it. No fake exception/authorizer change; original monitoring tool retired.']
proof['actual_rollback_IO_failure'] = 'UNRUN_NO_GENUINE_BOUNDED_FIXTURE_CLAIMED; Source boundary inverse and original SQL/error precedence qualified only'
proof['old22_function_helper_nodes_inverse'] = old_test_nodes
proof['prior_source_gates'] = ['609 staticGREEN171/CLEAN retained SOURCE_ONLY', '922 staticGREEN171/CLEAN retained SOURCE_ONLY/source reviewOPEN2, no native acceptance']
proof['preparation_failures'].extend(['Root source reviewOPEN1/2 corrected before native; no native RED invented', 'Mypy constructor function-reference local names reused incompatible signatures; renamed binding locals, currentaffected7GREEN', 'One formatted import patch context mismatch stopped only that patch; reread and applied exact intended hook, no readiness fallthrough'])
proof_path.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(proof_path.read_bytes()).hexdigest()
detail = {'grade': 'SOURCE_ONLY_REMEDY_INVERSE_AND_STATIC_NATIVE34_UNRUN', 'prior': OLD, 'source_proof_sha256': sha, 'original_BEGIN_and_ROLLBACK_SQL_order_propagation_after_removing2observer_wrappers': 'EXACT_WHOLE_TRANSACTION_922', 'all_prior22_test_helpers_and_functions_AST': 'EXACT', 'unchanged3_inputs': list(unchanged3), 'affected7_Ruff_format_mypy': 'GREEN', 'native34': 'UNRUN', 'Root_same_batch_review': 'PENDING'}
(Q / 'OPEN2_REMEDY_INVERSE_E11.json').write_text(json.dumps(detail, indent=2) + '\n', encoding='utf-8')
hf = W / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8')
old_now = next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT STORE_HEALTH '))
now = old_now.replace('NATIVE22_UNRUN', 'NATIVE34_UNRUN').replace('448abda4a48a39069de003732b68b5a997782f5eee3f834df9e0e7fd31708296', sha).replace('New22 genuine controls', 'New34 genuine controls')
now += ' RootONE source review922 OPEN2 preserved BEFOREnative: BEGIN/ROLLBACK observer placement and changed original function Code chain; both now remedied under exact lease. Whole original transaction inverse to922 except2native-error wrappers EXACT; no SQL/order/propagation/timeout or generic caller-error inference change. Finite defining Code/globals guards cover3snapshot seams/private binding plus original fixed SQL producers/error/chain observers/actual transaction wrapper+generator+closure before trusted calls. New12genuine controls since22, allprior22 nodes exact; currentaffected7 Ruff/format/mypy GREEN +other3 byteexact922. Native34+old1 UNRUN, original1 witness2f7 separately frozen/currentPGGREEN; actual rollback I/O not measured. Next currentPG/SAMEbatchreview closure/Rootoriginal1 then correctedhealth scope; no authornative.'
assert text.count(old_now) == 1
text = text.replace(old_now, now, 1)
old_row = next(line for line in text.splitlines() if line.startswith('| P5 native Store integrity and audit operating facts |'))
row = old_row.replace('448abda4', sha[:8]).replace('NEW22native', 'NEW34native').replace('Prior8 unchanged+current2 Ruff/format/strict mypy GREEN', 'Current7 Ruff/format/strict mypy GREEN+other3 exact922')
row = row.replace('Current PG/ONEreview/Root native next', '922 reviewOPEN2 retained/remedied, currentPG/SAMEreview/Rootnative next')
assert text.count(old_row) == 1
text = text.replace(old_row, row, 1)
text = text.replace('اثنان وعشرون ضابطًا فعليًا جاهزة', 'أربعة وثلاثون ضابطًا فعليًا جاهزة', 1)
assert hf.read_bytes() == raw
hf.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'source_proof_sha256': sha, 'new34': 'UNRUN', 'prior22_AST': 'EXACT', 'transaction_inverse': 'EXACT922_EXCEPT2OBSERVATION_WRAPPERS'}))
