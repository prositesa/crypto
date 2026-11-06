from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
r=root/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/role-fixture-remedy-v1'
ready=r/'SOURCE_READY.json'
assert hashlib.sha256(ready.read_bytes()).hexdigest()=='ddfca10b72238d06df88ad8a08a678935d0bedb5f91a78ee47b2eaf2a0323fc6'
meta=json.loads(ready.read_text(encoding='utf-8'))
before=(r/'before.py').read_bytes()
after=(r/'files'/meta['path']).read_bytes()
assert hashlib.sha256(before).hexdigest()==meta['before_sha256']
assert hashlib.sha256(after).hexdigest()==meta['after_sha256']
tree=root/'.claude/worktrees/p6-sbox-role-bootstrap'
assert subprocess.check_output(['git','show','cf30c0b747b1a3cc00b8bc40248c71f8fdb7932c:'+meta['path']],cwd=tree)==before
old=ast.parse(before.decode('utf-8'))
new=ast.parse(after.decode('utf-8'))
dump=lambda n:ast.dump(n,include_attributes=False)
oldasserts=[dump(n) for n in ast.walk(old) if isinstance(n,ast.Assert)]
newasserts=[dump(n) for n in ast.walk(new) if isinstance(n,ast.Assert)]
assert oldasserts==newasserts and len(oldasserts)==65
oldroot=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name=='_root_sbox_role')
newroot=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=='_root_sbox_role')
assert len([n for n in ast.walk(oldroot) if isinstance(n,ast.Assert)])==18
child=next(n for n in newroot.body if isinstance(n,ast.If) and dump(n.test)==dump(ast.parse('child_pid == 0',mode='eval').body))
assert len(child.body)==6
assert dump(child.body[0])==dump(ast.parse('os.dup2(reader, 3, inheritable=True)').body[0])
assert dump(child.body[1])==dump(ast.parse('before_fix_inheritable = os.get_inheritable(3)').body[0])
assert dump(child.body[2])==dump(ast.parse('os.set_inheritable(3, True)').body[0])
observer=child.body[3]
assert isinstance(observer,ast.Expr) and isinstance(observer.value,ast.Call)
assert dump(observer.value.func)==dump(ast.parse('os.write',mode='eval').body)
assert observer.value.args[0].value==1
assert {n.id for n in ast.walk(observer) if isinstance(n,ast.Name)}=={'os','json','reader','before_fix_inheritable'}
dictionary=next(n for n in ast.walk(observer) if isinstance(n,ast.Dict))
assert [n.value for n in dictionary.keys]==['reader','before_fix_inheritable','after_fix_inheritable']
del child.body[1:4]
oldbody=b'{"v":1,"verb":"init","payload":{}}'
newbody=b'{"payload":{},"v":1,"verb":"init"}'
assert json.loads(oldbody)==json.loads(newbody)
assert json.dumps(json.loads(newbody),sort_keys=True,separators=(',',':')).encode('ascii')==newbody
changes=0
for n in ast.walk(newroot):
    if isinstance(n,ast.Constant) and n.value==newbody:
        n.value=oldbody
        changes+=1
assert changes==1 and dump(old)==dump(new)
review={
    'status':'CLOSED_ZERO_SOURCE_FINDINGS_ONLY_NOT_NATIVE_ROLE_OR_PHASE_ACCEPTANCE',
    'reviewer':'Root01a187fc nonauthor',
    'ready_sha256':hashlib.sha256(ready.read_bytes()).hexdigest(),
    'path':meta['path'],'before_sha256':meta['before_sha256'],'after_sha256':meta['after_sha256'],
    'actual_base_git_bytes_match':True,
    'all65_old_assert_ast_order_exact':True,'all18_native_root_assert_ast_exact':True,
    'inverse_whole_module_ast_exact':True,
    'observations':'Only realFD metadata reader/int and before-afterinheritability; noFDopen/read/key/env/argv output or authorization. Setter explicitly repairs known sameFD CLOEXEC nativeexec bug. Canonical init preserves fields and now reaches valid request decode before unavailable handler oracle.',
    'limits':'No proof actualoldR2reader3, no source-size defect/limit waiver, no production code change, no budget/nativeguard/assertion/cleanup change. Ordinaryprobe reused, actualnewRolemanual UNRUN. Rootnativeobservedresult required; canonicalinit refusal doesnotprove initializer implemented.',
    'static_report_sha256':hashlib.sha256((r/'STATIC_FINAL.json').read_bytes()).hexdigest(),
    'disposition':'Adopt exactONE WHOLEfixture+currentHANDOFF on existingPR131 afterCAS, ordinarycommit/push/freeze. Root reviews actualdriverV3 before necessaryfailedmanual rerun; no Docker/.3 until then.',
}
target=r/'INDEPENDENT_SOURCE_REVIEW_ROOT.json'
assert not target.exists()
target.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256(target.read_bytes()).hexdigest())
