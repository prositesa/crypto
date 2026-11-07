from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-private-vault-migration-source'; Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-image-fixtures'
def git(*args): return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base=git('rev-parse','HEAD');assert base=='9ec477d4f367a96cb9a6d1cd2fb52eb0d5dfa6bf' and not git('status','--porcelain')
files=['tests/unit/deploy/test_entrypoint_static.py','tests/unit/deploy/test_wrappers_static.py']
old={f:(W/f).read_text(encoding='utf-8') for f in files}
suppliers=['deploy/router/entrypoint.sh','deploy/router/wrappers.sh','deploy/router/.dockerignore','deploy/router/Dockerfile']
data={f:subprocess.check_output(['git','show',f'{base}:{f}'],cwd=W) for f in suppliers}
entry=data[suppliers[0]].decode('utf-8'); wrapper=data[suppliers[1]].decode('utf-8')
key_copy='\nunset _trader_current _trader_next\n_trader_current=${TRADER_VAULT_KEY-}\n_trader_next=${TRADER_VAULT_KEY_NEXT-}\nunset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT\n'
assert entry.count(key_copy)==1
old_top=entry[:entry.index('# trader-vps entrypoint')]
assert '--prepare-role "$ROLE"' in old_top and '/usr/local/lib/trader-vps/supervisor_image.py' in old_top
unset_keys='unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT\n';assert wrapper.count(unset_keys)==1 and 'TRADER_VAULT_KEY' not in wrapper.replace(unset_keys,'',1)
allowed={x[1:] for x in data[suppliers[2]].decode('utf-8').splitlines() if x.startswith('!')}
original_set=next(n for n in ast.walk(ast.parse(old[files[0]])) if isinstance(n,ast.Set) and any(isinstance(x,ast.Constant) and x.value=='safe-box-wheels/safebox.lock' for x in n.elts))
original_allowed={x.value for x in original_set.elts};added=allowed-original_allowed
assert added=={'core-builder-subsets.json','sbox-bootstrap/','sbox-bootstrap/source.json','sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl'} and original_allowed<=allowed
cause={'base':base,'grade':'ACTUAL_NATIVE_FAILURES_PLUS_EXACT_SOURCE_SLICE_AND_CENSUS','supplier_sha256':{f:hashlib.sha256(b).hexdigest() for f,b in data.items()},'entrypoint':{'fd3_subject':'Original native dash key-copy/unset/sanitizer/heredoc FIFO and child env only, NOT native role initialization','old_slice_wrong_scope':'Includes new mandatory external role preparer, unavailable in synthetic container; real original native logs exit78 before subject','key_copy_unique':True,'four_fixed_context_additions':sorted(added)},'wrapper':'Original one exact unset of inherited keys is sanitation not shell key handling. Every other mention must still refuse.','unchanged':'All product bytes, original test params/refusal/FIFO/env/output assertions. Bootstrap missing is separate runner defect, doc test train replacement separate.'}
(Q/'ENTRY_WRAPPER_MEASURED_CAUSE.json').write_text(json.dumps(cause,indent=2)+'\n',encoding='utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
def handoff(answer,row=None):
    p=W/'docs/HANDOFF.md';prior=p.read_bytes();text=prior.decode('utf-8');marker='## Now (current entries only)\n\n';assert text.count(marker)==1;text=text.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: '+answer+'\n',1)
    if row:
        lines=text.splitlines();at=next(i for i,x in enumerate(lines) if x.startswith('| TRAIN7 read-only control contract fixtures |'));lines.insert(at+1,row);text='\n'.join(lines)+'\n'
    assert p.read_bytes()==prior;p.write_text(text,encoding='utf-8',newline='\n')
def commit(msg,paths):
    for command in [['git','diff','--check'],['git','add','--',*paths],['git','commit','-m',msg],['git','push','origin','codex/p6-private-vault-migration-source']]:subprocess.run(command,cwd=W,check=True)
handoff('CLAIM BEFORE EDIT originalentryFD3/copycensus4 +wrapperunset1 testfixtures ONLY. Extract exactunique complete original four key-copy/unset builtincommands instead of running unrelated new externalrolepreparer in declaredDATA transporttest; every original3params/FIFO/env/hash/output oracle held. Add4exact admitted context names plus re-exclusion assertion, no wildcardexpansion. Wrapper requires exactlyONE literal unset then bans everyotherkey mention. Product/role/native tests unchanged. Bootstrapmissing &docreplacement separateOPEN; Rule44/47 applies, native0.')
commit('docs: claim measured entrypoint and wrapper fixture boundaries',['docs/HANDOFF.md'])
new=dict(old);f=files[0]
a='        "safe-box-wheels/safebox.lock",\n    }\n'
b='        "safe-box-wheels/safebox.lock",\n        "core-builder-subsets.json",\n        "sbox-bootstrap/",\n        "sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl",\n        "sbox-bootstrap/source.json",\n    }\n    assert "sbox-bootstrap/*" in ignore\n'
assert new[f].count(a)==1;new[f]=new[f].replace(a,b,1)
c='    top = entry[: entry.index("# trader-vps entrypoint")]\n'
d='    # Synthetic fd3 transport DATA does not initialize a native role or IMAGE.\n    key_copy = (\n        "\\nunset _trader_current _trader_next\\n"\n        "_trader_current=${TRADER_VAULT_KEY-}\\n"\n        "_trader_next=${TRADER_VAULT_KEY_NEXT-}\\n"\n        "unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT\\n"\n    )\n    assert entry.count(key_copy) == 1\n    start = entry.index(key_copy)\n    top = entry[start : start + len(key_copy)]\n'
assert new[f].count(c)==1;new[f]=new[f].replace(c,d,1)
assert ast.dump(ast.parse(new[f].replace(b,a,1).replace(d,c,1)),include_attributes=False)==ast.dump(ast.parse(old[f]),include_attributes=False)
f=files[1];a='    assert "TRADER_VAULT_KEY" not in text\n';b='    unset_keys = "unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT\\n"\n    assert text.count(unset_keys) == 1\n    assert "TRADER_VAULT_KEY" not in text.replace(unset_keys, "", 1)\n'
assert new[f].count(a)==1;new[f]=new[f].replace(a,b,1)
assert ast.dump(ast.parse(new[f].replace(b,a,1)),include_attributes=False)==ast.dump(ast.parse(old[f]),include_attributes=False)
for f,text in new.items():(W/f).write_text(text,encoding='utf-8',newline='\n')
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*files]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*files]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',*files])]:
    r=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(Q/f'ENTRY_WRAPPER_{name.upper()}.log').write_text(r.stdout+r.stderr,encoding='utf-8');checks.append({'tool':name,'exit':r.returncode});assert r.returncode==0,(name,r.stdout,r.stderr)
proof={'base':base,'checks':checks,'test_sha256':{f:hashlib.sha256((W/f).read_bytes()).hexdigest() for f in files},'inverse':'Both whole module ASTs exact after inverse declared slice/census/unset sanitation assertions; all original params and subject/output oracles remain. All products exact.','native':'Original5 afterUNRUN; separate bootstrap absent/doc replacement/production STOP defect OPEN.'}
(Q/'ENTRY_WRAPPER_SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
handoff('Root entry/wrapper5source repaired: exactunique originalkey-copycommands DATA slice, exact4closed context leaves +re-exclusion, wrapper exactlyONEunset andzerootherkeymentions. WholemoduleinverseAST alloldparams/FIFO/env/hash/output/refusal preserved; ALLproduct bytes unchanged. Ruff/format/mypy2GREEN, nativeafterUNRUN. Bootstraprunnerfilter +docreplacement +actualSTOPdefect remainOPEN.', '| TRAIN7 entrypoint and wrapper fixture boundary | Root01a187fc personally / win-naji / SAME142 | Measured source5 repairs only: exact original complete key transport DATA slice; exact4 new closed IMAGE context names/re-exclusion; wrapper one literal unset with allotherkeymentions refused. No product change, alloriginal params/oracles held; Ruff/format/mypy2GREEN, nativeafterUNRUN. Separate bootstrap missing/doc/native500msSTOP remainOPEN. |')
commit('test: preserve entrypoint transport and strict wrapper sanitation subjects',[*files,'docs/HANDOFF.md'])
print(json.dumps({'head':git('rev-parse','HEAD'),'checks':checks,'native':'UNRUN'}))
