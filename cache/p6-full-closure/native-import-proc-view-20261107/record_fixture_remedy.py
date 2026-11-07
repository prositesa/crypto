import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); q=Path(__file__).resolve().parent
tree=root/'.claude/worktrees/p6-native-import-proc-view'
test='tests/unit/deploy/test_safebox_proc_metadata.py'
old=ast.parse((q/'test.before-lstat-remedy.py').read_text(encoding='utf-8'))
new=ast.parse((tree/test).read_text(encoding='utf-8'))
old_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(old) if isinstance(n,ast.Assert)]
new_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(new) if isinstance(n,ast.Assert)]
assert all(n in new_asserts for n in old_asserts)
original_prod=subprocess.check_output(['git','show','1413a9ee3:deploy/router/safebox_state.py'],cwd=root)
assert (tree/'deploy/router/safebox_state.py').read_bytes()==original_prod
native=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=='test_actual_native_public_boot_is_not_root_or_import_authority')
oldnative=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name==native.name)
assert ast.dump(native,include_attributes=False)==ast.dump(oldnative,include_attributes=False)
selectors=[]; count=0
for n in new.body:
    if not isinstance(n,ast.FunctionDef) or not n.name.startswith('test_') or n is native:continue
    cases=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            names=ast.literal_eval(d.args[0]); assert 'request' not in names.split(',')
            assert isinstance(d.args[1],(ast.List,ast.Tuple)); cases*=len(d.args[1].elts)
    selectors.append(test+'::'+n.name); count+=cases
assert count==26
(q/'DATA26_SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8')
proof={'status':'FIXTURE_ONLY_LSTAT_PORT_REMEDY_STATIC_GREEN_EXECUTION_UNRUN',
 'original_result':'13 PASS /14 FAIL; native public1 is unchanged bounded PASS, DATA negatives are not accepted because several hit the early wrong boundary.',
 'production_exact_1413':True,'production_sha256':hashlib.sha256(original_prod).hexdigest(),
 'old_assertions_retained':len(old_asserts),'added_assertions':len(new_asserts)-len(old_asserts),
 'all_original_payloads_unchanged':'Only fixture lstat/read tracking ports and explicit reached-boundary assertions are added.',
 'unchanged_native_public_function_AST_exact':True,'data_cases_to_qualify':26,
 'reason_to_requalify_all_DATA':'The corrected shared named-metadata port affects each DATA path; original negative passes may be vacuous. No unchanged native public1 replay.',
 'test_sha256':hashlib.sha256((tree/test).read_bytes()).hexdigest(),'phase_accepted':False}
(q/'FIXTURE_REMEDY_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
shutil.copy2(q/'SOURCE_READY.json',q/'SOURCE_READY_1413_NATIVE_RED.json')
status=('First native public-proc scope on1413 is preserved RED:13 PASS/14 FAIL, raw63048ea34d4e9cb414742d512fb17d5926fdb9986678e609ee4990780042a314. '
 'All source/index/ZIP/image and own Docker retirement held. Cause is the DATA fixture: Path.lstat uses os.lstat, but only stat/fstat had projected mapped ownership. Several negative cases also stopped too early. '
 'Production is byte-exact1413; fixture now patches the missing lstat port and adds reached-boundary assertions, preserving every old payload/assertion. Ruff/strict mypy are GREEN. '
 'Requalify all26 causally affected DATA cases, because earlier negative passes may be vacuous; the actual native public1 function/source is unchanged and its bounded pass is retained without replay. '
 'FIXTURE_REMEDY_PROOF.json and FIRST_NATIVE27_FAILURE_DIAGNOSIS.json preserve the exact cause/source/next scope. '
 'This is not native Root import or phase acceptance. Original PR1424b4 full gate stays immutable/running in its own tree. '
 'Actual Root/1010 process custody, import/native init/pins/genesis/STATE/normal startup, integrated review/current full gates/verified merge/release remain open.')
def git(work,*args):return subprocess.check_output(['git',*args],cwd=work,text=True,encoding='utf-8').strip()
assert git(tree,'rev-parse','HEAD')=='1413a9ee3a0fccd0b281d3901e6826c0bcb50a2b'
assert git(tree,'diff','--name-only')==test
def change(work):
    p=work/'docs/HANDOFF.md'; original=p.read_text(encoding='utf-8'); lines=original.splitlines()
    for prefix,replacement in [('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT):** '+status),('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT | '+status+' |')]:
        found=[i for i,x in enumerate(lines) if x.startswith(prefix)]; assert len(found)==1; lines[found[0]]=replacement
    at=lines.index('## ملخص للمستخدم (Arabic summary for the user)'); end=next(i for i in range(at+1,len(lines)) if lines[i].startswith('## '))
    lines[at+1:end]=[x for x in lines[at+1:end] if not x.startswith('- ROOT ')]
    lines.insert(at+2,'- ROOT فحص عميل نقل الخزنة كشف محاكاة ناقصة في الاختبارات؛ أصلحت منفذها مع تحقق من الوصول للشروط المقصودة، والمنتج لم يتغير. الإخفاق محفوظ؛ إعادة النطاق المتأثر هي التالية، ولا قبول نهائي بعد.')
    assert p.read_text(encoding='utf-8')==original
    p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
change(tree); subprocess.run(['git','diff','--check'],cwd=tree,check=True)
subprocess.run(['git','add',test,'docs/HANDOFF.md'],cwd=tree,check=True)
subprocess.run(['git','commit','-m','test(si9): complete named proc metadata port and require causal fault boundaries'],cwd=tree,check=True)
branch=git(tree,'branch','--show-current'); subprocess.run(['git','push','origin',branch],cwd=tree,check=True)
head=git(tree,'rev-parse','HEAD'); assert git(tree,'ls-remote','origin','refs/heads/'+branch).split()[0]==head
proof['head']=head;(q/'FIXTURE_REMEDY_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'cases':count,'result':'FIXTURE_REMEDY_PUSH_VERIFIED_NATIVE_UNRUN'}),flush=True)
spec=importlib.util.spec_from_file_location('record',root/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec); spec.loader.exec_module(record)
record.update(root,git(root,'rev-parse','HEAD'),'docs: retain proc-view native failures and exact fixture-only remedy',[
('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT):** '+status+' Remedy head '+head+'.'),
('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT | '+status+' Remedy head '+head+'. |')],
'- ROOT فحص عميل نقل الخزنة كشف محاكاة ناقصة في الاختبارات؛ أصلحت منفذها مع تحقق من الوصول للشروط المقصودة، والمنتج لم يتغير. الإخفاق محفوظ؛ إعادة النطاق المتأثر هي التالية، ولا قبول نهائي بعد.',True)
