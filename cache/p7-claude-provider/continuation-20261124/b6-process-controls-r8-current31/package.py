import ast,difflib,hashlib,json,os,subprocess
from pathlib import Path
r=Path(r'C:/Users/NSDAA/CRYPTO');h=r/'.cache/p7-claude-provider/continuation-20261124/b6-process-controls-r8-current31';base='24aff872867c54de2dac716a019acb1b28ce0272';report=json.loads((h/'STATIC.json').read_text());assert report['verdict']=='GREEN';sha=lambda b:hashlib.sha256(b).hexdigest();blob=lambda b:hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest();rows=[];forward=[];inverse=[];held={}
proof=h/'apply-proof';proof.mkdir()
def patch(name,left,right,new=False,removed=False):
 head=f'diff --git a/{name} b/{name}\n'+('new file mode 100644\n' if new else 'deleted file mode 100644\n' if removed else '')+f'index {"0"*40 if new else blob(left)}..{"0"*40 if removed else blob(right)}'+('' if new or removed else ' 100644')+'\n'
 return head+''.join(difflib.unified_diff(left.decode().splitlines(keepends=True),right.decode().splitlines(keepends=True),fromfile='/dev/null' if new else 'a/'+name,tofile='/dev/null' if removed else 'b/'+name))
for name,check in report['source'].items():
 after=(h/'source'/name).read_bytes();assert sha(after)==check['sha256'];p=h/'before'/name;new=not p.exists();before=b'' if new else p.read_bytes();rows.append({'path':name,'new_file':new,'before_sha256':None if new else sha(before),'after_sha256':sha(after),'before_blob':None if new else blob(before),'after_blob':blob(after),'bytes':len(after)})
 forward.append(patch(name,before,after,new=new));inverse.append(patch(name,after,before,removed=new))
 if not new:
  out=proof/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(before)
  get=lambda raw:{n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
  old,now=get(before),get(after);held[name]={'unchanged_named_nodes':[name for name in old if old[name]==now.get(name)],'changed_named_nodes':[name for name in old if old[name]!=now.get(name)],'removed_named_nodes':[name for name in old if name not in now],'new_named_nodes':[name for name in now if name not in old]};assert not held[name]['removed_named_nodes']
(h/'R8.full-index.patch').write_text(''.join(forward),encoding='utf-8',newline='\n');(h/'R8.inverse.patch').write_text(''.join(inverse),encoding='utf-8',newline='\n');commands=[]
def git(args):
 cmd=['git','-c','core.autocrlf=false',*args];q=subprocess.run(cmd,cwd=proof,capture_output=True);commands.append({'command':cmd,'exit':q.returncode,'stdout':q.stdout.decode(),'stderr':q.stderr.decode()});assert q.returncode==0,commands[-1];return q.stdout

git(['init','--quiet']);git(['add','--','.']);before_tree=git(['write-tree']).decode().strip();git(['apply','--check','--index',str(h/'R8.full-index.patch')]);git(['apply','--index',str(h/'R8.full-index.patch')])
for row in rows:assert (proof/row['path']).read_bytes()==(h/'source'/row['path']).read_bytes()
after_tree=git(['write-tree']).decode().strip();git(['apply','--reverse','--cached','--check',str(h/'R8.full-index.patch')]);git(['apply','--reverse','--cached',str(h/'R8.full-index.patch')]);inverse_tree=git(['write-tree']).decode().strip();assert inverse_tree==before_tree
for row in rows:
 assert (proof/row['path']).read_bytes()==(h/'source'/row['path']).read_bytes()
 if not row['new_file']:assert git(['show',':'+row['path']])==(h/'before'/row['path']).read_bytes()
(h/'SOURCE-ROWS.json').write_text(json.dumps(rows,indent=2)+'\n');(h/'AST-HELD.json').write_text(json.dumps(held,indent=2)+'\n');(h/'APPLY-INVERSE.json').write_text(json.dumps({'format':'p7.b6.r8.apply-inverse-index-byte.v1','commands':commands,'paths':len(rows),'forward_worktree_bytes_exact':True,'before_index_tree':before_tree,'after_index_tree':after_tree,'inverse_index_tree':inverse_tree,'inverse_index_bytes_exact':True,'worktree_files_all_preserved_after_inverse':True,'filesystem_deletions':0},indent=2)+'\n')
# Original code/behavior/budget and API inputs stay exact actual5f bytes.
inputs=['deploy/router/brain_spawn_helper.py','deploy/router/brain_root_policy.py','src/trader_safebox/attestd/execution.py','src/trader_safebox/attestd/drain.py','src/trader_safebox/attestd/server.py','src/trader_safebox/attestd/output.py','src/trader_safebox/attestd/reply.py','src/trader_safebox/attestd/helper_client.py','src/trader_safebox/attestd/spawn_profile.py','src/trader_safebox/attestd/data/deciders.toml','src/trader_harness/supervisor/runner.py','src/trader_harness/supervisor/attest_client.py','src/trader_harness/supervisor/attest_output.py','src/trader_harness/supervisor/attest_result.py','tests/unit/brain/fakecli/__init__.py','tests/unit/brain/fakecli/fake_cli.py','tests/unit/brain/fakecli/behaviours.json','tests/unit/deploy/brain_call_scenarios.py','tests/unit/deploy/brain_special_process.py','tests/unit/deploy/brain_security_controls.py','tests/unit/deploy/brain_signin_controls.py','tests/fixtures/brain/claude_cli/s01-schema-valid.json','tests/fixtures/brain/claude_cli/s21-output-cap.json']
pins=[]
for name in inputs:
 raw=(h/'shadow'/name).read_bytes();q=subprocess.run(['git','show',base+':'+name],cwd=r,capture_output=True);assert q.returncode==0 and q.stdout==raw,name;pins.append({'path':name,'sha256':sha(raw),'bytes':len(raw),'actual5f_byte_held':True})
functions={
'deploy/router/brain_spawn_helper.py':['_monitor','_terminate','_finish_stage','_sweep_orphans','_signal_orphan','_reap_uid','_kill_uid','_proc_identity'],
'src/trader_safebox/attestd/execution.py':['HelperExecution'],
'src/trader_safebox/attestd/drain.py':['_PipePair','drain_owned_pipes'],
'src/trader_safebox/attestd/server.py':['AttestServer','ExecutedCall'],
'src/trader_harness/supervisor/attest_output.py':['read_sealed'],
'src/trader_harness/supervisor/attest_result.py':['result_from_output'],
 'tests/unit/brain/fakecli/fake_cli.py':['_grandchild','_flood','main']}
anchors=[]
for name,wanted in functions.items():
 tree=ast.parse((h/'shadow'/name).read_bytes())
 for key in wanted:
  node=next(n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==key);anchors.append({'path':name,'consumer':key,'line':node.lineno,'AST_sha256':sha(ast.dump(node,include_attributes=False).encode())})
(h/'CONSUMERS.json').write_text(json.dumps({'base':base,'inputs':pins,'original_consumer_anchors':anchors,'root_default_seconds':180,'TERM_GRACE_NS':5000000000,'stderr_cap_bytes':262144,'stderr_configured_attempt_bytes':10485760,'generic_behaviours_and_fake_code_changed':False,'product_or_IMAGE_source_changed':False},indent=2)+'\n')
# Prepared behavior mutant only: no helper source file is written or executed.
original=(h/'shadow/deploy/router/brain_spawn_helper.py').read_bytes();text=original.decode();a=text.index('def _finish_stage(');b=text.index('def _completed_control_input(',a);part=text[a:b];assert part.count('_sweep_orphans(uid, clock)')==1;mutant=(text[:a]+part.replace('_sweep_orphans(uid, clock)','_reap_uid(uid)',1)+text[b:]).encode();ast.parse(mutant);(h/'prepared-skip-orphan-sweep.patch').write_text(patch('deploy/router/brain_spawn_helper.py',original,mutant),encoding='utf-8',newline='\n')
(h/'PREPARED-MUTANT.json').write_text(json.dumps({'state':'PREPARED_UNRUN_NEVER_MERGE','path':'deploy/router/brain_spawn_helper.py','function':'_finish_stage','change':'replace original sweep/kill/reap with reap-only; living setsid grandchild survives','before_sha256':sha(original),'proposed_after_sha256':sha(mutant),'expected_genuine_failure':'verify_final_orphan observes actual still-existing grandchild after helper completion, before callback-presence assertions','actual_source_written':False,'runtime_executed':False,'native_precondition':'Owner must supply official derivative source/image pins; source/hash refusal is not a causal behavior result','original_root_containment_and_cleanup_held':True},indent=2)+'\n')
print(json.dumps({'source_paths':len(rows),'apply':'BYTE_EXACT','inverse_index':'BYTE_EXACT','deletions':0,'consumer_pins':len(pins),'anchors':len(anchors)}))
