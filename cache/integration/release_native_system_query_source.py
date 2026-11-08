from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO')
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-close-supplier-v1/system-query-v1'
proposal=q/'SYSTEM_QUERY_FILL_CAUSAL_PROPOSAL.json'
assert hashlib.sha256(proposal.read_bytes()).hexdigest()=='ee2276e10fba9ddebb7f082729954d91e06157c3ac95e63bda7f64ab2f78176c'
data=json.loads(proposal.read_text(encoding='utf-8'))
result={
    'utc':datetime.now(timezone.utc).isoformat(),
    'owner':'Root01a187fc delegates existing SAME134 to uid_peer_causal_repair / win-naji',
    'status':'PRECISE_SOURCE_LEASE_RELEASED_NOT_ACCEPTANCE',
    'proposal_sha256':hashlib.sha256(proposal.read_bytes()).hexdigest(),
    'base_requirement':'Ordinary integrate frozen Root159 b6d936ca1a0e0df0522c9c27cf280b6715684252 (includes released157 originalSYSTEM recovery) before OMS runtime edits. Preserve all conflict stages, no rebase/reset and no Source156 authored files.',
    'source_scope':data['proposed_source_scope_not_yet_leased'],
    'additional_metadata_node_lease':'src/trader/sys/service/runtime_inputs.py ONLY original NativeOrderRecords/actor construction or adjacent once-only native binding node needed to bind the SAME runtime/Engine/Journal/Writer/Clock/financial/finite actor before SYSTEM dispatch. No _start_execution/default routing/read permission or old recovery body changes; Root reviews exact inverse.',
    'tests':data['proposed_tests_not_yet_leased'],
    'financial_disposition':[
        'Original DurableRiskRepository.commit_reconciliation and RiskPublicationRepository.complete_reconciliation_pending explicitly support empty lifecycle/candidates with the SAME actual predecessor, verified physical ledger and unchanged digest. Reuse those original methods unchanged.',
        'SYSTEM-only: ZERO fabricated H1 Fill/Terminal/Unknown or reservation transfers; exact original risk ledger/digest and conservative existing holds retained. A query with real reducing fills still writes actual original OMS FillRow, signed realizedPnL, exact commissions/asset/event/earliest reception and native order/evidence/snapshot/audit/outbox in SAME FULL.',
        'Mixed selected PRIMARY plus SYSTEM: retain complete original compare/read/verdict/all-selected equality. Only original actual PRIMARY lifecycle advances its financial chain; no stripped read or pretend PRIMARY subset.',
        'No new financial ledger/table/Writer or cash math, no no-op encoded successor to manufacture a changed hash. If original financial verifier rejects new physical SYSTEM rows, preserve measured refusal and fix its genuine protocol under a separately precise review, never bypass it.',
        'Before and after genuine nonzero reducing quantity/PnL/commission publication, invoke actual original financial verification and compare exact account/positions and monetary fields. A zero-valued fixture or callback-shaped fake owner does not close this obligation.'
    ],
    'custody_and_effects':[
        'Original SYSTEM DispatchRecord and canonical request bind actual reducing side, Scope, key/CID, family, trade_id and original Cover/intent-plan lineage. No parent entry ReservationSpec may donate side/trade_ref or availability.',
        'Native E2 snapshot is issued only at genuine original TX1/TX2/O2 under once-bound original native actor and actual timing/settings; legacy rows remain HELD, never retro-stamped. Original unbound legacy behavior stays exact.',
        'Original apply_evidence and trade_step own order/trade policies. Persist and route actual PROTECT_FILL/VERIFY/ADOPT/UNKNOWN/terminal effects through their actual bound Cover/Source handling; do not silently discard effects as entry-only.',
        'Recon owns Source-issued pass/Task/read/Writer/account/Cover context, inventory and Source consumer. UID publishes precise supplier ABI/checkpoint to Recon; no generic callback/proof registration and no Source file writes.',
        'ONE actual retained job/current source/physical FULL before receipt, observer-independent final B install/retire, no new pool/lifetime/ready flag or relaxed UNKNOWN/safety behavior.'
    ],
    'validation':'Source preflight/inverses, exact AST selectors/functional waits, current mandatory pregate/affected architecture and imports, actual native positives and causal refusals, integrated review/gates/verified merge remain required. Docker/router HOLD until Claude release; prior Guard32/System1332/Source6 reused only within their unchanged scope.',
    'merge_ack':False,'phase_acceptance':False,
}
out=q/'ROOT_SOURCE_LEASE_AND_FINANCIAL_DISPOSITION.json'
assert not out.exists()
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
sha=hashlib.sha256(out.read_bytes()).hexdigest()
def git(*a):
    return subprocess.check_output(['git',*a],cwd=r,text=True,encoding='utf-8').strip()
assert git('status','--porcelain')==''
h=r/'docs/HANDOFF.md'; before=h.read_bytes(); s=before.decode('utf-8')
now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line=(f'ANSWER {now} TO CLAUDE/UID/RECON: RELEASE UID SAME134 actualSYSTEM snapshot/query/fill producer '
      f'ee2276 per ROOT_SOURCE_LEASE_AND_FINANCIAL_DISPOSITION.json {sha}. '
      'NEWsystem_orders repository+system_query native supplier; exact Journal reserve/sent/close/never-sent hooks, '
      'OMS separateSYSTEM plans/all-selected digest/wholebatch pending branch, minimalOMS-runtime and '
      'NativeOrderRecords adjacent metadata binding ONLY. OrdinaryRoot159b6 (includes157) first; no Source156 '
      'authoredfiles/newledger/PRIMARYalias/parententryreservation donation. Originalfinancial commit+complete '
      'empty-lifecycle path sourcequalified unchanged: SYS-only verifies actualsamehead+ledger/no artificial '
      'successor or release; actualFillRows/PnL/commissions/effects/sourceaccount sameFULL stillmandatory. '
      'MixedPRIMARY originalmath kept. Genuine TX1/TX2 snapshots only, no legacyretrofill; actualactor/Task/read '
      'origin and closed originalcensus required. Root reviews suppliedcode and fullnonzeromonetary controls; '
      'Recon owns inventory/query/context/A-B/finalmarker consumer. Codelease is NOT acceptance, allnativeHOLD '
      'untilClaude8Docker/7ARMrelease; no Guard32/System1332/Source6 replay.')
anchor='## Now (current entries only)'; assert s.count(anchor)==1
s=s.replace(anchor,anchor+'\n\n'+line,1)
old=next(x for x in s.splitlines() if x.startswith('| P5 native Guard work supplier |'))
new=old.replace('then SYSTEMquery/fill proposal ee2276 awaiting Root technicaldisposition', 'then precise SYSTEMquery/fill producer ee2276 RELEASED per Root '+sha[:12]+'; original zero-lifecycle financial verifier retained/no entry donation')
assert old!=new;s=s.replace(old,new,1)
assert h.read_bytes()==before and git('status','--porcelain')==''
h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=r,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=r,check=True)
subprocess.run(['git','commit','-m','Release genuine SYSTEM query and fill producer with original financial checks'],cwd=r,check=True)
subprocess.run(['git','push','origin','main'],cwd=r,check=True)
print(json.dumps({'main':git('rev-parse','HEAD'),'disposition_sha256':sha}))
