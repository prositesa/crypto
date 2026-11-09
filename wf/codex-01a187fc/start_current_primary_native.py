from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
O=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
M=O/'metadata-remedy-v1'
head='9eefe790cb1cd87d47a36beaf018b3361a0b188c'
F=R/'.claude/worktrees/run-first-primary-9eef-arm'
oldlabel='DIAG-TIMING-METADATA-9EEF-X86-A'
oldW=R/'.claude/worktrees/run-timing-metadata-9eef-x86'
receipts=R/'.cache/integration/receipts'
receipt=json.loads((receipts/(oldlabel+'.json')).read_text(encoding='utf-8'))
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit']==0
assert receipt['before']['head']==head==receipt['after']['head']
rawdir=oldW/'.cache/linux-gate'/oldlabel/'run-0001'
summary=json.loads((rawdir/'summary.json').read_text(encoding='utf-8'))
report=summary['steps']['pytest-A']['report']
assert report['outcomes']=={'passed':13} and not report['deselected'] and not report['skips']
for name,suffix in [('pytest-A.log','.raw.log'),('summary.json','.RESULT.json')]:
    data=(rawdir/name).read_bytes(); target=receipts/(oldlabel+suffix)
    if target.exists(): assert target.read_bytes()==data
    else: target.write_bytes(data)
(M/'ROOT_ACTUAL_EXACT13_RESULT.json').write_text(json.dumps({'grade':'ACTUAL_EXACT_FAILED10_NEW2_AFFECTED1_13PASS_CLEAN','head':head,'pytest_seconds':2.23,'raw_sha256':hashlib.sha256((rawdir/'pytest-A.log').read_bytes()).hexdigest(),'original_whole_3457pass_11fail':'Retained RED; metadata failures boundedclosed, architecture1 remainsOPEN pending retainedowner contract qualification, no new wholeGREEN','new16':'Retained includedPASS in original3457, no replay'},indent=2)+'\n',encoding='utf-8')
pg=(O/'ROOT_CURRENT_DEFAULT_PG.log').read_text(encoding='utf-8')
assert 'HEAD 9e32dcce2' in pg and '177 affected paths' in pg and 'PREGATE GREEN (static)' in pg
assert json.loads((M/'FROZEN.json').read_text(encoding='utf-8'))['all_product_exact_9e32']
assert not F.exists()
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),head],cwd=R,check=True,stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=F)
gate=ast.parse((F/'scripts/linux_gate.py').read_text(encoding='utf-8'))
assignments={n.target.id: n.value for n in gate.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
assert isinstance(assignments['ROUTER_TEST_HOST'],ast.Constant) and assignments['ROUTER_TEST_HOST'].value=='root@172.31.0.3'
assert isinstance(assignments['ROUTER_TEST_HOSTNAME'],ast.Constant) and assignments['ROUTER_TEST_HOSTNAME'].value=='trader-test'
assert isinstance(assignments['ROUTER_DEFAULT_PORT'],ast.Constant) and type(assignments['ROUTER_DEFAULT_PORT'].value) is int and assignments['ROUTER_DEFAULT_PORT'].value==22
assert not (F/'.cache/sync-router/manifest.json').exists()
path='tests/unit/service/test_native_paper_primary_observed.py'
name='test_actual_manual_primary_new_receptions_publish_scalar_full_and_retain_effect_debt'
tree=ast.parse((F/path).read_text(encoding='utf-8'))
assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
label='DIAG-PRIMARY-FIRST-9EEF-ARM-A'
args=['router-pytest','--leg','A','--label',label,'--','-x',path+'::'+name]
proof={'head':head,'worktree':str(F),'command':args,'grade':'ACTUAL_HARDWARE_CAUSAL_DIAGNOSTIC_NOT_QUALIFYING','preflight':'Currentproduct9e32 officialDEFAULT177STATICGREEN +metadata-only9eef static2/originalbodyinverses/actual13PASS; allnew16actualpass included3457. No oldbaselinewholeGREEN upgrade.','target':{'host':'root@172.31.0.3','hostname':'trader-test','port':22,'identity':'ssh-agent, no keycopy/credential read','manifest':'Absent on OWNfreshfrozenW; originalrouter_target defaultbody and strictnativecheck_target used unchanged.'},'concurrency':'Root only1nativejob now/max2userreleased; E11 owns independentx86service35, no testinproduct.','remaining_debt':'One measured config/native_runtime scopeRED under retainedNov7owner disposition/currentpositivecontract pending, H3/price affectedinput fullgates/batchreview/default stillOPEN; no regularREADY.'}
(O/'ROOT_CURRENT_PRIMARY_NATIVE_PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {oldlabel} exact13PASS/CLEAN2.23s, originalfailed10metadata boundedclosed+new2+affectedproperty qualified, RAW/RESULT/receipt canonical; originalwhole3457+11 retainedRED and one originalarchitecturecase stillOPEN. Currentproduct9e32 officialDEFAULT177STATICGREEN, actualregistryconsumerpreflightheld; newest9eef ONLYmetadata/docs delta typed/static/inversesqualified/allproductexact9e32. STARTONLY {label} SAMEactualfirstPRIMARY selector natively on originaltrader-test .3/root/int22 via ORIGINALofficial router-pytest +receipt --diagnostic; OWNdetachedclean run-first-primary-9eef-arm, source2500+ heldbeforeafterbyrunner, no toolpatch/targetbypass/manifest/keysread. Only1Rootnativejob/max2total; E11separateactualLinuxx86 NEWservice35 released afterdefaultPG, no producttests. Nativecurrentpath decides next actualboundary, not allphase/default/performanceacceptance. H3/price affectedinput/full177tests/fullgates/integratedreview/release remainOPEN. Nativeconfigplacement originalNov7lease d8f81d+UID_ARCHed0026 independentlyfound, no blindmodulemove/baretestexemption; positivefinite lower-owner contract reconciles oldStep1bpurity next. Full20:50 censusV2 isunderReconreview/no codeleaseyet; RouteBpreparation continues.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
s=s.replace('exactfailed10+new2+affectedproperty13 actualdiagnostic RUNNING.','exactfailed10+new2+affectedproperty13 actualPASS/CLEAN2.23s; nativefirstPRIMARY9eef on.3 RUNNING.',1)
assert p.read_bytes()==before; p.write_bytes(s.encode('utf-8'))
for cmd in (['add','--','docs/HANDOFF.md'],['commit','-m','Record thirteen corrected controls and run current PRIMARY on native router'],['push','origin','main']): subprocess.run(['git','-c','core.fsmonitor=false',*cmd],cwd=R,check=True)
run=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R,capture_output=True,text=True,encoding='utf-8')
(O/'ROOT_CURRENT_PRIMARY_NATIVE_OUTER.stdout.log').write_text(run.stdout,encoding='utf-8')
(O/'ROOT_CURRENT_PRIMARY_NATIVE_OUTER.stderr.log').write_text(run.stderr,encoding='utf-8')
print(run.stdout[-5000:]+run.stderr[-1000:])
raise SystemExit(run.returncode)
