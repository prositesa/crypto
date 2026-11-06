from pathlib import Path
import hashlib
import json
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent
NAME='src/trader/agent/brain/accounts.py';source=ROOT/'.claude/worktrees/p6-attestd-runkinds'/NAME
proof={'owner':'E11 Core/Domain','path':NAME,'original_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'total_leased_paths':40,
 'actual_gap':'Logical remove tombstone is durable before Root action. A genuine knownNOT_STARTED/NONE_PROVEN refusal leaves HOME untouched; existing AccountBook refuses any later HUMAN remove and treats duplicate removal as broken replay.',
 'bounded_goal':'A NEW genuine HUMAN request may attempt physical cleanup ONLY after exact verified preceding typed/native operation completion proves knownNOT_STARTED/NONE_PROVEN. New context/deadline/native current/claim/HOME lease mandatory. No automatic retry, old approval reuse or retry afterUNKNOWN/possibleeffect/inflight.',
 'preservation':'Original account-add/tombstone/history and BRAIN_ADMIN schema immutable. No blanket idempotent duplicate remove; corrupt/foreign/ordinary duplicate replays still refuse. Eligibility derives actual protected verified journal prefix/lineage; caller DTO/bool not authority.',
 'proof_plan':'Use actual old API where possible. If legacy cannot decode new operation kind, explicit pending-E11producer+OLD-account-module prototype witness, not pureGit or missing-new-API proof. Whole existing three E11 new test modules retain allcases; source/static then native/integratedreview/currentgate before merge.',
 'status':'PRECLAIM_ONLY; source/native/phase notaccepted; recovery lookup other debts OPEN'}
out=HERE/'ROOT_REMOVE_RETRY_PREFLIGHT.json';assert not out.exists();out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'));update,checked=api['update'],api['checked']
lines=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM'
line=next(x for x in lines if x.startswith(prefix)).replace('exact39 disjoint','exact40 disjoint')
line+=(' BEFORE source edits E11 exact extension src/trader/agent/brain/accounts.py (39to40): current tombstone prevents a NEW HUMAN physicalremove after genuine knownNOT_STARTED/NONE_PROVEN. '
 'Permit only exact prior native/typed refusal+verified journal lineage; preserve original immutable tombstone/accountadd/schema/history and ordinary duplicate/corrupt replay refusal. '
 'UNKNOWN/inflight/possibleeffect neverretry, no oldapproval reuse/automaticretry. ROOT_REMOVE_RETRY_PREFLIGHT.json, meaningful actual/composedold-account-code witness required; no missingnewAPI witness.')
leaseprefix='  Exactlease (';lease=next(x for x in lines if x.startswith(leaseprefix));assert NAME not in lease
lease=lease.replace('39 paths;','40 paths;').replace('E11 native server dispatch','E11 native server dispatch + exact account-book retry producer')[:-1]+', '+NAME+'.'
rowprefix='| P6 genuine HUMAN LOGOUT/REMOVE producer |';row=next(x for x in lines if x.startswith(rowprefix)).replace('exact39 disjoint','exact40 disjoint')
update(ROOT,checked(ROOT,'git','rev-parse','HEAD'),'docs: claim proven-no-effect human remove retry without relaxing replay',[(prefix,line),(leaseprefix,lease),(rowprefix,row)],
 '- ROOT حُجز إصلاح إعادة طلب الحذف بطلب بشري جديد بعد رفض مؤكد قبل أي أثر. الحالات المجهولة تبقى محجوزة، ويظل سجل الحساب الأصلي محفوظًا؛ هذا اعتماد مفتوح حتى يكتمل إثباته وفحصه.')
