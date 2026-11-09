import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
PRIOR = '49f5ca9a4855f7e09be566d051365ac10be16d47'
p = Q / 'SOURCE_PROOF_E11.json'
old_proof = p.read_bytes()
assert hashlib.sha256(old_proof).hexdigest() == '7dc63843b9bf452f653f7106194098152b43d589d81d3a929ecb676e70467a88'
(Q / 'SOURCE_PROOF_49F_BEFORE_ROLE_IDENTITY.json').write_bytes(old_proof)
previous = json.loads(old_proof)
def old(name): return subprocess.check_output(['git', 'show', PRIOR + ':' + name], cwd=W)
def dump(node): return ast.dump(node, include_attributes=False)
def named(tree):
    result = {}
    def visit(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                result[prefix + node.name] = node
                visit(node.body, prefix + node.name + '.')
    visit(tree.body)
    return result
allowed = {
    'src/trader/store/connection.py': {'WriterConnection._health_snapshot', 'WriterConnection._quick_check', 'WriterConnection._append_audit', 'WriterConnection._health_connection'},
    'src/trader/store/writer_thread.py': {'WriterThread._open', 'WriterThread._work', 'WriterThread.health_snapshot'},
    'src/trader/store/audit_db.py': {'AuditLog.append_pending', 'AuditLog._verify_after'},
    'tests/unit/service/test_native_store_operating.py': {'test_actual_collector_refuses_changed_snapshot_code_before_calling_a_donor'},
}
delta = {}
for name, permitted in allowed.items():
    before = named(ast.parse(old(name).decode('utf-8')))
    after = named(ast.parse((W / name).read_text(encoding='utf-8')))
    changed = []
    for key, node in before.items():
        if isinstance(node, ast.ClassDef): continue
        assert key in after
        if dump(node) != dump(after[key]):
            assert key in permitted, (name, key)
            changed.append(key)
    delta[name] = changed
assert (W / 'tests/unit/store/test_native_store_health.py').read_bytes() == old('tests/unit/store/test_native_store_health.py')
assert (W / 'src/trader/store/runtime.py').read_bytes() == old('src/trader/store/runtime.py')
assert (W / 'src/trader/sys/service/operating_reader.py').read_bytes() == old('src/trader/sys/service/operating_reader.py')
subprocess.run(['C:/Python314/python.exe', '-I', '-X', 'utf8', str(Q / 'prove_health_source_e11.py')], cwd=W, check=True)
current = json.loads(p.read_text(encoding='utf-8'))
assert current['new_native_cases'] == 35
for key in ('review_findings_before_native', 'current_finite_guard_inventory', 'new_controls_since22', 'actual_rollback_IO_failure', 'old22_function_helper_nodes_inverse', 'prior_source_gates'):
    current[key] = previous[key]
current['checks']['ruff10'] = 'CURRENT_AFFECTED4_GREEN_PLUS6_BYTEEXACT49F_QUALIFIED_CURRENT7_PRIOR'
current['checks']['format10'] = 'CURRENT_AFFECTED4_GREEN_PLUS6_BYTEEXACT49F_QUALIFIED_CURRENT7_PRIOR'
current['checks']['mypy10'] = 'CURRENT_AFFECTED4_GREEN_PLUS6_BYTEEXACT49F_QUALIFIED_CURRENT7_PRIOR'
for name, detail in previous['modules'].items():
    if name not in allowed:
        assert hashlib.sha256((W / name).read_bytes()).hexdigest() == detail['after_sha256']
current['role_identity_addendum'] = {
    'prior': PRIOR,
    'cause': 'Defining tuple retained the original function Code but a consumer alias could be a different replacement function if export changed before consumer import. Exact semantic role must match defining original, not just check unrelated original records.',
    'remedy': 'Six finite defining completion role tuples, direct alias-is-original checks at snapshot/startup/fixed append/receiver/error/chain trusted call sites; existing IO Code/globals checks retained. No registry/registration policy or new value cache.',
    'delta_original_nodes': delta,
    'new_case': 'Actual collector current Connection snapshot consumer alias replaced with donor function (same original Store/Clock); guard+constructor refuse/getter0, healthy restoration/census retained',
    'all_DB_test_bytes_and_other_snapshot_sources': 'EXACT49F',
    'prior_gate': '49F CURRENT PG GREEN171/CLEAN terminal before role-identity edits, retained superseded source-only',
    'native': 'ALL35+OLD1_UNRUN_NO_49F_DISPATCH',
}
current['preparation_failures'].append('Post49 source self-preflight added exact defining role identity for imported aliases; four current affected files Ruff/format/strictmypy GREEN, correcting one test private-import export typing assertion before native. No runtime RED invented.')
p.write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(p.read_bytes()).hexdigest()
(Q / 'ROLE_IDENTITY_DELTA_PROOF_E11.json').write_text(json.dumps({'prior': PRIOR, 'source_proof_sha256': sha, 'changed_original_nodes_only': delta, 'original_DB_tests_snapshot_Runtime_OperatingReader_BYTEEXACT49F': True, 'new_cases': 35, 'native': 'ALL_UNRUN'}, indent=2) + '\n', encoding='utf-8')
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
old_now = next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT STORE_HEALTH '))
now = old_now.replace('NATIVE34_UNRUN', 'NATIVE35_UNRUN').replace('7dc63843b9bf452f653f7106194098152b43d589d81d3a929ecb676e70467a88', sha).replace('New34 genuine', 'New35 genuine').replace('Native34+', 'Native35+')
now += ' SAME origin addendum after49F actualPGGREEN171/CLEAN: consumer aliases now match exact finite defining role tuples before each trusted call, not just unchanged Code records for another function. New1 actual Connection consumer-alias donor0/constructor-refusal/restored control, DBtest bytes and other snapshot source bodies exact49F. Currentaffected4 Ruff/format/strictmypy GREEN +other6 qualified unchanged; prior49F static-only/no native. CurrentPG/SAME Root review then original1/health35+old1 next, no authornative.'
assert text.count(old_now) == 1
text = text.replace(old_now, now, 1)
old_row = next(line for line in text.splitlines() if line.startswith('| P5 native Store integrity and audit operating facts |'))
row = old_row.replace('7dc63843', sha[:8]).replace('native34+', 'native35+').replace('current7 staticsGREEN/other3 exact922', 'current4 staticsGREEN/other6 qualified49F').replace('finite defining Code/globals', 'finite defining role/Code/globals')
assert text.count(old_row) == 1
text = text.replace(old_row, row, 1)
text = text.replace('أربعة وثلاثون ضابطًا فعليًا لم تُنفذ', 'خمسة وثلاثون ضابطًا فعليًا لم تُنفذ', 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'source_proof_sha256': sha, 'native35': 'UNRUN', 'role_identity_delta': delta}))
