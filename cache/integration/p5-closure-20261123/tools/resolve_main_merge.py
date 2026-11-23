"""Resolve measured main/P5 conflicts explicitly, preserving original Git inputs in evidence."""
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

repo=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canonical=Path('C:/Users/NSDAA/CRYPTO')
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],check=True,env=env,capture_output=True,text=True,encoding='utf-8').stdout
paths=git('diff','--name-only','--diff-filter=U').splitlines()
assert len(paths)==22
evidence=canonical/'.cache/integration/p5-closure-20261123/main-merge'
evidence.mkdir(exist_ok=True)
decisions={
 'AGENTS.md':'main',
 'docs/HANDOFF.md':'main',
 'docs/evidence/phase-5/report.md':'ours',
 'docs/spec/readme-answers.md':'both-main-first',
 'scripts/linux_gate.py':'ours',
 'scripts/linux_si9_root_control.py':['main','ours'],
 'src/trader/store/runtime.py':'ours',
 'src/trader/sys/service/admin_composition.py':'ours',
 'src/trader/sys/service/app.py':['ours','ours','ours','main'],
 'src/trader/sys/service/control_fallback_codec.py':'main',
 'src/trader_safebox/data/MANIFEST.toml':'main',
 'tests/unit/brain/test_admin.py':'main',
 'tests/unit/deploy/test_brain_clock_daemon_relay.py':'main',
 'tests/unit/deploy/test_brain_status_cancel_native.py':'main',
 'tests/unit/scaffold/test_linux_gate.py':'both-ours-first',
 'tests/unit/scaffold/test_linux_si9_root_control.py':'both-main-first',
 'tests/unit/service/test_admin_composition.py':'ours',
 'tests/unit/service/test_admin_live_status.py':'ours',
 'tests/unit/service/test_app.py':['ours','ours','ours','ours','main','ours'],
 'tests/unit/service/test_control_fallback_codec.py':'main',
 'tests/unit/service/test_control_runtime.py':'main',
}
def stage(name,n): return git('show',f':{n}:{name}')
before_heads={'ours':git('rev-parse','HEAD').strip(),'main':git('rev-parse','MERGE_HEAD').strip()}
records=[]
for name in paths:
    before=(repo/name).read_text(encoding='utf-8')
    ours,main=stage(name,2),stage(name,3)
    target=evidence/name
    target.parent.mkdir(parents=True,exist_ok=True)
    target.with_suffix(target.suffix+'.ours').write_text(ours,encoding='utf-8',newline='')
    target.with_suffix(target.suffix+'.main').write_text(main,encoding='utf-8',newline='')
    if name in ('AGENTS.md','docs/HANDOFF.md'):
        result=main
    elif name=='docs/spec/mistakes-ledger.md':
        # Keep the entire current main ledger byte-for-byte as a prefix. Bring forward every
        # carrier paragraph absent from it; never discard main's lessons in an add/add conflict.
        blocks=[p for p in ours.split('\n\n') if p.strip() and p not in main]
        result=main.rstrip('\n')+'\n\n## P5 carrier lessons retained during current-main integration (2026-11-23)\n\n'
        result+='SIMPLIFY-SELF-TAMPER-FENCES-20261119 and the sentence-level supersede table apply to these retained historical entries.\n\n'
        result+='\n\n'.join(blocks)+'\n'
    else:
        lines=before.splitlines(keepends=True)
        out=[]
        i=0
        count=0
        policy=decisions[name]
        while i<len(lines):
            if not lines[i].startswith('<<<<<<<'):
                out.append(lines[i]);i+=1;continue
            j=next(j for j in range(i+1,len(lines)) if lines[j].rstrip('\r\n')=='=======')
            k=next(k for k in range(j+1,len(lines)) if lines[k].startswith('>>>>>>>'))
            a,b=''.join(lines[i+1:j]),''.join(lines[j+1:k])
            choice=policy[count] if isinstance(policy,list) else policy
            if choice=='ours': out.append(a)
            elif choice=='main': out.append(b)
            elif choice=='both-main-first': out.extend((b,'\n',a))
            elif choice=='both-ours-first': out.extend((a,'\n',b))
            else: raise AssertionError(choice)
            count+=1;i=k+1
        if isinstance(policy,list): assert count==len(policy)
        result=''.join(out)
    assert not re.search(r'^(<<<<<<<|=======|>>>>>>>)',result,re.M),name
    with (repo/name).open('w',encoding='utf-8',newline='') as output: output.write(result)
    records.append({'path':name,'strategy':decisions.get(name,'main-prefix-plus-missing-carrier-paragraphs'),'ours_sha256':hashlib.sha256(ours.encode()).hexdigest(),'main_sha256':hashlib.sha256(main.encode()).hexdigest()})

# The latest main STATUS fixture already provisions the actual listener category and role
# DATA. Keep it and remove the superseded extra status-directory construction call/imports.
path=repo/'tests/unit/brain/test_admin.py'
text=path.read_text(encoding='utf-8')
text=text.replace('        _status_listener_role_data(account_context_files, monkeypatch)\n','')
text=text.replace('from trader.sys.service import app, brain, brain_status_listener, brain_status_rpc, server\n','from trader.sys.service import app, brain, server\n')
text=text.replace('from tests.unit.service.test_brain_account_context import (\n    files as account_context_files,  # noqa: F401 -- Non-autouse actual-files DATA fixture.\n)\n','')
path.write_text(text,encoding='utf-8',newline='')

# Main's child ownership now reads native proc PPID/birth, rather than the replaced task/children
# string. Retire only that old parser fixture; keep UTF8 Uid controls plus main native census tests.
path=repo/'tests/unit/scaffold/test_linux_si9_root_control.py'
text=path.read_text(encoding='utf-8')
tree=ast.parse(text)
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_role_children_keeps_ascii_pid_grammar')
start=min([node.lineno,*[d.lineno for d in node.decorator_list]])-1
lines=text.splitlines(keepends=True)
del lines[start:node.end_lineno]
path.write_text(''.join(lines),encoding='utf-8',newline='')

# Pins follow the actual merged source bytes, including any non-conflicting combined changes.
for name in ('tests/unit/deploy/test_brain_clock_daemon_relay.py','tests/unit/deploy/test_brain_status_cancel_native.py'):
    path=repo/name
    text=path.read_text(encoding='utf-8')
    for filename in ('brain_clock_probe.py','brain_root_policy.py'):
        digest=hashlib.sha256((repo/'deploy/router'/filename).read_bytes()).hexdigest()
        text,n=re.subn(r'("'+re.escape(filename)+r'": ")[0-9a-f]{64}("[,])',lambda m:m[1]+digest+m[2],text)
        assert n==1
    if name.endswith('test_brain_clock_daemon_relay.py'):
        digest=hashlib.sha256((repo/'deploy/router/supervisor.py').read_bytes()).hexdigest()
        text,n=re.subn(r'(_KERNEL_SHA = ")[0-9a-f]{64}(")',lambda m:m[1]+digest+m[2],text)
        assert n==1
    path.write_text(text,encoding='utf-8',newline='')

# All merged Python must parse and have no duplicate module declarations after hunk integration.
for name in paths:
    if name.endswith('.py'):
        tree=ast.parse((repo/name).read_text(encoding='utf-8'))
        names=[n.name for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))]
        assert len(names)==len(set(names)),(name,'duplicate declaration')
manifest={'utc':datetime.now(timezone.utc).isoformat(),'heads':before_heads,'conflicts':records,'qualification':'UNRUN; merge not committed until pins/docs and static review complete'}
(evidence/'resolution.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('Resolved',len(paths),'measured conflict paths; originals and decisions saved',evidence)
