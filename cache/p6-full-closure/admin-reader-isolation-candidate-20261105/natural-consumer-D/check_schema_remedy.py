import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');out=Path(__file__).parent/'schema-refusal-remedy'
python=str(root/'.venv/Scripts/python.exe')
names=['src/trader/store/repos/admin.py','tests/unit/service/test_admin_schema_refusal.py']
class Normalize(ast.NodeTransformer):
    def visit_ImportFrom(self,node):
        return None if node.module=='trader.store.migrate' else node
    def visit_ExceptHandler(self,node):
        self.generic_visit(node)
        if isinstance(node.type,ast.Tuple):
            assert [ast.unparse(t) for t in node.type.elts]==['sqlite3.Error','MigrationError']
            node.type=node.type.elts[0]
        return node
old=ast.parse((out/'originals'/names[0]).read_bytes())
new=Normalize().visit(ast.parse((out/'files'/names[0]).read_bytes()))
assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False)
checks=[];pins={};diff=[];total=0
for rel in names:
    p=out/'files'/rel;raw=p.read_bytes()
    done=subprocess.run([python,'-I','-m','ruff','format','--no-cache','--config',str(root/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=raw,capture_output=True,check=True)
    assert ast.dump(ast.parse(raw))==ast.dump(ast.parse(done.stdout));p.write_bytes(done.stdout)
    for mode in [('check',),('format','--check')]:
        done=subprocess.run([python,'-I','-m','ruff',*mode,'--no-cache','--config',str(root/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=p.read_bytes(),capture_output=True)
        checks.append({'path':rel,'mode':mode,'exit':done.returncode,'output':(done.stdout+done.stderr).decode()})
    orig=out/'originals'/rel;oldraw=orig.read_bytes() if orig.exists() else b''
    if orig.exists():
        done=subprocess.run(['git','diff','--no-index','--numstat','--',str(orig),str(p)],capture_output=True);assert done.returncode==1
        a,d=map(int,done.stdout.decode().split('\t')[:2])
    else:a,d=len(p.read_bytes().splitlines()),0
    total+=a+d;pins[rel]={'original_sha256':hashlib.sha256(oldraw).hexdigest() if oldraw else None,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'added':a,'deleted':d}
    diff.extend(difflib.unified_diff(oldraw.decode('utf-8').splitlines(True),p.read_text(encoding='utf-8').splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
(out/'ruff.json').write_text(json.dumps(checks,indent=2),encoding='utf-8');assert all(c['exit']==0 for c in checks)
argv=[python,'-I','-m','mypy','--strict','--explicit-package-bases','--no-incremental','--config-file',str(root/'pyproject.toml'),'--cache-dir',str(out/'mypy-cache')]
parentpins={}
for rel in ['src/trader/store/connection.py','src/trader/store/audit_db.py','src/trader/store/reader_thread.py','src/trader/store/writer_thread.py','src/trader/sys/service/admin_reads.py','tests/unit/service/test_admin_reads.py','tests/unit/service/test_admin_fills.py','tests/unit/service/test_admin_journal.py']:
    raw=subprocess.check_output(['git','show','25c4f23e8:'+rel],cwd=root);p=out/'assembly-inputs'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    parentpins[rel]=hashlib.sha256(raw).hexdigest();argv+=['--shadow-file',str(root/rel),str(p)]
argv+=['--shadow-file',str(root/names[0]),str(out/'files'/names[0]),str(root/names[0]),str(out/'files'/names[1])]
env=dict(os.environ);env['MYPYPATH']=str(root/'src')+';'+str(root)
done=subprocess.run(argv,cwd=root,env=env,capture_output=True)
(out/'mypy.log').write_bytes(done.stdout+done.stderr)
(out/'mypy.json').write_text(json.dumps({'argv':argv,'exit':done.returncode},indent=2),encoding='utf-8')
assert done.returncode==0,(done.stdout+done.stderr).decode()
tree=ast.parse((out/'files'/names[1]).read_bytes())
assert len([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')])==1
for n in ast.walk(tree):
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':assert n.args[0].value=='damaged' and len(n.args[1].elts)==2
packet={'status':'CACHE_SOURCE_STATIC_READY_NATIVE_UNRUN','claim':'main5b81b4fef/branch25c4f23e8 published before cache edits','pins':pins,'actual_parent_inputs':parentpins,'whole_source_test_add_delete':total,'AST':'Entire original production module exact after removing ONLY new specific MigrationError import and tuple exception type at3 existing catch sites; no other AST changes. All existing test modules byte untouched. Newwhole2case journal test uses fresh native SQLite schema drop plus healthy positive control.','source_error_mapping':'sqlite3.Error OR specific MigrationError -> existing ADMIN_READ_DATABASE_UNAVAILABLE from None in all3closures; no broad ValueError/cancel/Clock/financial/schema changes.','causal_original':'Actual Root native7959/aa285:24PASS2FAIL orders/fills SQL drops observe_schema MigrationError SCHEMA_DEFINITION_CHANGED before SQLite catch; original exact fixed AdminReadError oracle retained.','baseline_new':'Old25c4 production +WHOLEnewtest only: damaged=False positive control; damaged=True expected real MigrationError failure, not missing API.','remedy_selectors':['tests/unit/service/test_admin_reads.py::test_real_materialized_or_sql_failure_is_unavailable_without_write[sql]','tests/unit/service/test_admin_fills.py::test_corrupt_or_unsafe_actual_fill_refuses_without_further_write[sql]','tests/unit/service/test_admin_schema_refusal.py'],'expected_remedy_cases':4,'native_safety':'Root schedules only failed2+newjournal2. Fresh data_dir owner fixture closes thread; deliberate DROP only fixture db; external readonly schema inspection uses explicit closing. No network/secrets/production DB. Existing24 and D10 not replayed. Full gates/integrated review still required.'}
(out/'candidate.patch').write_text(''.join(diff),encoding='utf-8')
(out/'SOURCE_READY.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
print(json.dumps({'sha256':hashlib.sha256((out/'SOURCE_READY.json').read_bytes()).hexdigest(),'total':total,'remedy_cases':4}))
