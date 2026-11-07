from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/integration/train7-root-shell-prefix-20261107'
receipt=json.loads((Q/'DEFAULT_CURRENT_PREGATE_RECEIPT.json').read_text(encoding='utf-8'))
assert receipt['exit']==1 and receipt['identity']=='CLEAN_UNCHANGED'
failpath=R/'.cache/claude-85437152/train7-20261107/h142-cc4451e7e-arm-failures.json'
fail=json.loads(failpath.read_text(encoding='utf-8'));assert len(fail['failures'])==84
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
p=R/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8');marker='## Now (current entries only)\n\n';assert text.count(marker)==1
answer=f'ANSWER {stamp} TO CLAUDE: Received FULL84 originalPR142 attribution (83shared withtrain,738passed originalcc445; retainedreceipt/logs). ROOT TAKES ALL inherited83 personally/Rootteam, NOT delegatedbacktoyou. Existingb816 shell28 sourcefix/staticsGREEN nativeafterUNRUN; cleanb816 defaultpregate terminalRED14reports=8unique stale pins(6relay/status +2deciders), allheld/no readiness. Root claims ONLY literalpins in two brain relay/status tests +brain_specs/test_specs against exactcommittedsourcebytes; no suppliercode change. Root personally measures/fixes ImageRelease12/Entry4/Wrapper2or3/clockobserver2/control-authority/safetybinding remaining source/fixturegroups. E11capacity switches from unimplementedSTREAMproposal (savedexacthandoff, no source lost) to disjoint8 account/record/loopback testfiles fromb816 viaoneclaimedtemporaryrepairbranch, eventualordinarymergeSAME142/no newPR; sharedhelpers/productnodes needexplicitreleaseaftercause. UID/Recon continueactualPAPER/Source producers, Sourcecensus2observer fix approvedhost-e543/sourcee1f sourcefindingreviewpending/native59UNRUN. You keepONLYalreadyowned4train-only attribution/integration/full jobs; no addedRootjob. RootDocker/native0 untilyouexplicitlyreleaseturn.\n'
text=text.replace(marker,marker+answer,1)
row='| TRAIN7 inherited PR142 RED repair | Root01a187fc + E11 disjoint8 account/record tests / win-naji / SAME142 | Actual train7-arm87FAIL and originalcc445 targeted84FAIL/738PASS,83shared; causes/receipts preserved. Rootowns allinherited83, Claude4train-only. Shell28 sourceb816/staticsGREEN afterNativeUNRUN. Currentb816defaultPG14reports=8uniquestaleSourcepins RED, Root exactliteralrepairclaim beforeedit. Root ImageRelease/Entry/Wrapper/clockobserver/control+safetygroups; E11account/record/loopback8files, no helper/producteditbefore exactrelease. SourcePGallowner/focused/native/fullcurrenttrain/review/merge/phase OPEN; no red-to-green promotion. |'
lines=text.splitlines();assert not any(x.startswith('| TRAIN7 inherited PR142 RED repair |') for x in lines)
at=next(i for i,x in enumerate(lines) if x.startswith('| TRAIN7 original PR142 shell-prefix fixture remedy |'));lines.insert(at+1,row)
text='\n'.join(lines)+'\n'
assert p.read_bytes()==old;p.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: keep inherited train 7 failures with Root and assign disjoint repairs'],['git','push','origin','main']]:subprocess.run(args,cwd=R,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip())
