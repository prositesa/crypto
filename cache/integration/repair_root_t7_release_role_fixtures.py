from pathlib import Path
import ast
import contextlib
import datetime
import hashlib
import io
import json
import os
import subprocess
import sys
from types import SimpleNamespace

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-image-fixtures';Q.mkdir(parents=True,exist_ok=True)
F='tests/unit/deploy/test_image_release_coupling.py';S='deploy/router/supervisor_image.py'
g=lambda *a:subprocess.check_output(['git',*a],cwd=W).decode('utf-8').strip()
BASE=g('rev-parse','HEAD');assert BASE=='c90a2ab6542e645a1d02e4c91eb1eac6960df285' and not g('status','--porcelain')
text=(W/F).read_text(encoding='utf-8');supplier=subprocess.check_output(['git','show',f'{BASE}:{S}'],cwd=W).decode('utf-8')
module=ast.parse(supplier);main=next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=='main');wrapper=next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=='_wrapper');error=next(n for n in module.body if isinstance(n,ast.ClassDef) and n.name=='ImageError')
main_code=ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),error,main],type_ignores=[]))
exec_env={'Path':Path,'sys':sys,'Sequence':object,'_ROLE_WORDS':2,'_WRAPPERS':{},'suppress':contextlib.suppress}
exec(compile(main_code,S,'exec'),exec_env)
calls=[];K=object()
exec_env.update(require_root=lambda:None,load_kernel=lambda:K)
def refuse_role(role):
    calls.append(('upstream_role',role))
    raise exec_env['ImageError']('declared missing role DATA')
def release(k,*,strict_modes_no):
    calls.append(('downstream_release',strict_modes_no))
    raise exec_env['ImageError']('declared refused release DATA')
def run(k,declarations,*,strict_modes_no,held):calls.append(('downstream_ssh',strict_modes_no,held))
exec_env.update(_role_live=refuse_role,release_services=release,run_services=run,_HELD_REFUSED='HELD_RELEASE_DECLARATION_REFUSED')
err=io.StringIO()
with contextlib.redirect_stderr(err):before=exec_env['main'](('--serve',))
assert before==78 and calls==[('upstream_role','vps')]
before_calls=list(calls);calls.clear()
def role_input(role):
    assert role=='vps';calls.append(('upstream_role_DATA',role))
    return SimpleNamespace(close=lambda:calls.append(('retire_role_DATA',role)))
exec_env['_role_live']=role_input
with contextlib.redirect_stderr(io.StringIO()):after=exec_env['main'](('--serve',))
assert after==0 and calls==[('upstream_role_DATA','vps'),('downstream_release',False),('downstream_ssh',False,'HELD_RELEASE_DECLARATION_REFUSED'),('retire_role_DATA','vps')]
cause={'grade':'HOST_EXACT_ORIGINAL_MAIN_AST_ON_DECLARED_SYNTHETIC_ROLE_RELEASE_PORTS_ONLY','source':BASE,'source_file':S,'source_sha256':hashlib.sha256(supplier.encode()).hexdigest(),'main_ast_sha256':hashlib.sha256(ast.dump(main,include_attributes=False).encode()).hexdigest(),'actual_native_failure':'Official unchanged cc445 source12 IMAGE release/wrapper cases fail before subject, source identical here except priorliteral/test repairs','measured_before':{'return':before,'calls':before_calls,'stderr':err.getvalue()},'measured_after_DECLARED_DATA_ONLY':{'return':after,'calls':calls},'scope':'No project imports/role files/Store/syscall/provider/permission/native proof. Existing release unit tests already explicitly DATA and fake Root/Kernel, but did not supply new upstream role metadata. Actual production role/custody guards unchanged.'}
(Q/'RELEASE_ROLE_ORIGINAL_CAUSE.json').write_text(json.dumps(cause,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
p=W/'docs/HANDOFF.md';ho=p.read_bytes();hf=ho.decode('utf-8');marker='## Now (current entries only)\n\n';assert hf.count(marker)==1
hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: CLAIM BEFORE EDIT Root test_image_release_coupling.py ONLY: measuredexactoriginalmain AST on declared unitDATA proves new upstream_role refusal returns78 before release/SSH unit subject; explicitDATA roleinput reaches originalrelease-refusal/SSH/retire andreturns0. Native official12failure evidence preserved; no role/native grant or productionguard change. Add explicit opt-inrolefixture tofour subjectfunctions ONLY, preserve alloriginaltestassertions/controls andactualnative roletests. Rule47samefix. Alltest/nativeafterUNRUN, Root0.\n',1)
assert p.read_bytes()==ho;p.write_text(hf,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim measured upstream role input repair for release tests'],['git','push','origin','codex/p6-private-vault-migration-source']]:subprocess.run(args,cwd=W,check=True)
claim=g('rev-parse','HEAD')
fixture='''
@pytest.fixture
def role_input_data(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Declared unit role input, not an IMAGE/native role ownership witness."""
    opened: list[object] = []
    closed: list[object] = []

    def live(role: str) -> SimpleNamespace:
        assert role == "vps"
        token = object()
        opened.append(token)
        return SimpleNamespace(close=lambda: closed.append(token))

    def require(k: object, role: str) -> None:
        assert k is K and role == "vps"

    monkeypatch.setattr(image, "_role_live", live)
    monkeypatch.setattr(image, "_require_live_role", require)
    yield
    assert closed == opened  # Only the simulated metadata lease, no native cleanup claim.

'''
new=text.replace('import subprocess\n','import subprocess\nfrom collections.abc import Iterator\n',1).replace('from pathlib import Path\n','from pathlib import Path\nfrom types import SimpleNamespace\n',1)
needle='@pytest.fixture\ndef installed(';assert new.count(needle)==1;new=new.replace(needle,fixture+'\n'+needle,1)
targets=['test_serve_keeps_ssh_and_names_the_held_state','test_any_release_refusal_keeps_ssh_and_names_the_refused_state','test_deeply_nested_receipt_is_a_closed_refusal_and_ssh_still_serves','test_wrapper_executes_only_the_selected_release']
for name in targets:
    needle='def '+name+'(\n';assert new.count(needle)==1
    new=new.replace(needle,needle+'    role_input_data: None,\n',1)
tree=ast.parse(new);oldtree=ast.parse(text)
oldnodes={n.name:n for n in oldtree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
newnodes={n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name!='role_input_data'}
assert set(oldnodes)==set(newnodes)
for name,node in newnodes.items():
    if name in targets:
        assert node.args.args[0].arg=='role_input_data';node.args.args=node.args.args[1:]
    assert ast.dump(node,include_attributes=False)==ast.dump(oldnodes[name],include_attributes=False),name
(W/F).write_text(new,encoding='utf-8',newline='\n')
lesson='  (47) A test isolating a downstream policy supplies newly mandatory upstream metadata explicitly and\n  proves the intended subject is reached. Synthetic role/account fixture input stays DATA, with its own\n  retirement assertion; it never relaxes product guards or counts as native role, permission or process proof.\n'
ap=W/'AGENTS.md';ao=ap.read_bytes();agents=ao.decode('utf-8');assert '(47)' not in agents
at=agents.index('- Live coordination between assistants',agents.index('  (44)'));agents=agents[:at]+lesson+agents[at:]
assert ap.read_bytes()==ao;ap.write_text(agents,encoding='utf-8',newline='\n')
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',F]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',F]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',F])]:
    run=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(Q/f'RELEASE_ROLE_{name.upper()}.log').write_text(run.stdout+run.stderr,encoding='utf-8');checks.append({'tool':name,'exit':run.returncode})
    if run.returncode:
        (Q/'RELEASE_ROLE_STATIC_FAILURE.json').write_text(json.dumps({'claim':claim,'checks':checks,'native':0,'state':'WIP/NOT_READY'},indent=2)+'\n',encoding='utf-8')
        raise SystemExit(name+' failed: preserve WIP; dependent sequence stopped')
proof={'source_base':BASE,'claim':claim,'cause_sha256':hashlib.sha256((Q/'RELEASE_ROLE_ORIGINAL_CAUSE.json').read_bytes()).hexdigest(),'test_sha256':hashlib.sha256((W/F).read_bytes()).hexdigest(),'statics':checks,'inverse':'Every original function AST exact after removing only new opt-in fixture argument from4; all assertions and original named controls retained. One new synthetic role fixture plus2stdlib imports, product unchanged.','native':'UNRUN, no native acceptance from host declared DATA','lesson47':lesson}
(Q/'RELEASE_ROLE_SOURCE_PROOF.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';ho=p.read_bytes();hf=ho.decode('utf-8');hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: Root release-role unitfixture source/staticsGREEN: onlyfour original testfunctions optinto declared roleDATA, everyoriginalbody/assertionAST exact, leaseDATAretirement checked, product/native role tests unchanged. Measuredoriginalmain hostDATA before78/nosubject after0/SSHsubject+leaseclose retained with honestgrade; actual12nativeafterUNRUN/defaultcurrentgates pending. Rule47samefix; Q root-image-fixtures/RELEASE_ROLE_SOURCE_PROOF.json.\n',1)
row='| TRAIN7 release-role unit input repair | Root01a187fc / win-naji / SAME142 | Original12 IMAGErelease/wrapper failures reach newmandatorynative-role boundary before DATA subject. Exactoriginalmain AST/declaredDATA before78after0+subject+retire measured; four functions optin newunit roleinput fixture, oldallassertion/functionbodies exact; actualproductionrole/UID/permissions unchanged. Current Ruff/format/mypyGREEN, nativeafterUNRUN/currentPG+affected/fulltrainOPEN, Rule47samefix. |'
lines=hf.splitlines();at=next(i for i,x in enumerate(lines) if x.startswith('| TRAIN7 original PR142 shell-prefix fixture remedy |'));lines.insert(at+1,row)
hf='\n'.join(lines)+'\n';assert p.read_bytes()==ho;p.write_text(hf,encoding='utf-8',newline='\n')
assert set(g('diff','--name-only').splitlines())=={F,'AGENTS.md','docs/HANDOFF.md'}
for args in [['git','diff','--check'],['git','add','--',F,'AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','test: declare upstream role metadata in release policy unit fixtures'],['git','push','origin','codex/p6-private-vault-migration-source']]:subprocess.run(args,cwd=W,check=True)
print(json.dumps({'source':g('rev-parse','HEAD'),'statics':checks,'native':'UNRUN'}))
