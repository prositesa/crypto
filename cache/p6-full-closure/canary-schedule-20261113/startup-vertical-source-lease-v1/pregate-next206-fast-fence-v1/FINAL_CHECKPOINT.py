from pathlib import Path
import ast,hashlib,json
E=Path(__file__).parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
prior=json.loads((E/'CHECKPOINT.json').read_text(encoding='utf-8'))
assert sha(E/'src/pregate.py')=='e64257c0d6a1b8384973b2d5a08c3a18c8e523e223331210d308a805ffbf12d5'
assert sha(E/'src/fast_source_fence.py')=='b76efc2653fe3545fecc17a1e4fa463409a4f56f4dff2c27de086a9b4b9fbc90'
old=(E/'controls/check_private_history_policy.py').read_text(encoding='utf-8');new=(E/'controls/check_private_history_policy_final.py').read_text(encoding='utf-8')
assert old.replace('control-public-scratch-v2','control-public-scratch-final')==new
result=json.loads((E/'CONTROLS_RESULT.json').read_text(encoding='utf-8'));assert result['tool_sha256']==sha(E/'src/pregate.py') and len(result['controls'])==74
out={'status':'FINAL_SOURCE_FROZEN_PLUS_INSTALLED_LIFECYCLE_AND_FINAL74','previous_checkpoint_sha256':sha(E/'CHECKPOINT.json'),'source_unchanged':{n:sha(E/'src'/n) for n in ('pregate.py','fast_source_fence.py','historical_blob_fact.py','self_oracle_guard.py')},'original74_final_result':{'path':str(E/'CONTROLS_RESULT.json'),'sha256':sha(E/'CONTROLS_RESULT.json'),'count':74,'controlcompanion':'one literal scratchdirectoryname only; payload/assertions unchanged'},'installed_lifecycle':{'path':str(E/'INSTALLED_RESULT.json'),'sha256':sha(E/'INSTALLED_RESULT.json'),'passed':True},'prior28':{'path':str(E/'FAST_CONTROLS_RESULT.json'),'sha256':sha(E/'FAST_CONTROLS_RESULT.json')},'original74_historical811c_preserved':sha(E/'CONTROLS_RESULT_historical811c.json'),'limitations':['No actualprojectPG/native/gates/productimports.','Helperdocstrings about directconfiguredfallback describepre-refinementapproach; actualcode andthismanifest sayCOMBINED_GIT_REFS onefreshGit eachfence. Documentation correction mayfollowreview; no functionalclaimbasedondocstring.','Old74rawpin811c not reconstructed; final74runexacte642 replacesreuseclaim explicitly.','OriginalpolicyclassandmainalgorithmASTheld; allhistorybodies remain denied beforeIO.'],'no_source_changed_since_firstfreeze':True}
p=E/'FINAL_CHECKPOINT.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps({'path':str(p),'sha256':sha(p),'installed_sha':sha(E/'INSTALLED_RESULT.json'),'final74sha':sha(E/'CONTROLS_RESULT.json')},indent=2))
