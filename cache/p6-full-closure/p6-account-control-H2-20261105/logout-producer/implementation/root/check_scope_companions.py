from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
import textwrap

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
HERE=Path(__file__).resolve().parent/'scope-companion-v1'
PYTHON=ROOT/'.venv/Scripts/python.exe'
names=['tests/architecture/rules/scope_sb.py','tests/architecture/rules/scope_brain.py']
def sha(data):return hashlib.sha256(data).hexdigest()
results=[]
for name in names:
    path=HERE/'files'/name
    old=path.read_bytes()
    backup=HERE/'preformat'/name
    backup.parent.mkdir(parents=True,exist_ok=True)
    assert not backup.exists()
    backup.write_bytes(old)
    source=old.decode('utf-8')
    if name.endswith('scope_sb.py'):
        source=source.replace('Own only fixed read-only Core STATUS context socket, native Core1001 and uid1120.',
                              'Own only protected Core context transport for native Core1001/uid1120; STATUS and ACCOUNTOP retain distinct authority checks.')
        source=source.replace('SB_PLAN + " 4.7; SI6A; Brain AMENDMENT 6 current STATUS",\n        "Own only protected',
                              'SB_PLAN + " 4.7; SI6A; Brain AMENDMENT 6 STATUS and ACCOUNTOP transport",\n        "Own only protected')
    # Wrap only newly authored single-line string arguments; preserve their
    # exact constant value and every existing grant/PIN/function body.
    lines=[]
    for line in source.splitlines():
        stripped=line.strip()
        if len(line)>100 and line.startswith('        ') and stripped.endswith(','):
            try:value=ast.literal_eval(stripped[:-1])
            except (ValueError,SyntaxError):value=None
            if isinstance(value,str):
                chunks=textwrap.wrap(value,width=80,break_long_words=False,break_on_hyphens=False)
                lines.append('        (')
                for index,chunk in enumerate(chunks):
                    if index<len(chunks)-1:chunk+=' '
                    lines.append('            '+repr(chunk))
                lines.append('        ),')
                continue
        if line.startswith('"""Exact local attestd/core-link/sign-in/STATUS and distinct ACCOUNTOP rows;'):
            lines.extend(['"""Exact local attestd/core-link/sign-in/STATUS and distinct ACCOUNTOP rows;',
                          'no process or restricted grants."""'])
            continue
        lines.append(line)
    source='\n'.join(lines)+'\n'
    before=ast.dump(ast.parse(source),include_attributes=False)
    fmt=subprocess.run([str(PYTHON),'-I','-m','ruff','format','--stdin-filename',name,'-'],
                       input=source.encode('utf-8'),cwd=ROOT,capture_output=True,check=True)
    assert ast.dump(ast.parse(fmt.stdout.decode('utf-8')),include_attributes=False)==before
    path.write_bytes(fmt.stdout)
    for action in [('check',),('format','--check')]:
        check=subprocess.run([str(PYTHON),'-I','-m','ruff',*action,'--stdin-filename',name,'-'],
                             input=path.read_bytes(),cwd=ROOT,capture_output=True,check=False)
        results.append({'path':name,'action':action,'exit':check.returncode,
                        'output':(check.stdout+check.stderr).decode('utf-8')})
(HERE/'STATIC.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
assert all(x['exit']==0 for x in results),results
sys.path.insert(0,str(WORK))
from tests.architecture.rules.scope import apply_grants,scan_scope_law
old_modules=[];new_modules=[]
for name in names:
    old_env={};new_env={}
    exec(compile((WORK/name).read_text(encoding='utf-8'),name,'exec'),old_env)
    exec(compile((HERE/'files'/name).read_text(encoding='utf-8'),name,'exec'),new_env)
    old_modules.append(old_env);new_modules.append(new_env)
    old_tree=ast.parse((WORK/name).read_text(encoding='utf-8'))
    new_tree=ast.parse((HERE/'files'/name).read_text(encoding='utf-8'))
    def guarded(tree):
        return {n.targets[0].id:ast.dump(n,include_attributes=False) for n in tree.body
                if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id.startswith('PINNED')}
    assert guarded(old_tree)==guarded(new_tree)
    assert {n.name:ast.dump(n,include_attributes=False) for n in old_tree.body if isinstance(n,ast.FunctionDef)}=={n.name:ast.dump(n,include_attributes=False) for n in new_tree.body if isinstance(n,ast.FunctionDef)}
assert old_modules[0]['SB_PACKAGES']==new_modules[0]['SB_PACKAGES']
assert old_modules[1]['EARLY_BRAIN_PACKAGES']==new_modules[1]['EARLY_BRAIN_PACKAGES']
grants=new_modules[0]['SB_GRANTS']+new_modules[1]['EARLY_BRAIN_GRANTS']
proof=json.loads((HERE/'BEFORE_ACTUAL_SOURCE_FINDINGS.json').read_text(encoding='utf-8'))
uid=HERE.parents[1]/'uid/v3/files'
actual=[]
for name,pin in proof['actual_source_pins'].items():
    data=(uid/name).read_bytes()
    assert sha(data)==pin
    actual.extend(scan_scope_law(ast.parse(data.decode('utf-8')),name))
assert len(actual)==4 and not apply_grants(actual,grants)
mutants=[]
for name in proof['actual_source_pins']:
    findings=scan_scope_law(ast.parse((uid/name).read_text(encoding='utf-8')),'src/foreign/new_rpc.py')
    assert findings and apply_grants(findings,grants)==findings
    mutants.append({'mutation':'same actual AST at foreign file','source':name,'refused':True})
for code,detail in [('import socket','SCOPE-NET'),('import cryptography','SCOPE-CRED'),('import subprocess','SCOPE-PROC')]:
    name='src/trader_safebox/attestd/account_core_rpc.py'
    findings=scan_scope_law(ast.parse(code),name)
    remaining=apply_grants(findings,grants)
    assert any(x.rule==detail for x in remaining)
    mutants.append({'mutation':code,'expected_rule':detail,'refused':True})
out={'state':'CACHE_SOURCE_STATIC_AND_ACTUAL_AST_COMPANION_ONLY; native/full architecture UNRUN',
     'pins':{n:sha((HERE/'files'/n).read_bytes()) for n in names},
     'new_grant_rows':3,'actual_call_sites':4,'ungranted_after':0,
     'packages_and_all_PINNED_AST_and_functions_unchanged':True,
     'exact_new_grants':[(x.path,x.rule,x.detail) for x in grants if x.path in proof['actual_source_pins']],
     'negative_source_mutations':mutants,
     'not_proven':'No runtime wrong-peer/path/purpose, real topology, native architecture, releaseclassification receipts, integrated acceptance or phase closure inferred from AST tests.'}
(HERE/'SOURCE_READY.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps(out),flush=True)
