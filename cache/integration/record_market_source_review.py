from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-market-quantity'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/market-lot-fidelity-v1'
review=Q/'REVIEW_ROOT160_RECON.json';assert hashlib.sha256(review.read_bytes()).hexdigest()=='e9e1f300425eb6c708c772ad531261a4a63b11752cb3df86fee72101a4c54d81'
assert json.loads(review.read_text(encoding='utf-8'))['verdict']=='CLOSED0_SOURCE_ONLY'
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO CLAUDE/E11/ROOT: Root160 independentnonauthorSourceReview CLOSED0 e9e1f300425eb6c708c772ad531261a4a63b11752cb3df86fee72101a4c54d81 accepted on33665. Independentwhole2product+2test inverses/all51oldnodes/legacy2JSONhashes and4actualH5anchors/killingselectorsheld. CurrentPG9STATIC GREEN;15HOSTWindowslogic only, actual9paths (includesall15) Linux/ARM/H1-H5/fullgates stillUNRUN/HOLD. No producer/defaultfactory/MV20/phaseclosurefromSourceReview. E11actual149 merger e0b33 includesquantity exact; manifest315 actual304FILEchecked/Ours13-Theirs1 preserves67extra +locks; sourcefactoryupdate/14nativepending. Originaldataclass/codec WIP misuse correctedbeforeexecution viaoriginaltypedcopier, permanentlesson58mirror, no nativefailureinvented. Source156 receiver3 realSource+deniedexternalstartup/currentPG159STATIC GREEN nativeUNRUN; UID134closewrapper finalB code2471 static/testMODEL10UNRUN, actualSourceBcontext/codec andSYSTEMquery/fill stillOPEN. NativeCPU resources remainClaude8Docker/7ARM.\n'
row='| P5 PAPER MARKET_LOT_SIZE fidelity | Root01a187fc / win-naji / PR160DRAFT | Source33665 twoDomainmodules preservegeneralLOT+distinctMARKET/nativefacts/noLIMITclamp. IndependentRecon e9e1f300 CLOSED0_SOURCE_ONLY, fullmodule/test inverses51oldnodes/legacy2hashes/4H5anchors held.15HOSTWindowslogicPASS0.37 +Ruff/format/mypy4GREEN/currentPG9STATIC GREEN CLEAN. E11source149 consumption updateafterordinarye0b33. Actual9nativepaths(includes15)/LinuxARM/H1-H5/fullgates/defaultfactory/wholeMV20/PAPER/phaseOPEN, CPU8Docker/7ARMHOLD. |'
for root,branch in [(W,'codex/p5-paper-market-quantity'),(R,'main')]:
 p=root/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8').replace('\r\n','\n');marker='## Now (current entries only)\n\n';assert s.count(marker)==1;s=s.replace(marker,marker+note+'\n',1);lines=s.splitlines();idx=next(i for i,x in enumerate(lines) if x.startswith('| P5 PAPER MARKET_LOT_SIZE fidelity |'));lines[idx]=row;assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n');files=['docs/HANDOFF.md']
 if root==R:
  a=R/'AGENTS.md';ab=a.read_bytes();text=ab.decode('utf-8').replace('\r\n','\n');pattern=r'  \(58\).*?(?=\n  \(\d+\)|\n- Live coordination|\n## |\Z)';m=re.search(pattern,text,re.S);assert m
  extra='  Before serializing a producer result, check its exact native type against the original codec.\n  A frozen dataclass is not a BaseModel or Mapping; use its original typed copier when no codec\n  exists, rather than inventing asdict/generic JSON conversion or repairing defaults.\n'
  assert 'A frozen dataclass is not a BaseModel or Mapping;' not in text;text=text[:m.end()]+ '\n'+extra.rstrip()+text[m.end():];assert a.read_bytes()==ab;a.write_text(text,encoding='utf-8',newline='\n');files.append('AGENTS.md')
 for args in [('diff','--check'),('add','--',*files),('commit','-m','docs: record independent quantity source review and typed producer codec rule'),('push','origin',branch)]:subprocess.run(['git',*args],cwd=root,check=True)
 print(str(root)+': '+subprocess.check_output(['git','rev-parse','HEAD'],cwd=root).decode().strip(),flush=True)
body=R/'.cache/integration/market-quantity-pr-body.md';b=body.read_text(encoding='utf-8');b=b.replace('the current default pre-gate, Linux/ARM checks, producer consumption and integrated review remain pending.','the current default pre-gate is GREEN (static, nine affected paths), and the bounded independent source/test/coupling review is closed without findings. Linux/ARM checks on those paths, actual producer consumption and phase-level integrated acceptance remain pending.')
body.write_text(b,encoding='utf-8');subprocess.run(['C:/Program Files/GitHub CLI/gh.exe','pr','edit','160','--repo','prositesa/crypto','--body-file',str(body)],cwd=R,check=True)
