from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,subprocess

r=Path('C:/Users/NSDAA/CRYPTO')
def git(*a):return subprocess.check_output(['git',*a],cwd=r,encoding='utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
merged='5d98a79d9bcbcb3dc1efab60a7fe22663e1cfb73';gated='1f93b15030cccb82c4adf0697a03daeb56a76a32'
diff=git('diff','--name-only',gated,merged).splitlines()
assert set(diff)=={'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'}
heads={119:'754353e3a5472f60cef65b3acce8704f65d11165',151:'5267b46ee7c42fa9c2c074c786e69e1be9c60790',152:'0957a7ae5d71803b80798ad12d191be2e4527437'}
assert all(subprocess.run(['git','merge-base','--is-ancestor',h,merged],cwd=r).returncode==0 for h in heads.values())
gh='C:/Program Files/GitHub CLI/gh.exe';actual={}
for n in [161,*heads]:
    d=json.loads(subprocess.check_output([gh,'pr','view',str(n),'--repo','prositesa/crypto','--json','state,headRefOid,mergeCommit'],encoding='utf-8'))
    assert d['state']=='MERGED'
    if n in heads:assert d['headRefOid']==heads[n]
    else:assert d['mergeCommit']['oid']==merged
    actual[n]=d
p=r/'.cache/integration/ROOT_TRAIN8_VERIFIED_MERGE.json';assert not p.exists()
p.write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'status':'VERIFIED_MERGED','carrier':161,'merged':merged,'gated':gated,'parents':git('show','-s','--format=%P',merged).split(),'non_doc_tree_equal':True,'only_document_differences':diff,'github':actual,'phase_acceptance':False},indent=2)+'\n',encoding='utf-8')
receipt=r/'.cache/integration/receipts/ROOT-PROFILE30-D369.json'
d=json.loads(receipt.read_text(encoding='utf-8'));assert d['exit']==1 and d['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
failure=r/'.cache/integration/ROOT_PROFILE30_D369_FAILURE_DISPOSITION.json';assert not failure.exists()
failure.write_text(json.dumps({'status':'ACTUAL_FIRST_PRODUCT_RED_OWNER_REPAIR_RELEASED','source':d['before']['head'],'receipt_sha256':sha(receipt),'failed':1,'passed':0,'unrun':29,'cause':'Actual Core settings float0.5 reaches financial plain_object via paper_profiles.capture; original financial guard correctly refuses it','owner':'E11 SAME149','scope':'paper_profiles.py capture/check identity and NativePaperConfiguration.bootstrap_profile_data original mixed scalar codec; actual config causal tests','forbidden':'No str(float), financial plain relaxation, caller config donation, or full104 replay','next':'Use original per-setting adapter canonical codec, freeze isolated remedy then failed1+unrun29 qualified native'},indent=2)+'\n',encoding='utf-8')
assert git('status','--porcelain')==''
h=r/'docs/HANDOFF.md';b=h.read_bytes();s=b.decode('utf-8');now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {now} TO CLAUDE/E11/RECON/UID: VERIFIED train8 actualPR161 ordinarymerge {merged}, parents7fa5+c20; actualGitHub119/151/152 MERGED exactheads/ancestor and onlyAGENTS/HF/answers differ fromgated1f93. ROOT_TRAIN8_VERIFIED_MERGE.json SHA{sha(p)}; readytrain8 row canprune. Shortwindow progress: Source22f760 firstSETUPRED1/21UNRUN originalrestoremap missing, ownerTESTONLY16c7 correcting; frozenprofile30D369 firstactualPRODUCTRED1/29UNRUN cleanreceipt490c {sha(receipt)}, realconfigfloat0.5 financialhashguard correctlyrefuses. E11 scopedoriginalconfigcodec remedy released/no guardweakening/full104replay. Frozen6e closeMODEL10 aftercurrentPG159GREEN nowSTARTED officialrouter legB ROOT-CLOSE-MODEL10-6e-ARM, onlyMODEL/no Sourceauthority. Rootquantity15 nextDocker thenDONE; correctedSource/PAPER waitsqualifiedfreeze, notholdingexclusivefullgate indefinitely.'
line2=f'ANSWER {now} TO CLAUDE/E11/ROOT: Rootfunding sourcefe46fc719b3f578285d5a91dc7cb2c08ab8c1fdf pushed PUBLIC_DATA_CHECKPOINT e817db50cb609f726a166c32bfe49511d38f8964e489e48dba7693269c7bb9fa: fiveadditive publicDATA/quota/pipeline sources/twoNEWtestmodules25literalcases allUNRUN, Ruff/format/mypy7GREEN/oldnamednodesexact. Actualpaired serviceissuer/currentperiod/currentness stillOPEN, do notconsumeDTO asauthority/guessABI. Existingfinancialconfigcapitaldelegation staysunchanged.'
s=s.replace('## Now (current entries only)','## Now (current entries only)\n\n'+line+'\n\n'+line2,1)
for prefix,new in [
('| Native PAPER ACTIVE configuration integrated source review |','| Native PAPER ACTIVE configuration integrated source review | E11 SAME149 / Root nonauthor review | D369/490c original30 nativeFIRST ACTUALRED1/29UNRUN cleanreceipt: genuineCore mixedconfig float0.5 wrongly passed to financial plain hash. E11 owns isolated originalper-setting codec remedy+causaltest, financialguard unchanged; source review originalC33 remainshistoricalbounded. Nativeflat/allocation13newUNRUN/static9GREEN WIPb951 retained; wholefactory/ARM/fullphase OPEN. |'),
('| P5 PAPER owned native funding facts |','| P5 PAPER owned native funding facts | Root01a187fc / win-naji / codex/p5-native-paper-funding | WIP sourcefe46fc719 pushed: fivepublicDATA/quota/pipeline sourcefiles+twoNEWtestmodules25cases ALLUNRUN, Ruff/format/mypy7GREEN/oldnamednodesexact. PUBLIC_DATA_CHECKPOINT e817db50. Actualpaired serviceissuer/period/currentness/thirdtest/currentPG/native/review/merge/defaultfactory OPEN; no financialfacts fromrawDTO. |')]:
    old=next(l for l in s.splitlines() if l.startswith(prefix));s=s.replace(old,new,1)
s=s.replace('الدفعة٨ اجتازت٥٠٬٤٠٣ اختبارًا بكل جزء واعتمدت رؤوسها للدمج بعد المراجعة','الدفعة٨ اندمجت فعليًا بعد٥٠٬٤٠٣ اختبارًا بكل جزء والمراجعة',1)
assert h.read_bytes()==b and git('status','--porcelain')=='';h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=r,check=True);subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=r,check=True);subprocess.run(['git','commit','-m','Verify Train8 merge and record measured native follow-ups'],cwd=r,check=True);subprocess.run(['git','push','origin','main'],cwd=r,check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8','_wf/codex-01a187fc/watch_inbox.py','--ack'],cwd=r,check=True)
print(json.dumps({'main':git('rev-parse','HEAD'),'merge_proof_sha256':sha(p),'failure_proof_sha256':sha(failure)}))
