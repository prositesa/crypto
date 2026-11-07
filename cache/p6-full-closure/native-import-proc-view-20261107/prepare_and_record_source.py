import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); q=Path(__file__).resolve().parent
tree=root/'.claude/worktrees/p6-native-import-proc-view'
paths=['deploy/router/safebox_state.py','tests/unit/deploy/test_safebox_proc_metadata.py']
old=ast.parse((q/'safebox_state.before.py').read_text(encoding='utf-8'))
new=ast.parse((tree/paths[0]).read_text(encoding='utf-8'))
def named(module):
    return {n.name:ast.dump(n,include_attributes=False) for n in module.body if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef))}
before,after=named(old),named(new)
assert {n for n in before if before[n]!=after[n]}=={'_boot_identity','_stamp'}
assert set(after)-set(before)=={'_kernel_proc_identity','_kernel_proc_directory'}
oldstamp=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name=='_stamp')
newstamp=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=='_stamp')
old_ifs=[n.test for n in ast.walk(oldstamp) if isinstance(n,ast.If)]
new_ifs={ast.dump(n.test,include_attributes=False) for n in ast.walk(newstamp) if isinstance(n,ast.If)}
retained=[]
for condition in old_ifs:
    text=ast.unparse(condition)
    if text=='os.fstat(root).st_uid != 0':
        continue
    assert ast.dump(condition,include_attributes=False) in new_ifs,text
    retained.append(text)
test=ast.parse((tree/paths[1]).read_text(encoding='utf-8'))
selectors=[]; total=0
for node in test.body:
    if not isinstance(node,ast.FunctionDef) or not node.name.startswith('test_'):
        continue
    count=1
    for deco in node.decorator_list:
        if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':
            names=ast.literal_eval(deco.args[0]); values=deco.args[1]
            assert 'request' not in [s.strip() for s in names.split(',')]
            assert isinstance(values,(ast.List,ast.Tuple))
            count*=len(values.elts)
    selectors.append({'function':node.name,'cases':count}); total+=count
assert total==27
proof={'status':'SOURCE_IMPLEMENTED_STATIC_GREEN_NATIVE_UNRUN',
 'source_sha256':{p:hashlib.sha256((tree/p).read_bytes()).hexdigest() for p in paths},
 'changed_original_named_nodes':['_boot_identity','_stamp'],
 'all_other_original_named_nodes_exact':True,
 'original_stamp_private_process_PIDs_birth_namespace_and_retirement_conditions_AST_exact':retained,
 'kernel_public_metadata_only':'Fixed procfs directories and read-only boot UUID capture observed stable ownership; true Root/1010 process/private file ownership not relaxed.',
 'literal_preflight':selectors,'cases':total,'reserved_request_absent':True,
 'checks':'Ruff format/check and strict mypy whole two files GREEN; first8 static findings and bytes retained in STATIC_INITIAL_FAILURE.json.',
 'root_native_or_phase_accepted':False}
(q/'SOURCE_READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
def cmd(work,*args):
    return subprocess.check_output(args,cwd=work,encoding='utf-8').strip()
expected=cmd(tree,'git','rev-parse','HEAD')
assert expected=='a7bbbc9066ac04a3560d372d0e4163563e7f0d9b'
assert set(cmd(tree,'git','diff','--name-only').splitlines())=={paths[0]}
assert cmd(tree,'git','ls-files','--others','--exclude-standard')==paths[1]
status=('Actual Root import client public-proc correction is implemented on temporary codex/p6-native-import-proc-view. '
 'Only _boot_identity/_stamp changed; all other original named nodes and actual local Root/1010 PID/birth/namespace/retirement predicates are AST-exact. '
 'Fixed kernel procfs directories/boot file now retain observed stable metadata and anchored nofollow/type/mode/nlink/named-held checks, without assuming their UID is0 or hardcoding65534. '
 'Ruff and strict mypy two-file checks are GREEN; initial8 static findings/source bytes are preserved. '
 'Whole new test_safebox_proc_metadata.py has27 AST-preflighted cases, including real public Linux observation and explicit mapped/replacement/unsafe/malformed/retirement DATA; native execution is still UNRUN. '
 'SOURCE_READY.json holds exact source/test pins and proof. Next: original frozen native27 qualification then independent E11 review and affected Root/native integration. '
 'The original PR1424b4 integrated gate continues untouched; this temporary source integrates into that same existing goal, with no new PR/memory. '
 'Actual SI9 Root import/init/pins/genesis/STATE/normal startup, full current gates/review/verified merge/deployment/final acceptance remain open.')
def amended(work):
    p=work/'docs/HANDOFF.md'; original=p.read_text(encoding='utf-8'); lines=original.splitlines()
    pairs=[('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT):** '+status),('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT | '+status+' |')]
    for prefix,text in pairs:
        idx=[i for i,x in enumerate(lines) if x.startswith(prefix)]; assert len(idx)==1
        lines[idx[0]]=text
    marker=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
    end=next(i for i in range(marker+1,len(lines)) if lines[i].startswith('## '))
    lines[marker+1:end]=[x for x in lines[marker+1:end] if not x.startswith('- ROOT ')]
    lines.insert(marker+2,'- ROOT تصحيح قراءة بيانات النظام في عميل نقل الخزنة مكتوب واجتاز فحص الكود والأنواع؛ الفحوص التنفيذية المحددة هي التالية. مصدر فحص التكامل الجاري لم يتغير، والإغلاق النهائي لم يُقبل بعد.')
    assert p.read_text(encoding='utf-8')==original
    return p, ('\n'.join(lines)+'\n').encode('utf-8')
p,data=amended(tree)
assert cmd(tree,'git','rev-parse','HEAD')==expected
p.write_bytes(data)
cmd(tree,'git','diff','--check')
subprocess.run(['git','add',*paths,'docs/HANDOFF.md'],cwd=tree,check=True)
subprocess.run(['git','commit','-m','fix(si9): observe mapped public proc metadata without relaxing Root process custody'],cwd=tree,check=True)
branch=cmd(tree,'git','branch','--show-current')
subprocess.run(['git','push','origin',branch],cwd=tree,check=True)
head=cmd(tree,'git','rev-parse','HEAD')
assert cmd(tree,'git','ls-remote','origin','refs/heads/'+branch).split()[0]==head
proof['source_head']=head
(q/'SOURCE_READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'branch':branch,'head':head,'cases':total,'result':'SOURCE_COMMITTED_PUSH_VERIFIED_NATIVE_UNRUN'}),flush=True)
spec=importlib.util.spec_from_file_location('record',root/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec); spec.loader.exec_module(record)
record.update(root,cmd(root,'git','rev-parse','HEAD'),'docs: record implemented SI9 proc-view source and exact next qualification',[
('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT):** '+status+' Actual source head '+head+'.'),
('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc proc-view author / E11 gate and later review / win-naji; PR142 DRAFT | '+status+' Actual source head '+head+'. |')],
'- ROOT تصحيح قراءة بيانات النظام في عميل نقل الخزنة مكتوب واجتاز فحص الكود والأنواع؛ الفحوص التنفيذية المحددة هي التالية. مصدر فحص التكامل الجاري لم يتغير، والإغلاق النهائي لم يُقبل بعد.',True)
