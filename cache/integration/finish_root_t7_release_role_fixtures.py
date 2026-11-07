from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-image-fixtures'
F='tests/unit/deploy/test_image_release_coupling.py';BASE='c90a2ab6542e645a1d02e4c91eb1eac6960df285';CLAIM='467ec3e86'
g=lambda *a:subprocess.check_output(['git',*a],cwd=W).decode('utf-8').strip()
assert g('rev-parse','HEAD').startswith(CLAIM)
p=W/F;text=p.read_text(encoding='utf-8')
assert text.count('    role_input_data: None,\n')==4
text=text.replace('from collections.abc import Iterator\n','').replace('from typing import Literal, cast','from typing import TYPE_CHECKING, Literal, cast')
marker='K = cast("image.Kernel", kernel)';assert text.count(marker)==1
text=text.replace(marker,'if TYPE_CHECKING:\n    from collections.abc import Iterator\n\n'+marker,1)
text=text.replace('        assert k is K and role == "vps"','        assert k is K\n        assert role == "vps"',1)
targets=['test_serve_keeps_ssh_and_names_the_held_state','test_any_release_refusal_keeps_ssh_and_names_the_refused_state','test_deeply_nested_receipt_is_a_closed_refusal_and_ssh_still_serves','test_wrapper_executes_only_the_selected_release']
for name in targets:
    needle='def '+name+'(\n    role_input_data: None,\n';assert text.count(needle)==1
    text=text.replace(needle,'@pytest.mark.usefixtures("role_input_data")\ndef '+name+'(\n',1)
p.write_text(text,encoding='utf-8',newline='\n')
subprocess.run([str(R/'.venv/Scripts/ruff.exe'),'format',F],cwd=W,check=True)
old=subprocess.check_output(['git','show',f'{BASE}:{F}'],cwd=W).decode('utf-8');new=p.read_text(encoding='utf-8')
oldnodes={n.name:n for n in ast.parse(old).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
newnodes={n.name:n for n in ast.parse(new).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name!='role_input_data'}
assert set(oldnodes)==set(newnodes)
for name,node in newnodes.items():
    if name in targets:
        matching=[n for n in node.decorator_list if isinstance(n,ast.Call) and ast.unparse(n.func)=='pytest.mark.usefixtures' and [ast.literal_eval(x) for x in n.args]==['role_input_data']]
        assert len(matching)==1;node.decorator_list.remove(matching[0])
    assert ast.dump(node,include_attributes=False)==ast.dump(oldnodes[name],include_attributes=False),name
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',F]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',F]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',F])]:
    result=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(Q/f'RELEASE_ROLE_FINAL_{name.upper()}.log').write_text(result.stdout+result.stderr,encoding='utf-8');checks.append({'tool':name,'exit':result.returncode});assert result.returncode==0,(name,result.stdout,result.stderr)
lesson='  (47) A test isolating a downstream policy supplies newly mandatory upstream metadata explicitly and\n  proves the intended subject is reached. Synthetic role/account fixture input stays DATA, with its own\n  retirement assertion; it never relaxes product guards or counts as native role, permission or process proof.\n'
proof={'source_base':BASE,'claim':g('rev-parse','HEAD'),'cause_sha256':hashlib.sha256((Q/'RELEASE_ROLE_ORIGINAL_CAUSE.json').read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'statics':checks,'inverse':'Every original function AST exact after removing ONLY added usefixtures decorator from4; originalargs/bodies/assertions/allnamedcontrols exact. One explicit synthetic role fixture+stdlibimports, product unchanged.','initial_static_failure':'6Ruff newfixture issues preserved in RELEASE_ROLE_RUFF.log/STATIC_FAILURE; move annotation import underTYPE_CHECKING, splitcompositeassert and use pytest.usefixtures insteadunusedarg. No product/testoracle changes.','native':'UNRUN, no native acceptance from host declared DATA','lesson47':lesson}
(Q/'RELEASE_ROLE_SOURCE_PROOF.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
hp=W/'docs/HANDOFF.md';ho=hp.read_bytes();hf=ho.decode('utf-8');marker='## Now (current entries only)\n\n';assert hf.count(marker)==1
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: Root release-role unitfixture SOURCE/statics3GREEN after newfixturelint correction; initial6Ruff preserved, product/assertions neverchanged. Four originalfunctions optinviausefixtures to declaredroleDATA; everyoriginalfunction AST exact afterdecoratorinverse, actualrole/kernel/nativechecks untouched. OriginalhostAST before78nosubject/after0release-refusal+SSHsubject+fakeleaseclose cause retained withDATAgrade; actual12nativeafterUNRUN/currentgates pending. Rule47samefix; root-image-fixtures/RELEASE_ROLE_SOURCE_PROOF.json.\n',1)
row='| TRAIN7 release-role unit input repair | Root01a187fc / win-naji / SAME142 | Original12 IMAGErelease/wrapper failures reach newmandatorynative-role boundary before DATA subject. Exactoriginalmain AST/declaredDATA before78after0+subject+retire measured; fourfunctions explicitusefixtures roleDATA, alloldfunction bodies/args/assertionsAST exact, actualproduction/native role/UID/permissions unchanged. Current Ruff/format/mypyGREEN, initialnewfixturelint retained; nativeafterUNRUN/currentPG+affected/fulltrainOPEN, Rule47samefix. |'
lines=hf.splitlines();assert not any(x.startswith('| TRAIN7 release-role unit input repair |') for x in lines)
at=next(i for i,x in enumerate(lines) if x.startswith('| TRAIN7 original PR142 shell-prefix fixture remedy |'));lines.insert(at+1,row)
hf='\n'.join(lines)+'\n';assert hp.read_bytes()==ho;hp.write_text(hf,encoding='utf-8',newline='\n')
assert set(g('diff','--name-only').splitlines())=={F,'AGENTS.md','docs/HANDOFF.md'}
for args in [['git','diff','--check'],['git','add','--',F,'AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','test: declare upstream role metadata in release policy unit fixtures'],['git','push','origin','codex/p6-private-vault-migration-source']]:subprocess.run(args,cwd=W,check=True)
print(json.dumps({'source':g('rev-parse','HEAD'),'checks':checks,'native':'UNRUN'}))
