"""Prepare two lossless native-key projection hunks; protected source stays untouched."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
A=C/'.cache/integration/p6-protection-projection-dependency-01a20b61/v1'
name='src/trader/sys/service/paper_protection_source.py'
head='7391ad9a64004bd9ccd32001914b911dc517417b'
p5='1b6f8efa639002eb262e15287c3481e97032db7b'
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
assert not A.exists()
before=git('show',f'{head}:{name}')
p5raw=git('show',f'{p5}:{name}')
old='    expected = request.model_dump(mode="python")\n'
new='    expected = dict(request)\n'
t=before.decode('utf-8')
assert t.count(old)==2
after=t.replace(old,new).encode('utf-8')
assert after.decode('utf-8').replace(new,old).encode('utf-8')==before
def functions(raw):
    return {n.name:n for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
bf,af,pf=functions(before),functions(after),functions(p5raw)
targets={'protection_algo_data','protection_order_data'}
changed=[]
for key in bf:
    if ast.dump(bf[key])!=ast.dump(af[key]):changed.append(key)
assert set(changed)==targets and bf.keys()==af.keys()
for key in targets:
    assert ast.dump(bf[key].args)==ast.dump(pf[key].args)
    p5line=next(n for n in pf[key].body if isinstance(n,ast.Assign) and any(isinstance(q,ast.Name) and q.id=='expected' for q in n.targets))
    ours=next(n for n in af[key].body if isinstance(n,ast.Assign) and any(isinstance(q,ast.Name) and q.id=='expected' for q in n.targets))
    assert ast.dump(p5line)==ast.dump(ours)
patch=''.join(difflib.unified_diff(t.splitlines(keepends=True),after.decode('utf-8').splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
assert patch.count('@@ ')==2 and patch.count('-'+old)==2 and patch.count('+'+new)==2
A.mkdir(parents=True)
for prefix,raw in (('before',before),('candidate',after)):
    dest=A/prefix/name
    dest.parent.mkdir(parents=True)
    dest.write_bytes(raw)
patchfile=A/'NATIVE_KEY_SHALLOW_PROJECTION.patch'
patchfile.write_bytes(patch.encode('utf-8'))
check=subprocess.run(['git','-C',str(R),'apply','--check',str(patchfile)],check=True,capture_output=True)
sha=lambda raw:hashlib.sha256(raw).hexdigest()
proof={'status':'CACHE_ONLY_TWO_PROTECTED_NATIVE_KEY_PROJECTION_HUNKS_READY',
       'root_head':head,'path':name,'before_sha256':sha(before),'after_sha256':sha(after),
       'P5_existing_typed_fix_source':p5,'P5_file_sha256':sha(p5raw),
       'P5_expected_assignments_AST_exact':True,'changed_functions':sorted(targets),
       'entire_source_inverse_byte_equal':True,'all_other_AST_and_function_nodes_held':True,
       'existing_real_Task_loan_envelope_reduce_only_JSON_deadline_guards_held':True,
       'new_Any_cast_reexport_ignore_guard_waiver':False,
       'patch_sha256':sha(patchfile.read_bytes()),'readonly_apply_check_exit':check.returncode,
       'runtime':'UNRUN','source_lease':'NONE; protected P5 owner adoption/release required',
       'normal_full_pregate':'7391 RED exactly2 strict-projection findings; Mypy643 and fence0 succeeded',
       'no_whole_P5_file_copy':True,'tracked_source_writes':False}
(A/'PROOF.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
print(json.dumps({'status':proof['status'],'patch_sha256':proof['patch_sha256'],
                  'proof_sha256':sha((A/'PROOF.json').read_bytes()),'before_sha256':sha(before),
                  'after_sha256':sha(after),'source_untouched':True}))
