import ast
import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
PRIOR = 'b42ebbe37eb59db7c8a7c9468a4161bbe1b7366b'
path = Q / 'SOURCE_PROOF_E11.json'
before = path.read_bytes()
assert hashlib.sha256(before).hexdigest() == '07b31a1e350887b288833ab155b4a89bee1989b2ec0aa3e74496e77183188526'
(Q / 'SOURCE_PROOF_B42_BEFORE_FINAL_SQL_ROLES.json').write_bytes(before)
previous = json.loads(before)
def old(name): return subprocess.check_output(['git', 'show', PRIOR + ':' + name], cwd=W)
def nodes(module):
    result = {}
    def visit(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                result[prefix + node.name] = node
                visit(node.body, prefix + node.name + '.')
    visit(module.body)
    return result
def dump(node): return ast.dump(node, include_attributes=False)
src = 'src/trader/store/connection.py'
left = nodes(ast.parse(old(src).decode('utf-8')))
right = nodes(ast.parse((W / src).read_text(encoding='utf-8')))
changed = []
for name, node in left.items():
    if isinstance(node, ast.ClassDef): continue
    if dump(node) != dump(right[name]):
        assert name == 'WriterConnection._health_connection', name
        changed.append(name)
test = 'tests/unit/store/test_native_store_health.py'
old_cases = nodes(ast.parse(old(test).decode('utf-8')))
new_cases = nodes(ast.parse((W / test).read_text(encoding='utf-8')))
assert all(dump(node) == dump(new_cases[name]) for name, node in old_cases.items())
assert new_cases.keys() - old_cases.keys() == {'test_native_sql_alias_must_match_its_defining_role_before_lookup_or_effect'}
subprocess.run(['C:/Python314/python.exe', '-I', '-X', 'utf8', str(Q / 'prove_health_source_e11.py')], cwd=W, check=True)
current = json.loads(path.read_text(encoding='utf-8'))
assert current['new_native_cases'] == 37
for key in ('review_findings_before_native', 'current_finite_guard_inventory', 'new_controls_since22', 'actual_rollback_IO_failure', 'old22_function_helper_nodes_inverse', 'prior_source_gates', 'role_identity_addendum'):
    current[key] = previous[key]
current['final_role_inventory'] = {
    'grade': 'FINITE_NEW_HEALTH_CALLS_ONLY_NO_UNRELATED_STORE_SCANS',
    'closed_connection_roles': ['actual query', 'actual execute', 'connection snapshot', 'S1 quick_check', 'fixed audit INSERT', 'health receiver', 'native error observer', 'chain failure observer'],
    'value_chain': ['actual Store snapshot', 'actual Writer snapshot', 'actual Connection snapshot', 'actual reader Store binding'],
    'existing_I_O_Code_globals_context': 'The same finite12 defining functions; actual transaction wrapper/original generator/closure captured; no dynamic registration, supplied healthy fields or value-cache authority',
    'actual_SQL_effect': 'Defining-role exact alias identity before original query/execute; same original SQL/params/COMMIT/rollback and financial algorithms',
    'new_controls': '2 actual query/execute alias donor0/current health unknown/operation refused/new startup refused/original restoration+census',
    'prior_source': PRIOR,
    'prior_PG': 'GREEN171/CLEAN_SOURCE_ONLY_TERMINAL_BEFORE_FINAL_ROLE_EDITS',
    'delta': 'Only existing new health_receiver predicate2role entries +2defining EOF metadata tuples; all prior35 testcase/helper AST exact',
}
current['checks']['ruff10'] = 'CURRENT_AFFECTED2_GREEN_PLUS8_QUALIFIED_UNCHANGED_B42'
current['checks']['format10'] = 'CURRENT_AFFECTED2_GREEN_PLUS8_QUALIFIED_UNCHANGED_B42'
current['checks']['mypy10'] = 'CURRENT_AFFECTED2_GREEN_PLUS8_QUALIFIED_UNCHANGED_B42'
for name, record in previous['modules'].items():
    if name != src:
        assert hashlib.sha256((W / name).read_bytes()).hexdigest() == record['after_sha256']
for name, digest in previous['new_tests'].items():
    if name != test:
        assert hashlib.sha256((W / name).read_bytes()).hexdigest() == digest
current['preparation_failures'].append('Completed finite new closed-call inventory with actual query/execute alias roles under Root release; B42 PG terminalGREEN/CLEAN retained before edits, currentaffected2 staticsGREEN/other8 unchanged. No native RED or extra framework.')
path.write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(path.read_bytes()).hexdigest()
(Q / 'FINAL_SQL_ROLE_INVERSE_E11.json').write_text(json.dumps({'prior': PRIOR, 'source_proof_sha256': sha, 'only_changed_prior_method': changed, 'prior35testcase_and_helper_AST': 'EXACT', 'other8qualifiedinputs': 'BYTEEXACT_B42', 'currentaffected2_Ruff_format_mypy': 'GREEN', 'new37': 'ALL_UNRUN'}, indent=2) + '\n', encoding='utf-8')
hf = W / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8')
old_now = next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT STORE_HEALTH '))
now = (
    'E11 / e11_takeover / win-naji CURRENT STORE_HEALTH FINAL_FINITE_REMEDY_SOURCE_FROZEN_STATIC_GREEN_NATIVE37_UNRUN. '
    f'Source proof {sha}; exact7leasedfiles +old1postclockassert cofactor +NEW2whole modules37nativecases UNRUN. '
    'Root922 ONE source reviewOPEN2 retained: observe original BEGIN/ROLLBACK errors before inner consumption and close new function defining Code/globals. '
    'Remedies retain original SQL/order/error propagation/physical outcome truth; exact original fixed audit SQL/20params/whole append_pending/shared verifier query-callback-hash-scan-anchor inverse; whole922 transaction inverse except2error wrappers exact. '
    'Finite origin inventory now complete: actual query/execute/connection snapshot/quick/fixed append/receiver/error/chain exact defining roles, 3snapshot seams/private binding before trusted calls, actual transaction wrapper+generator+closure and same12defining Code/globals references. '
    'No generic registry/framework or old-algorithm scan/value cache/newpermission. No caller healthyflag/pending/rollback/prefix/failurecount healthy; corruption/chain recovery only real close/reopen+S1+verify+committed startup grade. '
    'Currentaffected2 Ruff/format/strictmypy GREEN, other8 qualified byteexact B42; all2527 other original files exact including Risk.inputs/Engine/READ/UID/JOURNAL/finance/clock. '
    'Actual no-store/closed getter0, same-owner Code/alias donor0/restoration/census controls, real30s BEGIN_BUSY consumed-before-owner-return observer authored; all37UNRUN, realROLLBACK I/O unmeasured/no claim. '
    'Prior609/922/49F/B42 PG GREEN171/CLEAN preserved SOURCE_ONLY, 922 sourceOPEN2 not nativeRED; next currentPG +SAME Root integrated closure +Root originalS1 witness1 then currenthealth37+affectedold1/appropriateaffectedgates. '
    'Separate original2f7332aa product0d6 is frozen/currentPGGREEN/Rootnative1UNRUN, NEVERMERGE; PASS there means original defect only. READ7 actualPASS separatelyretained. '
    'Short metadata-only same actual Store/Clock/Core/openedPaper, no CoreSQL/Writerwait/pool/probe; AI HO9/malformed unknown and fullPAPER/default/approvedENTRY/5/6/merge/deploy remainOPEN. Normal sync46192LOCK_HELD/no override; no authornative/old20-44-104replay.'
)
assert text.count(old_now) == 1
text = text.replace(old_now, now, 1)
old_row = next(line for line in text.splitlines() if line.startswith('| P5 native Store integrity and audit operating facts |'))
row = '| P5 native Store integrity and audit operating facts | E11 source / Root review+native / win-naji | FINAL_FINITE_REMEDY_SOURCE_FROZEN ' + sha[:8] + '; native37+old1 UNRUN, current2 staticsGREEN/other8 qualified exactB42. Source922 OPEN2 preserved/remedied with exact original transaction/verifier/append/SQL/params invariants and finite role/Code/globals producer/observer guards. CurrentPG/SAME Root review/original1 then correctednative/gates next. No default/ENTRY/deploy/5/6 acceptance. |'
assert text.count(old_row) == 1
text = text.replace(old_row, row, 1)
summary_old = next(line for line in text.splitlines() if line.startswith('- أصلحت ملاحظتي مراجعة مصدر صحة التخزين'))
summary = '- أُغلقت ثغرتا المصدر في دفعة صحة التخزين مع حصر الدوال والمراجع الأصلية، وفحوص التنسيق والأنواع ناجحة. سبعة وثلاثون ضابطًا فعليًا جاهزة ولم تُنفذ بعد، وشاهد العيب الأصلي يُفحص أولًا. ضوابط القراءة السبعة ناجحة على الراوتر؛ الإعداد الافتراضي وصلاحية الأوامر وإغلاق المرحلتين الكامل باقيان.'
text = text.replace(summary_old, summary, 1)
assert hf.read_bytes() == raw
hf.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'source_proof_sha256': sha, 'native37': 'ALL_UNRUN', 'only_prior_method': changed, 'prior35tests': 'AST_EXACT'}))
