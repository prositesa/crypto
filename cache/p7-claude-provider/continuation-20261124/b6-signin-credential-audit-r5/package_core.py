import ast,difflib,hashlib,json,subprocess
from pathlib import Path
H=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/b6-signin-credential-audit-r5')
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
base=json.loads((H/'BASE-PINS.json').read_text());bp=Path(base['temporary_static_pin']);assert sha(bp.read_bytes())==base['sha256']
for name,row in base['source'].items():assert sha((bp.parent/'shadow'/name).read_bytes())==row['sha256'],name
stat=json.loads((H/'STATIC.json').read_text());assert stat['verdict']=='GREEN'
rows=[];parts=[];held={};proof=H/'apply-proof-r2';proof.mkdir(exist_ok=False)
for name,row in stat['source'].items():
 after=(H/'source'/name).read_bytes();assert sha(after)==row['sha256'];p=H/'before'/name;before=p.read_bytes() if p.exists() else b'';new=not p.exists()
 rows.append({'path':name,'new_file':new,'before_sha256':None if new else sha(before),'after_sha256':sha(after),'before_blob':'0'*40 if new else blob(before),'after_blob':blob(after),'bytes':len(after)})
 if not new:
  out=proof/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(before)
  def nodes(b):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(b).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
  old,now=nodes(before),nodes(after);held[name]={'unchanged_named_nodes':[k for k in old if old[k]==now.get(k)],'changed_named_nodes':[k for k in old if old[k]!=now.get(k)],'new_named_nodes':[k for k in now if k not in old]}
 head=f'diff --git a/{name} b/{name}\n'+('new file mode 100644\n' if new else '')+f'index {"0"*40 if new else blob(before)}..{blob(after)}'+('' if new else ' 100644')+'\n'
 parts.append(head+''.join(difflib.unified_diff(before.decode().splitlines(keepends=True),after.decode().splitlines(keepends=True),fromfile='/dev/null' if new else 'a/'+name,tofile='b/'+name)))
patch=H/'R5.full-index.patch';patch.write_text(''.join(parts),encoding='utf-8',newline='\n');commands=[]
def run(args):
 args=['git','-c','core.autocrlf=false',*args];r=subprocess.run(args,cwd=proof,capture_output=True);commands.append({'command':args,'exit':r.returncode,'stdout':r.stdout.decode(),'stderr':r.stderr.decode()});assert r.returncode==0,commands[-1]
run(['init','--quiet']);run(['apply','--check',str(patch)]);run(['apply',str(patch)])
for row in rows:assert (proof/row['path']).read_bytes()==(H/'source'/row['path']).read_bytes(),row['path']
run(['apply','--reverse','--check',str(patch)])
(H/'APPLY.json').write_text(json.dumps({'format':'p7.r5.apply-byte.v1','commands':commands,'applied_paths':len(rows),'byte_exact':True,'inverse_check':True,'inverse_mutation':'NOT_EXECUTED: inverse application would delete new files; deletion prohibition preserved','first_attempt':{'directory':'apply-proof-r1','cause':'inherited core.autocrlf=true converted all outputs to CRLF','source_bytes_held':True,'retained_without_deletion':True}},indent=2)+'\n')
(H/'AST-HELD.json').write_text(json.dumps(held,indent=2)+'\n');(H/'SOURCE-ROWS.json').write_text(json.dumps(rows,indent=2)+'\n')
contracts=['src/trader_harness/supervisor/control_worker.py','src/trader_safebox/attestd/signin.py','src/trader_safebox/attestd/protocol.py','src/trader_safebox/attestd/server.py','src/trader_safebox/attestd/execution.py','src/trader_safebox/attestd/helper_client.py','src/trader_safebox/attestd/spawn_profile.py','src/trader_safebox/attestd/slots.py','src/trader_safebox/attestd/data/deciders.toml','deploy/router/brain_spawn_helper.py','deploy/router/brain_root_policy.py','scripts/linux_trade_portal_data.py','tests/safebox/attestd/test_signin.py','tests/safebox/attestd/test_signin_protocol.py','tests/safebox/attestd/test_signin_server.py',*[f'tests/fixtures/brain/claude_cli/login/{x}.json' for x in ('l01-paste-code-screen','l02-look-alike-host','l11-english-pw-prompt','l20-success-line')]]
pins=[]
for name in contracts:
 p=H/'shadow'/name;assert p.is_file(),name;pins.append({'path':name,'sha256':sha(p.read_bytes()),'bytes':p.stat().st_size})
(H/'CONSUMERS.json').write_text(json.dumps({'format':'p7.r5.actual-consumer-pins.v1','base_product':'e191dd12a31089c465ce56c54016e378a58c9b56','effective_context':'pinned R234 plus R5 delta','contracts':pins,'fixture_sha256':sha((H/'source/tests/unit/deploy/test_brain_spawn_helper.py').read_bytes()),'export_and_gate_required_inputs':True,'default_root_seconds':180},indent=2)+'\n')
print(json.dumps({'paths':len(rows),'apply':'GREEN','inverse_check':'GREEN','contracts':len(pins)}))
