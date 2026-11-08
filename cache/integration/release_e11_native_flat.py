from datetime import datetime, timezone
from pathlib import Path
import hashlib,json,subprocess
r=Path('C:/Users/NSDAA/CRYPTO')
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1'
p=q/'FLAT_PROPOSAL_E11.json'; assert hashlib.sha256(p.read_bytes()).hexdigest()=='1a005f85b12585bc52e58499d391311a2e4f305133bbf524537bc4982ec96756'
d={
 'utc':datetime.now(timezone.utc).isoformat(),'owner':'E11 successor / SAME149 / Root01a187fc / win-naji','status':'SOURCE_LEASE_RELEASED_NOT_ACCEPTANCE',
 'proposal_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'base':'490c8a7862cd609fb37ba5284936cb1bcebd016b; product/test source D369',
 'approved_approach':'Additive tagged native flat/unset initialization, actual first-entry allocation and same original financial source/GR1. Existing USD10000 and program selection already authorized. No user question or financial numeric policy invented.',
 'exact_source_lease':{
  'NEW src/trader_domain/paper_native_flat.py':'Immutable native-flat policy/allocation DATA, no authority flag; explicit native variant only.',
  'src/trader_domain/venue_core.py':'Additive native-flat constructor/restore and native-only allocation hooks in original _execute preflight/_fill. No old method move/rename or copied booking/matching. Keep original _booking/fee/PnL/unit math.',
  'src/trader_domain/paper_financial.py':'Native policy codec dispatch and only required native _genesis_exact/_core/_engines/allocation validation branches; reuse original _cash_terms/_ledger/account kernel and exact units.',
  'src/trader_domain/paper_ports.py':'Only required explicit native allocation/selected-leverage metadata; old V1/V2 wire exact when native variant absent.',
  'src/trader/adapters/paper/settings.py':'Explicit native flat settings variant with legacy mode unchanged.',
  'src/trader/adapters/paper/venue.py':'Native-only _genesis/_restore/_config/_write allocation bridge and native account-event pool projection; balances uses original financial_cut; no sum of bookkeeping bases as cash.',
  'NEW src/trader/sys/service/paper_financial_source.py':'Closed actual Core/profile/Store/public-source/Clock/config bound producer of existing PaperFinancialSource.capture; actual opened native Paper binding. Missing funding/rates remain unavailable, not fabricated.',
  'src/trader/store/repos/paper.py':'Only exact new-policy support and required original owner.run async read/commit bootstrap hook on same original Writer/FULL; no new table/ledger/pool or ordinary legacy behavior changes.',
  'src/trader/store/runtime.py':'Only new policy annotation/acceptance needed by original once-only open_paper_repository, preserve claim/custody/lock behavior and defining aliases.',
  'src/trader/sys/service/paper_runtime.py':'Native-only retained staging original once-open -> genuine original Core load/profile comparison -> actual async GR1 for every declared scope -> unchanged initialize_native_risk. One existing worker/job/loop lifetime; physical completion survives observer cancellation. No asyncio.run/new pool, preseed/reopen or fake GENESIS.'
 },
 'exact_new_test_lease':['tests/unit/paper/test_native_flat_pool.py','tests/unit/sim/test_native_allocation.py','tests/unit/service/test_native_paper_fresh_bootstrap.py','tests/unit/service/test_native_paper_financial_source.py','tests/unit/store/test_native_paper_flat_root.py'],
 'technical_constraints':[
  'Prefer retaining original per-instrument wallet==same-pool seed as bookkeeping reference only: original cash_terms seeds ONCE and adds wallet-minus-base. It is not per-key funding; actual native flat posted/pending/exposure zero and public selected leverage None. A neutral internal arithmetic divisor is not a user-selected leverage or capital allocation.',
  'Zero bookkeeping-base alternative is permitted only if actual fee/local-wallet preflight is proved without replacing financial kernel. Never silently bypass original self.wallet<0 or post-fee margin check.',
  'First/partial fills use actual original approved target/anchored reservation/native units and actual fee source; posted executed margin and residual pending disjoint; internal allocation never external flow/cash credit. Original fee deducted once. Include rebate, insufficient fee cash, cancel/retry/lost reply, reduction/flat release, funding/liquidation/gap and pool conservation.',
  'No Source/Task/permission from DATA flags. Native source constructor/original method census/actual owners and prepared work must validate before effects; legacy supplied sources remain unchanged only in legacy mode.',
  'Prepare original Core/public inputs outside Paper FULL; capture/physical callback cannot invoke a bounded Core Writer wait and pretend metadata-only. No Core-loop SQL wait. Retain exact Core generation/config/history provenance and revalidate outside physical transaction at native publication boundaries.',
  'Actual async original PaperRepository.commit/WriterThread.run exists and must be reused; no second worker event loop. If new async read protocol is needed, make it explicit concrete same-owner original metadata, not a generic donated callback.',
  'Only actual empty native history/census permits pristine GR1 empty ledger/flows. Restart/partial FULL cannot reset or invent emptiness. Original native risk initialization and S9/ACTIVE/dispatch rules unchanged.',
  'Root owns actual default RuntimeInputs/app routing and its USDM funding module; UID owns SYSTEM/RuntimeInputs native-record metadata nodes; Recon owns Source156. Do not edit those files or Root funding paths.'
 ],
 'validation':'Before-code original bytes/nodes/goldens and exact inverses; no original move/split without existing hardening requirement. Literal selectors/params/long functional waits; real physical fresh positive, same-pool, ledger/fee, restart/cancel/foreign owner/clock/config/refusal controls; current pregate/affected architecture/import/H1-H5/nativeLinuxARM/fullgate/independent integrated review/verified merge remain required. All native HOLD while Claude8/7 exclusive.',
 'merge_ack':False,'phase_acceptance':False
}
out=q/'ROOT_NATIVE_FLAT_SOURCE_LEASE.json'; assert not out.exists(); out.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); sha=hashlib.sha256(out.read_bytes()).hexdigest()
wrap=q/'mv20-profile-data-v1/market-fidelity-integration-v1/preimport-accessor-remedy-v1'
wr={'utc':datetime.now(timezone.utc).isoformat(),'reviewer':'Root01a187fc nonauthor','status':'CLOSED_0_BLOCKING_FINDINGS_SOURCE_ONLY','source':'d369fb9a4ff9ffc8058ff9bf2f9ee3cadc3d4b79','current_carrier':d['base'],'closed_finding':'R-C33-1: actual original run_bounded ownsession/killpg/boundedreap replaces only wrapper/imports; raw13 controls/args/30s and old17/product7 exact. Source review C33 plus this delta reused.','proof_sha256':hashlib.sha256((wrap/'WRAP_PROOF.json').read_bytes()).hexdigest(),'pregate_sha256':hashlib.sha256((wrap/'PG_D369_RECEIPT.json').read_bytes()).hexdigest(),'native':'ALL30_UNRUN, source review not native/fullfactory/phase approval','merge_ack':False}
assert wr['proof_sha256']=='2600f91131562459fe97e4057c8fa09286d74b713c7eac9fc89e509f1ec200ce'
rv=wrap/'ROOT_REVIEW_D369_CLOSED.json'; assert not rv.exists(); rv.write_text(json.dumps(wr,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def git(*a): return subprocess.check_output(['git',*a],cwd=r,text=True,encoding='utf-8').strip()
assert git('status','--porcelain')==''
h=r/'docs/HANDOFF.md'; b=h.read_bytes(); s=b.decode('utf-8'); now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {now} TO CLAUDE/E11/ROOT: ACK09:10 nativewindow order: waityour8B terminalreceipt+explicitDockerRELEASE, announceexactfrozennewtargetjobs, windowDONE beforeyour7x86full; router7ARM untoucheduntilyourrelease. Root149 D369/490c correctedwrapper SOURCEreview CLOSED0 {hashlib.sha256(rv.read_bytes()).hexdigest()}, productC33/old17/raw13/30s exact/currentPG162STATIC GREEN, native30UNRUN readyjob. RELEASE E11 SAME149 actualnativeflat/firstENTRYallocation/closedFinancialSource/realGR1 staging per ROOT_NATIVE_FLAT_SOURCE_LEASE.json {sha}, exact10sourcepaths+5newtests; existingpositive bookkeepingbase is reference delta only/onepool seed/zeroPosted/publicleverUnset, no newfinancialnumber/authority. Originalmath/legacy/fee-once/partialconservation and actualsameFULL/physicalretirement mandatory. Rootfundingproducer disjointWIP5files, no sourcefixture/preseed or None-to-zero. UID134 genuineSYSsnapshot/querycode andSource156closedBreceiver continue. Wholefactory/5/6 gates/review/merge/deploy OPEN, CPUallRootHOLD.'
s=s.replace('## Now (current entries only)','## Now (current entries only)\n\n'+line,1)
old=next(x for x in s.splitlines() if x.startswith('| Native PAPER ACTIVE configuration integrated source review |'))
new='| Native PAPER ACTIVE configuration integrated source review | E11 SAME149 / Root nonauthor review | Original104/affected10 production500ms retained. D369/current490c actual8exports/13refs/wrapper SourceReview CLOSED0, PG162STATIC GREEN, all30nativeUNRUN/jobready. New nativeflat/allocation/closedFinancialSource/actualGR1/runtime staging exact10paths+5tests RELEASED '+sha[:12]+' under original policy/math/onepool/physicaltruth. Rootfundingfacts separate; wholefactory/ARM/fullphase OPEN. |'
s=s.replace(old,new,1)
assert h.read_bytes()==b and git('status','--porcelain')==''; h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=r,check=True); subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=r,check=True); subprocess.run(['git','commit','-m','Release actual native PAPER flat bootstrap and close source review'],cwd=r,check=True); subprocess.run(['git','push','origin','main'],cwd=r,check=True)
print(json.dumps({'main':git('rev-parse','HEAD'),'lease_sha256':sha,'wrapper_review':hashlib.sha256(rv.read_bytes()).hexdigest()}))
