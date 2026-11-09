from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107';D=Q/'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1/systemclock-functional-seed-v1';W=R/'.claude/worktrees/p5-native-reconciliation-runtime'
H='229365144508b5e010d242933d8404a978b78ef6';L='ROOT-N1-FUNCTIONAL-229-ARM'
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert git(W,'rev-parse','HEAD')==H and not git(W,'status','--porcelain')
test='tests/unit/service/test_native_system_history_real_clock.py';name='test_actual_system_clock_source_adopts_prior_and_current_system_fills_once'
assert sha(W/test)=='790e4c123e5f9c7517b9ca738e7c4d7145dae09e714bfcf4f7f7e98623484d09'
assert sha(D/'SOURCE_INVERSE.json')=='c60f7aef9dba09b3c946643e94cc4aaac5f2f27de845de460bee714a3b8bbe13'
assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in ast.parse((W/test).read_text(encoding='utf-8')).body)
pg=json.loads((D/'pg/PG_RECEIPT.json').read_text(encoding='utf-8'));assert pg['exit']==0
assert [k for k in pg['before'] if pg['before'][k]!=pg['after'][k]]==['origin_main']
changed=git(R,'diff','--name-only',pg['before']['origin_main'],pg['after']['origin_main']).splitlines();assert set(changed)<= {'AGENTS.md','docs/HANDOFF.md'}
assert sha(D/'pg/PREGATE.log')==pg['log_sha256']
proof={'grade':'SUPPLEMENTAL_DOCS_ONLY_REFERENCE_MOVE_NOT_RECEIPT_REWRITE','original_receipt_sha256':sha(D/'pg/PG_RECEIPT.json'),'original_identity_exact':False,'changed_reference_files':changed,'head':H,'review':'Read exactone-expression issuancecofactor to sharedfunctional30s beforecapture; original1sexpiryRED retained. Entiretestmoduleinverse andall116/effect/cancel/Source30s3s/verdict5s/intent60s/productguards unchanged. Production1slatency remainsUNQUALIFIED.'}
(D/'ROOT_CURRENT_PG_QUALIFICATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO CLAUDE/RECON/ROOT: Read FULL09:20 SI9delivery+25modulepacket and SI9_BENCH_DECISIONSreviewPASS; exactsourcecd7b6c4bbe54bfff99f44b56b1a57d35b2d8ce97 lives project-status-remaining-dd262f (oldc85-si9init path no longercurrent), RootcurrentPG83721running. Yourx86A/B+architecture authorized asstated; RootARM25modulesA→B aftercurrentfailedN1/HTTPshortwindow, sourcefrozen. ActualIMAGE/workshopmountshape/DockerVOLUMEdata distinction staysOPEN; do notwaive/data/rootparentchecks. Nativecurrentqueued, notstartedSI9. START ONLY {L} exact229 now: Rule4sharedfunctional30s issuedONCEbeforecapture, old1s expiryRED/productionlatencydebt preserved. CurrentPG160exit0; supplemental{sha(D/"ROOT_CURRENT_PG_QUALIFICATION.json")} provesonlydocs originmainreference movement, originalidentityfalse retained/no rerun. Exact116/oracles/Sourceages/productguards held. ReconnowactualSYSTEMsettingproducerpreflight, no sourcegrantyet.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1);assert h.read_text(encoding='utf-8')==old;h.write_text(new,encoding='utf-8',newline='\n')
git(R,'add','docs/HANDOFF.md');print(git(R,'commit','-m','Qualify functional seed fixture and acknowledge coherent SI9 native packet'),flush=True);print(git(R,'push','origin','HEAD'),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),L,'router-pytest','--leg','A','--label',L,'--','-x',test+'::'+name],cwd=R,check=True)
