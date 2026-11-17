from pathlib import Path
from datetime import datetime,timezone
import ast,base64,difflib,hashlib,json
V=Path(__file__).parent;P=V.parent
def sha(raw):return hashlib.sha256(raw).hexdigest()
rows={}
for name in ('batch_driver.py','REMOTE_METRICS.py'):
 before=(P/name).read_bytes();after=(V/name).read_bytes()
 compile(ast.parse(after.decode('utf-8')),str(V/name),'exec',dont_inherit=True)
 prefix=0
 while prefix<min(len(before),len(after)) and before[prefix]==after[prefix]:prefix+=1
 suffix=0
 while suffix<min(len(before),len(after))-prefix and before[-suffix-1]==after[-suffix-1]:suffix+=1
 old=before[prefix:len(before)-suffix if suffix else len(before)];new=after[prefix:len(after)-suffix if suffix else len(after)]
 assert before[:prefix]+new+(before[-suffix:] if suffix else b'')==after
 assert after[:prefix]+old+(after[-suffix:] if suffix else b'')==before
 rows[name]={'before_sha256':sha(before),'after_sha256':sha(after),'prefix':prefix,'suffix':suffix,'old_b64':base64.b64encode(old).decode(),'new_b64':base64.b64encode(new).decode(),'byte_inverse_exact':True,'AST_compile':'PASS'}
 (V/(name+'.patch')).write_text(''.join(difflib.unified_diff(before.decode().splitlines(keepends=True),after.decode().splitlines(keepends=True),fromfile='before/'+name,tofile='after/'+name)),encoding='utf-8')
(V/'INVERSES.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
result={'at':datetime.now(timezone.utc).isoformat(),'status':'REPAIR_V2_SOURCE_FROZEN_NO_EXECUTION','files':{n:{'path':str(V/n),'sha256':r['after_sha256']} for n,r in rows.items()},'inverse_sha256':sha((V/'INVERSES.json').read_bytes()),'original_review':'../independent-driver-review-v1/RESULT.json e08e1649961d10ad4207f3be63020aa8ffcab8abef908d102f8c1648ff4b7c1b OPEN4 retained','repairs':['Full fixedHEAD858/tree3315/count2487 ls-tree/index identity; exactprotectedOID andclosedWin32/casefold grammar beforestatus orsourceIO. Capture comparesfullmetadata after.','Metrics remove allcmdline/environment reads. Only exactrunowner/pgid/cwd/start-bound processes may yield /proc/status; these areOWNED_RUN_PROCESS not proofpytestidentity.','Afterbatch all3metrics+all3RAW+masterRAW+ownedtoolchecks independentguarded attempts; firsterror retained andterminal persisted beforefailure.','driver/metrics/wrapper exactraw retained atentry, pinned byRootrelease; metricsusesretainedraw everydispatch; before/after dispatch plusfinalpinchecks.'],'limitations':['Metrics ownedrun PID observation does not prove actualpytest execution overlap; classify3-waycapacityINCONCLUSIVE until originalresults plus bounded observedtime evidence suffice.','No tests/SSH/newbaseline/native/worktree/source/Git mutation run in repair.','Static only ASTcompile and inverse, no productimports.'], 'prior_readonly_baselines':'Existing baselineactual6/4/4andwarm evidence reused; no duplicateSSH.'}
(V/'CHECKPOINT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps({'checkpoint':str(V/'CHECKPOINT.json'),'sha256':sha((V/'CHECKPOINT.json').read_bytes()),'files':result['files']},indent=2))
