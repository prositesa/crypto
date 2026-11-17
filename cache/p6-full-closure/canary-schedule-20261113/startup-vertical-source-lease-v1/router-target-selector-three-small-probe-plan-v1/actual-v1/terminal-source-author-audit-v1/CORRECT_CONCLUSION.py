from pathlib import Path
import hashlib,json
O=Path(__file__).parent
p=O/'FINAL_RESULT.json';data=json.loads(p.read_text(encoding='utf-8'))
data['overlap']['capacity_conclusion']='All3 nativejobs passed after one hoststartbarrier andhostwrapperintervals overlap. Actual three-way ownedprocess/pytestbody overlap remainsUNPROVEN because no common repeatedPIDinterval intersection was observed. Bounded per-target nativeorchestration success; strict3simultaneouswork/3heavycapacityUNQUALIFIED.'
data['supersedes_final_wording']={'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'reason':'Remove inconsistent sentence claiming ownedrunprocess overlap; actualintersection list is empty. Allrawresultsunchanged.'}
out=O/'FINAL_RESULT_v2.json';out.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
cp=O/'FINAL_CHECKPOINT.json';cp.write_text(json.dumps({'status':'NATIVE9PASS_CLEAN_STRICT3WAYOVERLAP_UNPROVEN','result':{'path':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest()},'no_new_run':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'result_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'checkpoint_sha256':hashlib.sha256(cp.read_bytes()).hexdigest()},indent=2))
