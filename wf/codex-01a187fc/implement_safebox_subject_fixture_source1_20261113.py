from pathlib import Path
import ast,hashlib,json
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'root-rpc-observation-qualification-v1/subject-fixture-repair-v1'
name='tests/safebox/attestd/test_current_status_native_execution.py';p=W/name
sha=lambda value:hashlib.sha256(value).hexdigest();before=p.read_bytes()
assert sha(before)=='1ec76fa014308d637ef881fa93338b68d10a943514ba1dc4916d2ba717cd8e33'
claim_path=B/'root-rpc-observation-qualification-v1/subject-fixture-claim-v1/CLAIM.json';claim=json.loads(claim_path.read_text(encoding='utf-8'));print('CLAIM',json.dumps(claim,indent=2))
assert not E.exists();E.mkdir();(E/'BEFORE.py').write_bytes(before)
text=before.decode('utf-8');tree=ast.parse(text)
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup')
old=ast.get_source_segment(text,fn);new=old
removed='            rig.pipes.helper.frame_timeout_ms = 50\n';assert new.count(removed)==1;new=new.replace(removed,'',1)
anchor='''                        await rig.service.execute(rig.profile, rig.check, cancel)
                    assert type(caught.value) is not CurrentStatusDeniedError'''
replacement='''                        await rig.service.execute(rig.profile, rig.check, cancel)
                    assert rig.granted.is_set()
                    assert type(rig.pipes.native) is transport.HelperSession
                    assert len(rig.requests) == 1
                    assert type(caught.value) is not CurrentStatusDeniedError'''
assert new.count(anchor)==1;new=new.replace(anchor,replacement,1);assert text.count(old)==1
text=text.replace(old,new,1);after=text.encode('utf-8');ast.parse(text);assert p.read_bytes()==before;p.write_bytes(after)
(E/'AFTER_INITIAL.py').write_bytes(after)
(E/'IMPLEMENTATION.json').write_text(json.dumps({'before_sha256':sha(before),'after_initial_sha256':sha(after),'claim_commit':'0939ac8d20b37892caf795695dd24de8a9d3db89','claim_sha256':sha(claim_path.read_bytes()),'scope':'remove only frame50 override; retain original constructor1000 and cleanup50; add3 subject assertions before original error/HOLD oracles'},indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'evidence':str(E),'before':sha(before),'after':sha(after)},indent=2))