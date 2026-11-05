import ast
from collections import Counter
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
base = Path(__file__).parent
out = base / 'old-fixture-remedy'
python = str(root/'.venv/Scripts/python.exe')
names = ['tests/unit/service/test_admin_'+n+'.py' for n in ['reads','fills','journal']]
class NormalizeBudget(ast.NodeTransformer):
    def visit_Call(self,node):
        self.generic_visit(node)
        if isinstance(node.func,ast.Name) and node.func.id=='AdminReadRepository':
            node.keywords=[k for k in node.keywords if k.arg!='timeout_ms']
        return node
checks=[]
proof={}
diff=[]
total=0
pins={}
for rel in names:
    p=out/'files'/rel
    before=p.read_bytes()
    done=subprocess.run([python,'-I','-m','ruff','format','--no-cache','--config',str(root/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=before,capture_output=True,check=True)
    assert ast.dump(ast.parse(before))==ast.dump(ast.parse(done.stdout))
    p.write_bytes(done.stdout)
    for mode in [('check',),('format','--check')]:
        done=subprocess.run([python,'-I','-m','ruff',*mode,'--no-cache','--config',str(root/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=p.read_bytes(),capture_output=True)
        checks.append({'file':rel,'mode':mode,'exit':done.returncode,'output':(done.stdout+done.stderr).decode()})
    old=ast.parse((out/'originals'/rel).read_bytes())
    new=NormalizeBudget().visit(ast.parse(p.read_bytes()))
    old_asserts=Counter(ast.dump(n,include_attributes=False) for n in ast.walk(old) if isinstance(n,ast.Assert))
    new_asserts=Counter(ast.dump(n,include_attributes=False) for n in ast.walk(new) if isinstance(n,ast.Assert))
    assert not old_asserts-new_asserts, old_asserts-new_asserts
    old_names=[n.name for n in old.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
    assert old_names==[n.name for n in new.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
    for n in ast.walk(new):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
            assert 'request' not in [s.strip() for s in n.args[0].value.split(',')]
    proof[rel]={'all_original_assert_AST_multiset_preserved_after_only_explicit_repo_budget_normalization':True,'original_asserts':sum(old_asserts.values()),'candidate_asserts':sum(new_asserts.values()),'test_names_exact':old_names}
    done=subprocess.run(['git','diff','--no-index','--numstat','--',str(out/'originals'/rel),str(p)],capture_output=True)
    assert done.returncode==1
    a,d=map(int,done.stdout.decode().split('\t')[:2]);total+=a+d
    pins[rel]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'original_sha256':hashlib.sha256((out/'originals'/rel).read_bytes()).hexdigest(),'added':a,'deleted':d}
    diff.extend(difflib.unified_diff((out/'originals'/rel).read_text(encoding='utf-8').splitlines(True),p.read_text(encoding='utf-8').splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
(out/'ruff.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
assert all(c['exit']==0 for c in checks)
argv=[python,'-I','-m','mypy','--strict','--explicit-package-bases','--no-incremental','--config-file',str(root/'pyproject.toml'),'--cache-dir',str(out/'mypy-cache')]
for rel in ['src/trader/store/connection.py','src/trader/store/audit_db.py','src/trader/store/reader_thread.py','src/trader/store/writer_thread.py','src/trader/store/repos/admin.py','src/trader/sys/service/admin_reads.py']:
    p=out/'assembly-inputs'/rel;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(subprocess.check_output(['git','show','9820b2000:'+rel],cwd=root))
    argv+=['--shadow-file',str(root/rel),str(p)]
for rel in names: argv+=['--shadow-file',str(root/rel),str(out/'files'/rel)]
argv += [str(out/'files'/rel) for rel in names]
env=dict(os.environ);env['MYPYPATH']=str(root/'src')+';'+str(root)
done=subprocess.run(argv,cwd=root,env=env,capture_output=True)
(out/'mypy.log').write_bytes(done.stdout+done.stderr)
(out/'mypy.json').write_text(json.dumps({'argv':argv,'exit':done.returncode},indent=2),encoding='utf-8')
assert done.returncode==0,(done.stdout+done.stderr).decode()
(out/'AST-proof.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
(out/'candidate.patch').write_text(''.join(diff),encoding='utf-8')
packet={'status':'CACHE_FIXTURE_STATIC_READY_NATIVE_UNRUN','claim':'9820b2000 contained by origin/codex/p5-admin-read-isolation before edits','originals':'ba6d53adf exact old3 files','pins':pins,'source_test_add_delete':total,'assertions':proof,'changes':'Direct repository explicitly timeout_ms=500 matching existing fixture/service budget; only two timeout/cancel harnesses now delay delegated actual ReaderConnection audit query. First1ms call released and retired before events reset; second500ms actual query admission witnessed before cancellation. All original assertions preserved, no background read taking admission, no SQL result substitution.','remaining_RED_risk':'Direct SQL drop can now encounter C schema ValueError rather than required AdminReadError; expectation remains unchanged pending actual observed run and separate production fix claim.','untouched':'A218/B128/C447/D265 complete modules and all product source unchanged. No D10 replay justified.','native_plan':'Root runs only original3 files changed here on actual frozen assembly, preserves concrete failures, source identity pre/post and strict removal. Then original uncollected/failed affected scope and whole gate as required; no skip/default/budget expansion.'}
(out/'SOURCE_READY.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
print(json.dumps({'sha256':hashlib.sha256((out/'SOURCE_READY.json').read_bytes()).hexdigest(),'total':total,'assertions':sum(v['original_asserts'] for v in proof.values())}))
