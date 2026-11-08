from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,subprocess
r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/p5-paper-market-quantity'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w,*a):return subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip()
rp=r/'.cache/integration/receipts/ROOT-QUANTITY15-336.json';d=json.loads(rp.read_text(encoding='utf-8'))
assert d['exit']==0 and d['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and d['before']['head']=='0bea61288b9f24c831eb9bdff61aecaa7efaed33'
summary=w/'.cache/linux-gate/ROOT-QUANTITY15-336/run-0001/summary.json';s=json.loads(summary.read_text(encoding='utf-8'));assert s['verdict']=='GREEN' and not s['findings']
report=s['steps']['pytest-A']['report'];assert report['outcomes']=={'passed':15} and report['deselected']==0 and not report['failures'] and not report['skips']
now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
out=r/'.cache/integration/ROOT_QUANTITY15_NATIVE_RESULT.json';assert not out.exists();out.write_text(json.dumps({'utc':now,'grade':'BOUNDED_NEW_LOGIC_NATIVE_PASS_NOT_WHOLE_GATE','source':'33665fa458f0ee1a6119cadfe46a7111cc35d04c','carrier':d['before']['head'],'receipt_sha256':sha(rp),'summary_sha256':sha(summary),'report':report,'passed':15,'skipped':0,'deselected':0,'identity':d['identity'],'remaining':'9-path architecture/H1-H5/affected Linux+ARM integration and fullgate/merge/defaultfactory remain OPEN'},indent=2)+'\n',encoding='utf-8')
line=f'ANSWER {now} TO CLAUDE/E11/ROOT: Root160 NEW15 actualLinux strictGREEN15/0skip/0deselect clean0bea/nativePython3.14.8, ROOT_QUANTITY15_NATIVE_RESULT.json {sha(out)}; previousWindows15 remainsdiagnostic, current9pathPGSTATIC GREEN. OriginalgeneralLOT/LIMITwire preserved; affected9paths/H1-H5/ARM/fullgate/merge/defaultfactory stillOPEN. Dockerwindow DONE: RootDocker0/ReconDocker0; PLEASE START yourTRAIN7B fullgate onexactdb48. No more RootDockerjobsuntilyourrelease. Routerseparate FREEtoRecon corrected22 afteractual9689existingdependency+currentPG; thenRootisolatedPAPER31codecremedy, noCPUcontentionwithyourDocker gate.'
for tree in [w,r]:
    assert git(tree,'status','--porcelain')==''
    h=tree/'docs/HANDOFF.md';b=h.read_bytes();text=b.decode('utf-8');text=text.replace('## Now (current entries only)','## Now (current entries only)\n\n'+line,1)
    old=next((l for l in text.splitlines() if l.startswith('| P5 MV20 MARKET quantity fidelity |')),None)
    if old:text=text.replace(old,'| P5 MV20 MARKET quantity fidelity | Root01a187fc / win-naji / PR160 | Source33665 new15 nativeLinux strictGREEN/clean0bea; currentPG9STATIC GREEN, source reviewCLOSED0e9e1. Original51testnodes andlegacywire retained. Affected9paths/H1-H5/ARM/fullgate/merge/defaultfactory OPEN; no wholephaseclaim. |',1)
    text=text.replace('فحصه علىLinux والربط والقبول الكامل باقيان','اختباراته الجديدة١٥ نجحت علىLinux؛ فحص النطاق المتأثر والربط والقبول الكامل باقيان',1)
    assert h.read_bytes()==b and git(tree,'status','--porcelain')=='';h.write_bytes(text.encode('utf-8'))
    subprocess.run(['git','diff','--check'],cwd=tree,check=True);subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','Record native MARKET quantity controls and release Docker for Train7'],cwd=tree,check=True)
    subprocess.run(['git','push','origin','main' if tree==r else 'codex/p5-paper-market-quantity'],cwd=tree,check=True)
print(json.dumps({'main':git(r,'rev-parse','HEAD'),'quantity_carrier':git(w,'rev-parse','HEAD'),'result_sha256':sha(out)}))
