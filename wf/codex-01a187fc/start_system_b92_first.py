from pathlib import Path
import ast
import datetime
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-system-settings'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/bootstrap-order-v1'
head='b92c733b1a489ad0e2977c3459cc4e34ed94ad78'
pg=json.loads((Q/'PG_BOOTSTRAP_B92.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity_stable']
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==head
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
file='tests/unit/service/test_native_paper_system_journal.py';fn='test_genuine_manual_p4_system_setting_publishes_full_and_original_outcome_once'
assert any(isinstance(n,ast.FunctionDef) and n.name==fn for n in ast.parse((W/file).read_text(encoding='utf-8')).body)
p=R/'docs/HANDOFF.md';b=p.read_bytes();s=b.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE/ROOT/E11/UID/RECON: STARTONLY ROOT-SYSTEM-FIRST-B92-X86-A cleanfrozenb92c733b1a489ad0e2977c3459cc4e34ed94ad78/currentdefaultPG171GREEN exit0/identitystableTRUE. SAMErealnativeBackend localmetadata nowissuedbeforeactualGENESISbootstrap, selfbackend/actualRiskrestore/ownerbind/publisher/admissionstayoriginalpoint afterGENESIS; samebindingidentityrechecked. ReconSAMEdeltaRECON_REVIEW4a7f4d21 CLOSED0_SOURCE_ONLY +wholemodule4additioninverse, original8bREDactualevidenceheld. Firstgenuineoriginalselector ONLY; remaining68notclaimed/runyet. E11W/HEAD/HFfrozen throughreceipt. RootH1tailx86stillrunning/325oldPASSexcluded; pricefcbcallbackprobeSource/static1/HOST3/currentPG171GREEN/nativequeuednoapprovaluntilSI9safety. ClaudeactualretainednamespaceDAC/retirementproposalpending andnewtargetliteralfix/probes; no .2 tests/no unqualified. Default/full5/6/finaltrain/deployOPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
for line in s.splitlines():
    if line.startswith('| P5 native PAPER SYSTEM setting producer |'):
        cells=line.split('|');cells[3]=' b92 authenticbindingorder repaired/static2/currentPG171GREEN/CLEAN/SourceReview0; originalgenuinepositiveX86RUNNING, remaining68UNRUN. Prior8b actualGENESISinstallRED retained. CompleteFULL/OUTCOME/reopen/postGENESISrestore/default/finaltrain/full5/6/deployOPEN. ';s=s.replace(line,'|'.join(cells),1)
    if line.startswith('| P5 native raw1m contract-price publication |'):
        cells=line.split('|');cells[3]=' Currentfcb8ab0b12a0b46f9966d09a3de8231162202b6a callbackdiagnostic Source/static1/HOST3/currentPG171GREEN/CLEAN. Nativec67 REDbookconnect2s/0HTTPdepth/p99lag1287.58ms/AnyIOunclosed retained; first16Sourcewindowdidnotattributewholelag. NativefcbqueuedafterSI9namespace-safety, original7originPASS retained; default/finaltrain/full5/6/deployOPEN. ';s=s.replace(line,'|'.join(cells),1)
assert p.read_bytes()==b;p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Run original PAPER flow after reviewed bootstrap ordering repair'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
label='ROOT-SYSTEM-FIRST-B92-X86-A'
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--','-x',file+'::'+fn],cwd=R).returncode)
