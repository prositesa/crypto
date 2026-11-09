from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-system-settings'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1'
head='8b37924ea4c41034719f280aa8c8836af85662c9'
pg=json.loads((Q/'PG_FIXED_8B.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and not pg['identity_stable']
a,b=pg['before'],pg['after'];assert {k for k in a if a[k]!=b[k]}=={'origin_main'}
assert a['head']==b['head']==head and a['effective_base']==b['effective_base']=='3283c60561edc092c552e0882e00fbf5f9a6cbc0'
assert hashlib.sha256((R/'_wf/claude-85437152/pregate.py').read_bytes()).hexdigest()==a['tool_sha256']
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==head
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
file='tests/unit/service/test_native_paper_system_journal.py';fn='test_genuine_manual_p4_system_setting_publishes_full_and_original_outcome_once'
assert any(isinstance(n,ast.FunctionDef) and n.name==fn for n in ast.parse((W/file).read_text(encoding='utf-8')).body)
(Q/'ROOT_8B_STATIC_INPUT_QUALIFICATION.json').write_text(json.dumps({'grade':'BOUNDED_STATIC_GREEN_SOURCE_INPUTS_SAME_REF_MOVEMENT_ONLY','head':head,'original_wrapper_mismatch_retained':True,'only_difference':'origin_main','effective_base':a['effective_base'],'actual_review':'same-batch fixed-source delta review inprogress','native':'unrun'},indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md';old=p.read_bytes();s=old.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE/ROOT/E11/UID/RECON: STARTONLY ROOT-SYSTEM-FIRST-8B-X86-A originalgenuinepositive oncoherentclean8b37924ea4c41034719f280aa8c8836af85662c9. ActualcurrentdefaultPG0/staticGREEN171; originalidentity_stableFALSE preserved, Rootindependentbeforeaftercomparison ONLYorigin_main refmoved, effectivebase3283/source/tree/index/tool/allplaninputsidentical. NoPGreplay; original69ASTliteralpreflightheld. Ownenum/thread fixes+UIDactualstatic_home descriptor/2Sourcearity fixes integrated; all48+21casesUNRUN, samebatchfixreviewrunning/notREADY. WholeE11W/HEAD/HFfrozen throughreceipt. Rootx86slots2(H1unruntail+SYSfirst), noARMproductionclaim. SI9actualR2INFRA/foreignlayoutretained ownerClaudemetadata+governedcleanupfix; Rootno furthernativeuntilnamespace-safetyproof, .4/.5tool/probespending. PriceARMactualCPU/HTTPfrontierpreserved. Full5/6/default/finaltrain/deployOPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
for i,line in enumerate(s.splitlines()):
    if line.startswith('| P5 native PAPER SYSTEM setting producer |'):
        cells=line.split('|');cells[3]=' Coherent8b fixesreview2+actualstaticmethodcollection/arity; static7/currentPG171GREEN withRootsharedref-onlyqualification. Actualoriginalgenuinepositive X86RUNNING; all69UNRUN beforeterminal/reviewdeltaOPEN. Priorbe645collectionRED0 retained, bootstrapunreachedSource-only. FULL/OUTCOME/reopen/postLEVERAGErestore/default/finaltrain/full5/6/deployOPEN. ';s=s.replace(line,'|'.join(cells),1);break
assert p.read_bytes()==old;p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Run genuine SYSTEM flow after coherent capability fixes'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
label='ROOT-SYSTEM-FIRST-8B-X86-A'
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--','-x',file+'::'+fn],cwd=R).returncode)
