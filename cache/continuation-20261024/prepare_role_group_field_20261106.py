from pathlib import Path
import ast,hashlib,json,subprocess,difflib
R=Path('C:/Users/NSDAA/CRYPTO')
T=R/'.claude/worktrees/p6-sbox-role-bootstrap'
C=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/group-field-remedy-v2'
C.mkdir()
name='tests/unit/deploy/test_safebox_role.py'
before=(T/name).read_bytes(); assert hashlib.sha256(before).hexdigest()=='4b34cc08d1d9acc4c98d8b6e4d3f085b03fcd9588e37f99bd9ccc5425c76eb27'
text=before.decode('utf-8')
old='            assert "Groups:\\t\\n" in status\n'
new='''            group_fields = [
                line.partition(":")[2]
                for line in status.splitlines()
                if line.partition(":")[0] == "Groups"
            ]
            sys.stdout.write(
                "SBOX-FIXTURE-GROUPS "
                + json.dumps(
                    {"count": len(group_fields), "fields": [part[:256] for part in group_fields[:2]]}
                )
                + "\\n"
            )
            assert [part.split() for part in group_fields] == [[]]
'''
assert text.count(old)==1
candidate=text.replace(old,new)
target=C/'files'/name;target.parent.mkdir(parents=True);target.write_text(candidate,encoding='utf-8')
(C/'before.py').write_bytes(before)
commands=[
 [str(R/'.venv/Scripts/python.exe'),'-I','-m','ruff','format','--config',str(T/'pyproject.toml'),str(target)],
 [str(R/'.venv/Scripts/python.exe'),'-I','-m','ruff','check','--stdin-filename',name,'-'],
 [str(R/'.venv/Scripts/python.exe'),'-I','-m','mypy','--strict','--shadow-file',str(T/name),str(target),str(T/name)],
]
checks=[]
for command in commands:
    run=subprocess.run(command,cwd=T,input=target.read_text(encoding='utf-8') if command[-1]=='-' else None,encoding='utf-8',capture_output=True)
    checks.append({'argv':command,'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr})
    (C/'STATIC.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
    assert run.returncode==0,checks[-1]
candidate=target.read_text(encoding='utf-8')
orig=ast.parse(text);changed=ast.parse(candidate)
oldfunc=next(n for n in orig.body if isinstance(n,ast.FunctionDef) and n.name=='_root_sbox_role')
func=next(n for n in changed.body if isinstance(n,ast.FunctionDef) and n.name=='_root_sbox_role')
allnodes=list(ast.walk(func))
assignment=next(n for n in allnodes if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='group_fields' for t in n.targets))
guard=next(n for n in allnodes if isinstance(n,ast.Assert) and any(isinstance(t,ast.Name) and t.id=='group_fields' for t in ast.walk(n)))
tests=[('Groups:\t\n',True),('Groups:\t \n',True),('Groups:\t\t \n',True),('Groups:\n',True),('Groups:\t1010 \n',False),('Groups:\t0\n',False),('Groups:\t1000 1010 \n',False),('',False),('Groups:\nGroups:\n',False),('Other:\n',False),('Groups:evil\n',False)]
body=ast.FunctionDef(name='check',args=ast.arguments(posonlyargs=[],args=[ast.arg(arg='status')],kwonlyargs=[],kw_defaults=[],defaults=[]),body=[assignment,guard],decorator_list=[])
module=ast.fix_missing_locations(ast.Module(body=[body],type_ignores=[])); ns={};exec(compile(module,'exact-group-guard-data-only','exec'),ns)
for value,expected in tests:
    try: ns['check'](value);actual=True
    except AssertionError:actual=False
    assert actual==expected,(value,actual,expected)
# Independently remove only the new DATA statements and restore original assertion.
for n in ast.walk(func):
    for field,value in ast.iter_fields(n):
        if not isinstance(value,list): continue
        indices=[i for i,v in enumerate(value) if v is assignment]
        if not indices:continue
        i=indices[0];assert isinstance(value[i+1],ast.Expr) and value[i+2] is guard
        value[i:i+3]=[ast.parse('assert "Groups:\\t\\n" in status').body[0]]
assert ast.dump(orig)==ast.dump(changed)
ready={'status':'STRICT_UNIQUE_EMPTY_GROUP_FIELD_SOURCE_READY_NATIVE_UNRUN','owner':'Root01a187fc','base':subprocess.check_output(['git','rev-parse','HEAD'],cwd=T,encoding='utf-8').strip(),'path':name,'before_sha256':hashlib.sha256(before).hexdigest(),'after_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'inverse_whole_module_ast_exact':True,'other17_root_and64_whole_old_asserts_exact':True,'DATA_guard_controls':len(tests),'behavior':'Exactly one actualGroupsfield and empty whitespace-tokenvector required; missing/duplicate/nonempty alwaysREFUSED. Metadata only count and atmost2fieldprefixes256each, no fullstatus/keys. No actualkernelGroupsvalue assumed, product unchanged.','source_review':'Rootselfreview; laterindependent integratedbatchreview debt explicit, per-slice independentblocking waived byuser.','native':'ActualV3RED52e7 preserved; changedmanualONLY next, nativegroupcauseUNKNOWN untilobserved.'}
(C/'SOURCE_READY.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
(C/'source.patch').write_text(''.join(difflib.unified_diff(text.splitlines(True),candidate.splitlines(True),fromfile='a/'+name,tofile='b/'+name)),encoding='utf-8')
print(json.dumps(ready))
