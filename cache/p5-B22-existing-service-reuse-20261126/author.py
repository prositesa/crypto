from pathlib import Path
import ast
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='59d24ea4979f4a0fa790bce995a4c0d464bfd25f'
INCOMING='8fc49877567ebf9f05362be66a931586be0b91ba'
NAMES=[
 'src/trader/sys/service/selfcheck.py',
 'tests/unit/service/test_selfcheck.py',
 'tests/unit/service/test_admin_composition.py',
 'tests/unit/service/test_app.py',
 'tests/unit/service/test_production_execution_inputs.py',
 'tests/unit/service/test_operating_reader.py',
]
CHANGED={
 'src/trader/sys/service/selfcheck.py':{'check'},
 'tests/unit/service/test_selfcheck.py':set(),
 'tests/unit/service/test_admin_composition.py':{'test_release_schema_audit_failure_withdraws_the_actual_native_admin_lifetime','test_schema_metadata_keeps_financial_integrity_at_the_actual_order_read'},
 'tests/unit/service/test_app.py':{'test_native_default_public_reads_survive_missing_execution_without_effect_authority'},
 'tests/unit/service/test_production_execution_inputs.py':{'test_service_pending_observation_retains_same_startup_on_cancel_until_release'},
 'tests/unit/service/test_operating_reader.py':{'test_the_module_reaches_no_store_brain_vault_or_socket','test_operating_reader_reaches_no_brain_vault_or_socket'},
}
for name in NAMES:
    raw=subprocess.check_output(['git','show',BASE+':'+name],cwd=ROOT)
    incoming=subprocess.check_output(['git','show',INCOMING+':'+name],cwd=ROOT)
    a,b=ast.parse(raw),ast.parse(incoming)
    defs=lambda t:{n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    aa,bb=defs(a),defs(b)
    for key in set(aa)|set(bb):
        if key not in CHANGED[name]:
            assert key in aa and key in bb
            assert ast.dump(aa[key],include_attributes=False)==ast.dump(bb[key],include_attributes=False),(name,key)
    for directory,data in [('before',raw),('candidate',incoming)]:
        path=OUT/directory/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
print('Prepared exact P6 measured hunks on current Root:5 changed files, direct selfcheck tests byte-held')
