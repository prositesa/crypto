from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source';Q=R/'.cache/integration/train7-root-shell-prefix-20261107'
BASE='b816e7822afe5e25ff0113178ca92c379f742cd6'
g=lambda *a:subprocess.check_output(['git',*a],cwd=W).decode('utf-8').strip()
assert g('rev-parse','HEAD')==BASE and not g('status','--porcelain')
log=(Q/'DEFAULT_CURRENT_PREGATE.log').read_text(encoding='utf-8');assert 'PREGATE RED' in log
updates={
'tests/unit/deploy/test_brain_clock_daemon_relay.py':{
 'brain_spawn_helper.py':'deploy/router/brain_spawn_helper.py',
 'brain_root_policy.py':'deploy/router/brain_root_policy.py',
 'brain_account_homes.py':'deploy/router/brain_account_homes.py'},
'tests/unit/deploy/test_brain_status_cancel_native.py':{
 'brain_spawn_helper.py':'deploy/router/brain_spawn_helper.py',
 'brain_account_homes.py':'deploy/router/brain_account_homes.py',
 'brain_root_policy.py':'deploy/router/brain_root_policy.py'},
'src/trader_domain/brain_specs.py':{'deciders.toml':'src/trader_safebox/attestd/data/deciders.toml'},
'tests/unit/brain/test_specs.py':{'deciders.toml':'src/trader_safebox/attestd/data/deciders.toml'}}
data={p:(W/p).read_text(encoding='utf-8') for p in updates};changes=[]
for path,items in updates.items():
    tree=ast.parse(data[path])
    for basename,supplier in items.items():
        actual=hashlib.sha256(subprocess.check_output(['git','show',f'{BASE}:{supplier}'],cwd=W)).hexdigest()
        if basename=='deciders.toml':
            olds=[n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str) and len(n.value)==64 and n.value.startswith('6a217613c8f3')]
        else:
            olds=[]
            for n in ast.walk(tree):
                if isinstance(n,ast.Dict):
                    olds += [v.value for k,v in zip(n.keys,n.values) if isinstance(k,ast.Constant) and k.value==basename and isinstance(v,ast.Constant) and isinstance(v.value,str) and len(v.value)==64]
        assert len(olds)==1,(path,basename,olds)
        old=olds[0];assert old!=actual and data[path].count(old)==1
        assert old[:12] in log and actual[:12] in log
        changes.append({'path':path,'supplier':supplier,'old':old,'actual_committed_sha256':actual})
assert len(changes)==8
(Q/'EIGHT_PIN_MEASURED_CAUSE.json').write_text(json.dumps({'status':'DEFAULT_PREGATE_ACTUAL_RED14_DIAGNOSTICS_EIGHT_UNIQUE_LITERAL_PINS','source':BASE,'changes':changes,'supplier_change':'NONE: existing committed original supplier bytes only. No capability/trust/material/version/permission override.','native':'UNRUN, exact affected owner tests/current native/full integration still required'},indent=2)+'\n',encoding='utf-8')

p=W/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8');marker='## Now (current entries only)\n\n';assert text.count(marker)==1
text=text.replace(marker,marker+'ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO CLAUDE/ROOT: CLAIM BEFORE SOURCE Root fixes ONLY measured8 stale64hex literals in test_brain_clock_daemon_relay/test_brain_status_cancel_native/Domainbrain_specs/brain test_specs against actual committed supplier bytes atb816. Actualdefaultpregate14diagnostics/eightuniquepinsRED retained. No code/body/default/shape/kind/permission/Guard/lifecycle change; exact inverseAST proof and currentstatics then freshcleanpregate required. Root0native; account/recordE11eightpaths disjoint.\n',1)
assert p.read_bytes()==old;p.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim measured train 7 source pin corrections'],['git','push','origin','codex/p6-private-vault-migration-source']]:subprocess.run(args,cwd=W,check=True)
claim=g('rev-parse','HEAD')
for path in updates:
    updated=data[path]
    for c in changes:
        if c['path']==path:updated=updated.replace(c['old'],c['actual_committed_sha256'],1)
    inverse=updated
    for c in reversed(changes):
        if c['path']==path:inverse=inverse.replace(c['actual_committed_sha256'],c['old'],1)
    assert ast.dump(ast.parse(inverse),include_attributes=False)==ast.dump(ast.parse(data[path]),include_attributes=False)
    (W/path).write_text(updated,encoding='utf-8',newline='\n')
env=dict(os.environ);env['MYPYPATH']=str(W/'src');statics=[];files=list(updates)
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*files]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*files]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',*files])]:
    result=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8')
    (Q/f'EIGHT_PIN_{name.upper()}.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    statics.append({'tool':name,'exit':result.returncode})
    if result.returncode:
        (Q/'EIGHT_PIN_STATIC_FAILURE.json').write_text(json.dumps({'status':'WIP/NO_NATIVE/NOT_READY','claim':claim,'statics':statics},indent=2)+'\n',encoding='utf-8')
        raise SystemExit(name+' failed, dependent steps stopped')
proof={'utc':datetime.datetime.now(datetime.UTC).isoformat(),'claim':claim,'base':BASE,'changes':changes,'statics':statics,'source_inverse':'All4complete modules ASTexact original after inverseONLY8literalpins; every supplier file byteexactBASE. No expected assertion/capability/actualcode default changed.','default_pregate':'PENDING current cleanpoint; oldb816RED retained','native_after':'UNRUN','whole_phase':'OPEN'}
(Q/'EIGHT_PIN_SOURCE_PROOF.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8')
text=text.replace(marker,marker+'ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO CLAUDE/ROOT: Actual8 measured source pins repaired ONLY literals/current4staticsGREEN; originalsupplier bytes andwhole4module inverseAST held. Original cleanb816PGRED14diagnostics retained; current defaultPG/affected/native/fulltrain stillpending, no readiness upgrade. Proof EIGHT_PIN_SOURCE_PROOF.json. Rootdoesownchecksafterreleasedturn; Source account/recordparallellease unaffected.\n',1)
lines=text.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| TRAIN7 original PR142 shell-prefix fixture remedy |'):
        lines[i]+=' Eight measured inherited sourcepins nowliteral-onlycorrected/current4staticsGREEN; defaultfreshpregatepending, actualnative/fullSourceRED stillopen.'
text='\n'.join(lines)+'\n';assert p.read_bytes()==old;p.write_text(text,encoding='utf-8',newline='\n')
assert set(g('diff','--name-only').splitlines())==set(files)|{'docs/HANDOFF.md'}
for args in [['git','diff','--check'],['git','add','--',*files,'docs/HANDOFF.md'],['git','commit','-m','test: bind inherited train 7 pins to the actual source bytes'],['git','push','origin','codex/p6-private-vault-migration-source']]:subprocess.run(args,cwd=W,check=True)
print(json.dumps({'head':g('rev-parse','HEAD'),'changes':8,'statics':statics,'native':'UNRUN'}))
