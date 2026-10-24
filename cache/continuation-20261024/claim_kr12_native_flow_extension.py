from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-kr12-aggregate';cache=root/'.cache/continuation-20261024'
def git(where,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=where,text=True,encoding='utf-8').strip()
name='src/trader_domain/risk_state.py';data=(tree/name).read_bytes();base=subprocess.check_output(['git','show','7c821ff47ff7e9677e1f2b505421b06f63bb7d3f:'+name],cwd=root)
assert data==base,'new path must be unchanged before claim'
p=cache/'h4-execution/packs/kr12-proposal/claim-extension-native-flow.json';assert not p.exists()
record={'status':'CLAIMED_BEFORE_SOURCE_EDIT_WAIT_SYNC','scope_added':[name],'preimage_sha256':hashlib.sha256(data).hexdigest(),'owner':'Codex01a16a93 / handoff_audit / win-naji; codex/p4-kr12-aggregate','purpose':'Native typed audited separate reference_flow vs unit_flow; no donor/model-copy ledger surgery, no engine/store source changes. R booked by worst-case component delta remains fixed; trip NAV/DD units use p_last component delta. Same-arg default remains original.','property_scope':'Normal aggregate R-E uses approval equity; stored trip-ledger R-E is explicitly NOT claimed neutral for dual flows. Trip NAV/DD and aggregate approval R-E are separately flow-neutral. Existing same-arg original ledger invariant remains unchanged.','required_controls':['USD stale deposit/withdrawal','activation','exactly-once flow replay','p_last/par and no quote','old optional-field absence/serialized bytes','all prior held observation/fault conditions preserved']}
p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
block='''
- 2026-10-24, Codex01a16a93 / handoff_audit / win-naji: KR12 CLAIM EXTENSION BEFORE EDIT.
  Add ONLY src/trader_domain/risk_state.py to existing12path task, exactpreimage in
  h4-execution/packs/kr12-proposal/claim-extension-native-flow.json. No engine/store edits.
  APIr1 review found stale-FLOW vs p_last-trip valuation mismatch; do NOT fix by changing
  KR1FLOW factor or revaluing bookedR. Native typed operation separates unitflow(p_last
  equitydelta) and referenceflow(worstcase componentFagg), under existingflow_id/CAS audit.
  Existing .flow(x) and optionalNone serialization stay byte-identical. New dualflow has
  explicit valuation purposes: aggregateapproval R-E neutral; tripNAV/DD neutral. Stored
  trip-ledger R-E changes by Fref-Funit and is NOT falselyclaimedneutral. PLAN415-418,
  KR121554-1558/P4AMD101869-1872 are bound without changing defaultlimits or actualquoteages.
  PeerAPIr1 also found negativeequitytrip projection, UNKNOWNvenueheadroom parity and
  unrelatedheldfault release hazards; author fixes/controls pending, no sourceacceptance.
  ROOTpublishedclaim/sync required before writing addedpath; agent onlysourcewriter thereafter.
'''
message=cache/'kr12-native-flow-claim.txt';message.write_text('docs: claim native dual-purpose settlement flow bookkeeping\n',encoding='utf-8')
records=[]
for current,branch in [(tree,'codex/p4-kr12-aggregate'),(root,'claude/project-status-remaining-dd262f')]:
    assert git(current,'branch','--show-current')==branch and not git(current,'diff','--cached','--name-only')
    p=current/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
    assert 'KR12 CLAIM EXTENSION BEFORE EDIT' not in text
    p.write_text(text.replace(marker,marker+block,1),encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=current,check=True)
    assert git(current,'diff','--cached','--name-only')=='docs/HANDOFF.md'
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=current,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=current,check=True)
    records.append({'branch':branch,'head':git(current,'rev-parse','HEAD')})
(cache/'h4-execution/packs/kr12-proposal/claim-extension-publication.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
