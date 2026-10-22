"""Close the immutable RED epoch and publish the SAME-owner bounded next repair claim."""
import hashlib
import json
from pathlib import Path
import subprocess
from datetime import datetime, timezone, timedelta

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')=='354b3dbfcb4e97f192039cc430084387ddc533c2'
assert not git('status','--porcelain')
audits={'combined-whole-completed-root-audit.json':'eb55880e607e36ce7f9ab6d45869595fc8009e1e62b09cd07e3f937672a34d69','combined-whole-RED-independent-completed-peer-r11-v3.json':'516aaf9db310ff7254eb82a18de4ab9eaf1a654561ba61982cd47f21b52f7173'}
assert all(sha(here/n)==d for n,d in audits.items())
freeze=load(here/'combined-whole-before.json')
assert all(sha(root/n)==d for n,d in freeze['pins'].items())
assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
paths=['src/trader_domain/funding_history.py','tests/architecture/test_venue_static.py','tests/unit/domain/test_funding_history.py']
stamp=datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
claim={'status':'SAME_OWNER_CLAIM_BEFORE_ACTUAL_VENUE_GUARD_REPAIR','machine':'win-naji','session':'01a16039-a535-7ca0-9f5f-3036fa31388a','head_before_claim':git('rev-parse','HEAD'),'paths_preimages':{n:sha(root/n) for n in paths},'closed_original_whole_RED_audits':audits,'scope':'Native type refusal first; call existing require_binance_segment on same venue before explicit COIN_M restriction. Register exactly one guarded site; original scanner remains intact and its inventory count explicitly becomes original14 plus new1. Extend native foreign-venue and scanner negative controls, retain all old assertions. No venue admission beyond COIN_M.','forbidden_changes':['ledger','baseline','gate','locks','financial limits','provider or router actions'],'next':'Commit and normal sync claim BEFORE actual candidate adoption. Source/static dual review then focused original Linux gate plus causal guard removal control; new whole justified after actual source repair.'}
claim_path=here/'venue-guard-repair-actual3-claim-root-v1.json'; assert not claim_path.exists()
claim_path.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
hf=root/'docs/HANDOFF.md'; raw=hf.read_bytes(); text=raw.decode('utf-8')
anchor='## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
note=f'''\n\n- {stamp} Riyadh SAME win-naji/Codex01a16039 ACTIVE. Combined whole
  R11-QUALITY-FUNDING-CANONICAL/run0001 TERMINAL RED: BOTH legs24561PASS/
  6FAIL/3collect/115skip/0deselect. Original5FAIL+3collect fingerprints and
  skips unchanged, original6mypy exact; sole NEW failure VEN-1 at
  funding_history._instrument, unlisted explicit COIN_M branch. It already
  rejects foreign/nonCM inputs; this is architectural registration/guard debt,
  not evidence that foreign instruments were admitted. Host24bdaf10/root
  eb55880e/independent516aaf9d CLOSED raw3+summary/frozen980/SAME2/981/
  HEAD/origin/clean status; epoch released only after BOTH reviews. Metadata
  auditor host-payload assumption stops retained separately from product RED.
  Native172/canonical139/funding449 focused evidence retained; component
  acceptance remains PENDING, fullR11/69(38T+4A+18P+9K)/ENTRY INCOMPLETE.
  EXACT NEXT actual3 CLAIM before code: src/trader_domain/funding_history.py,
  tests/architecture/test_venue_static.py, tests/unit/domain/test_funding_history.py.
  Preimages/scope: venue-guard-repair-actual3-claim-root-v1.json. Preserve exact
  native refusal before protocols and original fixed ValueError; existing
  require_binance_segment on SAME value BEFORE COIN_M branch, register only
  that one site. Original14 inventory becomes explicit14+1, scanner body and
  all old asserts remain; negative guard controls plus Bybit/OKX refusals.
  Commit/sync this claim BEFORE adoption; cache source/static dual review,
  focused Linux verification then justified combined whole. No ledger/limit
  waiver. Root sole actual/HF/SAME2 writer; helpers disjoint cache only.
  PARALLEL completed CACHE evidence: SI3 private atomic writer sourceecaa37a9/
  testddadc7db,53 observed PASS per x64A/B+ARMA/B (distinct epoch union, original
  x64A harness92 retained). Rootd13a3fbd/peerd01503ad CLOSED. Finite10causal
  controls TERMINAL10 first-oracle failures, packetbea15bec/rootf5750136;
  independent causal audit pending. AW01 proves reason taxonomy only, later
  asserts uncredited; AW06 lost collision and AW08 masked active control real.
  No publicwriter/held-owner/5s/generation/nonce/powerloss/actualSI3 acceptance.
  Private frame fixture52x4 observed208cases, packet8bb27989/rootba81ad40/
  peereeaa8fc2 CLOSED; no productionB8 owner, CFE-S01 scope blocker retained.
  Finite7 causal METADATA preparing, no execution granted yet. Rolecard additive
  PORTFOLIO rev2f6439402 reviewed prose; base6 unchanged, no prompt activation.
  Kernel owner/UTC/duration design stays cache only. UTC event enclosure remains
  unproved and failclosed. No accounts/models/mail/deploy/paid/reset/new decision.
'''
assert text.count(anchor)==1
text=text.replace(anchor,anchor+note,1)
arabic='- 2026-10-22: الفحص الشامل انتهى بنتيجة حمراء:24,561 نجاحًا لكل تشغيل،\n  مع نقص معماري جديد في تسجيل حارس سوق التمويل؛ التصحيح المحدد قيد العمل.\n  اختبارات الخزنة وحدود الرسائل نجحت مركّزًا؛ R11 كاملًا غير مكتمل.\n\n'
header='## ملخص للمستخدم (Arabic summary for the user)\n\n'; assert header in text
text=text.replace(header,header+arabic,1)
lines=text.splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('| P4 chunk B (R8-R14,'):
        columns=line.rstrip('\r\n').split('|'); columns[3]=' ACTIVE SAME root01a16039/win-naji combinedwholeRED24561/leg, soleNEW VEN-1; raw/rooteb55880e+peer516aaf9d CLOSED980/SAME2/981. Claim actual3 exact venue guard/register/refusal controls BEFORE code; commit/sync then review/focused/whole. OriginalRED/fullR11 incomplete. '; lines[i]='|'.join(columns)+'\n'
    elif line.startswith('| Decision-quality uplift '):
        columns=line.rstrip('\r\n').split('|'); columns[3]=' ACTIVE CACHE. Frame52x4 packet8bb27989/rootba81ad40+peereeaa8fc2 CLOSED; finite7 metadata preparing, no productionB8 owner. PORTFOLIO additive rev2f6439402 prose only. Prior rolecards/cohort74x4 unqualified for timing/economics retained. '; lines[i]='|'.join(columns)+'\n'
    elif line.startswith('| Linux SAFE BOX foundation '):
        columns=line.rstrip('\r\n').split('|'); columns[3]=' ACTIVE CACHE. Reader70x4 accepted; atomic kernel53x4 distinctepoch union rootd13a3fbd+peerd01503ad CLOSED, originalharness92 retained. Finite10 packetbea15bec/rootf5750136 CLOSED first-oracle only, peerpending. Publicowner/5s/generation/nonce/SI3 still INCOMPLETE. '; lines[i]='|'.join(columns)+'\n'
assert hf.read_bytes()==raw
hf.write_bytes(''.join(lines).encode('utf-8'))
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index=memory/'MEMORY.md'; iraw=index.read_bytes(); first,tail=iraw.split(b'\n',1)
assert first.startswith(b'- [AI trader desktop app]')
index.write_bytes(b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME combinedwholeRED24561/leg soleNEW VEN-1, dualaudit CLOSED980/SAME2/981; actual3 guard repair claimed before code. Cache kernel53x4/frame52x4 closed; no fullR11 acceptance (2026-10-22)\r\n'+tail)
topic=memory/'project_ai-trader-desktop.md'; traw=topic.read_bytes()
topic_note=f'\r\nSAME {stamp} root01a16039 ACTIVE: combinedwhole R11-QUALITY-FUNDING-CANONICAL/run0001 RED both24561PASS/6FAIL/3collect/115skip/0deselect; original5fail+3collect+6mypy unchanged, soleNEW VEN-1 funding_history._instrument unlistedbranch. Host24bd/rooteb55880e/peer516aaf9d CLOSED actual980/SAME2/981/head/status beforeepochrelease. Cache kernel53x4 distinctepochunion rootd13a3fbd/peerd01503ad and frame52x4 rootba81ad40/peereeaa8fc2 CLOSED; causal10 packetbea15bec/rootf5750136 first-oracles only/peerpending; framecausal7 metadataonly. OriginalREDs immutable/no productionSI3/B8. NEXT actual3 claim in HF+venue-guard-repair-actual3-claim-root-v1.json: nativefundinghistory guard+exactlistedsite+foreignvenue/scannercontrols, originalscannerandlimitsretained; commit+sync BEFOREactualadopt; focusedLinux+causalguard thennewwhole. FullR11/69/18P/ENTRY/UTCconsumers/owner5s/learning/economics INCOMPLETE. Sameproject/main/sharedmemory; rootsoleactualwriter, disjointcachehelpers, no deploy/account/model/mail/paid/reset/newdecision.\r\n'
assert topic.read_bytes()==traw
topic.write_bytes(traw+topic_note.encode('utf-8'))
print(json.dumps({'claim':str(claim_path),'sha256':sha(claim_path),'HF':sha(hf),'memory_index':sha(index),'same_topic':sha(topic)}))
