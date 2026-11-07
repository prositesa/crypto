from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107/protection-adjustment-lineage-preflight'
base='05898b5183155d3c6788e1103f5a735a5dbcfc71'
names=['src/trader/execution/protection.py','tests/unit/execution/test_protection.py']
pins={n:hashlib.sha256(subprocess.check_output(['git','show',base+':'+n],cwd=ROOT)).hexdigest() for n in names}
claim={'owner':'Root01a187fc source / P6 native receiver/replay / win-naji; SAME PR134 goal', 'base':base,'source_pins':pins,'paths':names,'branch':'codex/p5-native-protection-adjustment-lineage','review_tree':str(ROOT/'.claude/worktrees/p5-native-protection-adjustment-lineage'),'effective_scope':'P5 E12 genuine original ADJUST lineage supplier for E13/E17 native checkpoint replay; original P5 plan a370c679 and AM5 retained. Not a new approval, exchange write or enlarged maintenance scope.', 'actual_gap':'Original _move_stop legitimately changes stop/deadline/widening envelope; native cover.v1 after-image discards actual command/before link and actual risk receipt. Native validator cannot simply require opening stop forever or trust current DTO.', 'ABI':'async checkpoint_adjustment(desk:ProtectionDesk,before:TradeRecord,evidence:TradeCommandEvidence,moved:TradeRecord,*,deadline_ns:int)->None', 'producer':'SAME original TradeCommandEvidence used once by original trade_step. Await actual owner after successful pure transition+original window capture, before cover mutation or new-stop write. SAME actual before/moved refs and original deadline; no deadline renewal. Legacy ownerNone behavior exact. Separate optional capability preserves original checkpoint-only port; bound owner missing new capability, error/cancel retains existing _checkpoint_failed debt, no clear API.', 'consumer':'P6 source owns original native Store/DecisionReceipt/anchored replay/cover-prefix association and actual prepared/uncertain event. A committed prepare is not placement/verification. Opening lineage remains independently mandatory. No protection source edit by P6.', 'checks':'Trace actual current protected anchors/imports/source AST before edits, no existing product move/split. All old test nodes/asserts preserved. Meaningful new protocol/order/cancellation controls +affected original move paths, immutable native source guards. Actual Store/native full replay controls stay with P6; no fullgate/phase credit from E12 rig DATA.', 'workflow':'Isolated helper ordinary-merged into SAME134 after one integrated review/current meaningful controls; no new PR per delivery. Cache/memory remains canonical only.'}
(Q/'ROOT_SOURCE_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','status','--porcelain'],cwd=ROOT)==b''
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=ROOT,check=True)
path=ROOT/'docs/HANDOFF.md'; prior=path.read_bytes(); text=prior.decode('utf-8')
body='CLAIM BEFORE SOURCE: Root owns protection.py +WHOLE test_protection.py on isolated codex/p5-native-protection-adjustment-lineage from05898 for SAME134; P6 keeps native Store/receiver/replay. Actual original _move_stop ADJUST changes current stop/window/widening envelope, but cover.v1 lacks command/before/actual sealed receipt linkage. Supply SAME original evidence/before/moved refs and unchanged original replacement deadline to async actual-owner checkpoint_adjustment BEFORE cover mutation/newstopwrite. Legacy ownerNone preserved, separate optional capability keeps original checkpoint-only port; missing native method/error/cancel retains existing checkpoint debt, no ready/clear API. No fake approval/current DTO/opening-stop-permanent equality or new effects; original opening context still mandatory. Exact ROOT_SOURCE_CLAIM.json under protection-adjustment-lineage-preflight. Source/anchor/old-node proof and meaningful current protocol/move controls/review before ordinary SAME134 delivery; native FULL/replay belongs P6. No fullgate/phase acceptance.'
anchor='## Now (current entries only)\n\n'; table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor)==text.count(table)==1
text=text.replace(anchor,anchor+'- **P5 native protection adjustment lineage CURRENT:** '+body+'\n',1)
text=text.replace(table,table+'| P5 native protection adjustment lineage | Root source / P6 native consumer / win-naji | '+body+' |\n',1)
assert path.read_bytes()==prior
path.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim original native protection adjustment lineage producer'],['git','push','origin','main']]:
    subprocess.run(args,cwd=ROOT,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0]==head
print(head)
