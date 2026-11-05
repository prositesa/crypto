"""Read-only git-object AST inventory; no imports/collection/test execution."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
commit = subprocess.check_output(['git','rev-parse','ba6d53adf'],cwd=root).decode().strip()
whole = {
 'tests/unit/service/test_admin_reads.py':'Orders closure: ordering/limits/row integrity/projection/timeout and no effects.',
 'tests/unit/service/test_admin_fills.py':'Fills closure: native scoped key/order/money unknowns/tamper/projection/no effects.',
 'tests/unit/service/test_admin_journal.py':'Journal closure: full real chain, metadata, corruption/bounds/framecap/no effects.',
 'tests/unit/service/test_admin_composition.py':'Actual deferred compose_admin -> real production runtime/store -> server lifetime/factory binding.',
 'tests/unit/store/test_execution_runtime.py':'Changed C constructor/close reached by real runtime; startup failure cleanup, native owner, same-file reopen/locks/close lifecycle.',
 'tests/unit/store/test_reader.py':'Changed A ReaderConnection defaults/query-only/authorizer/WAL/snapshot/untouched-file contracts.',
 'tests/unit/store/test_e4_audit.py':'Changed B default verify behavior and full existing hash/anchor/failure cleanup contracts.'
}
selected = {'tests/unit/store/test_e4_repositories.py': ['test_one_thread_owns_every_operation','test_read_only_repository_uses_real_query_only_handle','test_closed_writer_refuses_queued_work']}
matrix = []
debts = []
reserved = []
for rel in [*whole,*selected]:
    raw = subprocess.check_output(['git','show',commit+':'+rel],cwd=root)
    tree = ast.parse(raw.decode('utf-8'))
    funcs = [n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')]
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
            if n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str):
                assert 'request' not in [s.strip() for s in n.args[0].value.split(',')]
                reserved.append({'file':rel,'line':n.lineno,'names':n.args[0].value})
    if rel in selected:
        assert set(selected[rel]) <= {n.name for n in funcs}
    rows = []
    for n in funcs:
        if rel in selected and n.name not in selected[rel]:
            continue
        count = 1
        known = True
        for d in n.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                if isinstance(d.args[1],(ast.List,ast.Tuple)):
                    count *= len(d.args[1].elts)
                else:
                    known = False
        rows.append({'selector':rel+'::'+n.name,'literal_cases':count if known else None,'function_ast_sha256':hashlib.sha256(ast.dump(n,include_attributes=False).encode()).hexdigest()})
        for call in ast.walk(n):
            if isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=='AdminReadRepository' and not any(k.arg=='timeout_ms' for k in call.keywords):
                debts.append({'selector':rel+'::'+n.name,'line':call.lineno,'kind':'DIRECT_REPOSITORY_MISSING_MANDATORY_REGISTERED_BUDGET','disposition':'Do not add default6000 or change production API to preserve obsolete fixture. After actual failure only, Root may lease fixture to pass its existing explicit service budget into real repository; retain original refusal/data/no-write assertions.'})
    matrix.append({'file':rel,'sha256':hashlib.sha256(raw).hexdigest(),'reason':whole.get(rel,'Writer default thread ownership/query-only/closed-refusal regressions affected by C constructor and close, without unrelated financial replay.'),'run_selector':rel if rel in whole else None,'functions':rows})
for rel,name in [('tests/unit/service/test_admin_reads.py','test_read_wait_budget_and_cancellation_do_not_turn_late_reads_into_writes'),('tests/unit/service/test_admin_fills.py','test_fill_timeout_and_cancellation_leave_single_writer_read_without_effect')]:
    debts.append({'selector':rel+'::'+name,'kind':'OLD_BLOCKED_WRITER_IMPLIES_READ_BLOCKS_ASSUMPTION','disposition':'Actual writer can now be blocked while independent reader succeeds: old pending/timeout oracle may legitimately fail. Preserve failure before any change. A future Root lease should gate actual reader SQL and retain timeout/cancel/zero-write oracles, real SQLite results, safe finally release and reaping. No tiny writer preflight hop to satisfy old implementation assumption.'})
packet = {'status':'READONLY_AST_READY_NATIVE_UNRUN_NO_EDITS','commit':commit,'matrix':matrix,'reserved_request_preflight':'PASS_literal_names_only_dynamic_pytest_collection_not_run','parametrize_inventory':reserved,'fixture_debt':debts,'new_scope_already_active':'Root actual D10 ARM92652/x8620099; do not duplicate those runs. Existing producer focused proof remains source-bound and reusable; old regression selection is newly affected input qualification, not whole gate.', 'selectors':[p for p in whole]+[p+'::'+n for p,ns in selected.items() for n in ns], 'baseline_authority':'Root retained actual old-D+ABC baseline d6748/native1FAIL eebeb605 DB_WRITE_FAILED at real journal500, archive2052/e523/sourceheld/cleanuptrue. This is genuine causality, not missing API. Helpers gate actual delegated SQL and use fresh real DB; fixture data is synthetic and no favourable result is supplied.', 'governance':'No fixture modifications authorized by this report. Root precise edit lease AFTER observed concrete failure; all original payload/assertions preserved or explicit justified oracle disposition, no timeout expansion/default6000/assertion drop. Full authoritative47k gates and integrated ALL-source batch review remain required; these selectors do not close phase.'}
(out/'OLD_AFFECTED_SCOPE.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
(out/'old-regression-selectors.txt').write_text('\n'.join(packet['selectors'])+'\n',encoding='utf-8')
print(json.dumps({'commit':commit,'files':len(matrix),'selectors':len(packet['selectors']),'literal_cases_known':sum(r['literal_cases'] or 0 for m in matrix for r in m['functions']),'dynamic_case_counts':[r['selector'] for m in matrix for r in m['functions'] if r['literal_cases'] is None],'debt_entries':len(debts),'report_sha256':hashlib.sha256((out/'OLD_AFFECTED_SCOPE.json').read_bytes()).hexdigest()}))
