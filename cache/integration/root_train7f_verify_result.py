from pathlib import Path
from datetime import UTC,datetime
import hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');D=R/'.cache/claude-85437152/train7-20261107/train7f'
def run(a):return subprocess.run(a,cwd=R,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def git(*a):return run(['git',*a])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
merge='2c463a9767ef97a152718a60f6014241ea954bc1';gated='d5187e9012b7a25860e3dc4b54da8b88e95365d0'
assert set(git('diff','--name-only',gated,merge).splitlines())<= {'docs/HANDOFF.md','AGENTS.md'}
git('merge-base','--is-ancestor',merge,'origin/main')
prs=[]
for n in [168,25,48,51,68,106,124,128,131,135,136,140,142,158,163]:
    p=json.loads(run(['C:/Program Files/GitHub CLI/gh.exe','pr','view',str(n),'--repo','prositesa/crypto','--json','number,state,headRefOid,mergeCommit,mergedAt']))
    assert p['state']=='MERGED' and p['mergeCommit'];git('merge-base','--is-ancestor',p['headRefOid'],merge);prs.append(p)
out=D/'ROOT_VERIFIED_MERGE_RESULT.json'
out.write_text(json.dumps({'grade':'ACTUAL_CARRIER_AND_14_COMPONENT_PRS_MERGED_NOT_PHASE_ACCEPTANCE','utc':datetime.now(UTC).isoformat(),'gated_head':gated,'actual_merge':merge,'nondoc_blob_diff':[],'prs':prs},indent=2)+'\n',encoding='utf-8')
# Preserve the real diagnostic output before source author proceeds.
rp=R/'.cache/integration/receipts/ROOT-N1-BOOL-AF7-ARM.json';r=json.loads(rp.read_text(encoding='utf-8'));assert r['exit']!=0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=Path(r['worktree'])/'.cache/linux-gate/ROOT-N1-BOOL-AF7-ARM/run-0001/router-pytest-A.log';copy=rp.with_suffix('.router.log');copy.write_bytes(raw.read_bytes())
flags=json.loads(next(s.split(' ',1)[1] for s in raw.read_text(encoding='utf-8').splitlines() if s.startswith('SYSTEMCLOCK_REGISTERED_CONTEXT_BOOL ')))
assert len(flags)==24 and [k for k,v in flags.items() if not v]==['fills_received_in_original_deadline']
(rp.parent/'ROOT_N1_BOOL_CAUSE_RESULT.json').write_text(json.dumps({'grade':'ACTUAL_REGISTERED_CONTEXT_DIAGNOSTIC_NOT_N1_ACCEPTANCE','head':r['before']['head'],'receipt_sha256':sha(rp),'raw_sha256':sha(copy),'flags':flags,'scope':'Immediate sameTask diagnostic observed only original fills/deadline conjunct false; 23otherchecks true. Recon determines lower-bound versusexpiry and exactissuance/hotpathcause before repair; no budgetwaiver.'},indent=2)+'\n',encoding='utf-8')
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO CLAUDE/RECON/ROOT: INDEPENDENT VERIFIED TRAIN7 merge PR168 head04347b6b15303ddf0285bbcda011b7c0ac801693 -> {merge}; actualGitHub14containedPRs allMERGED, exactheads ancestral; non-docblobdiff fromgatedd518 empty. ROOT_VERIFIED_MERGE_RESULT SHA{sha(out)}. Removed completed serial/PR142repair rows; retained actualSI9+default+charterproducers undercurrentowners, no phaseclosure. Actual N1af7 diagnosticRED1/CLEAN32.02s: fills_received_in_original_deadline ONLYfalse, 23othersinclcomplete true; canonicalraw/result saved, Reconowns exactlifetimecause/remedy, no time/guardwaiver. HTTP07cc localmask/static1GREEN currentPGrunning, onlyfailedMANUAL1 afterterminal.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
prefixes=('| TRAIN7 original PR142 shell-prefix fixture remedy |','| TRAIN7 inherited PR142 RED repair |','| Full gate serial schedule |','| P6 SI9 root-only unrestored startup producer |')
lines=[]
for s in new.splitlines():
    if s.startswith(prefixes):continue
    if s.startswith('| P6 SI9 authenticated initialization and recovery |'):
        s='| P6 SI9 authenticated initialization and recovery | Root coordinator / Claude SI9 source; PR166 DRAFT | TRAIN7 foundation and private-source PR142 actually MERGED via PR168/2c463a976, full56708each+target2857 qualified. Actual Root init/vault kernel and workshop bench delivered153ea; two precise existing-export-before-owner-write and strict mount-ID remedies authorized, Claude samewriter/sameintegratedreview/finalcoherentpacket next. Native UID/FD/image/init/startup, actual release/deploy and full5/6 acceptance remainOPEN; no keymove/RouterOS/LIVE grant. |'
    if s.startswith('- ٥ و٦ ما زالتا مفتوحتين:'):
        s='- ٥ و٦ ما زالتا مفتوحتين: دُمجت الدفعة٧ فعليًا مع١٤طلبًا بعد نجاح٥٦٬٧٠٨اختبارات بكلجزء و٢٬٨٥٧علىالراوتر. المتبقي دورةPAPER الفعلية وحفظها واسترجاعها، المصالحة والتشغيلالافتراضي، وتهيئةالخزنة وعزلها ثم النشر والقبول. كلاودييكملالخزنة، وكوديكسيشخّصHTTP وفريقهيكملالحفظوالسعر؛ اختباراتالمصالحةحددت شرطالوقت كموضعالرفض وجارٍ إصلاحالسبب.'
    lines.append(s)
assert h.read_text(encoding='utf-8')==old;h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
git('add','docs/HANDOFF.md');print(git('commit','-m','Verify TRAIN7 merge and retain only current phase blockers'),flush=True);print(git('push','origin','HEAD'),flush=True)
