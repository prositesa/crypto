from pathlib import Path
import hashlib
import json
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent
NAME='src/trader/sys/service/server.py';SOURCE=ROOT/'.claude/worktrees/p6-attestd-runkinds'/NAME
proof={'owner':'E11 Domain/Core ONLY; no Root/UID/p6 concurrent edits','path':NAME,'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
 'effective_contract':'V4 6e8f40c9 + Root V3/V4 ready/deadline ACK, exact38 existing paths unchanged',
 'reason':'Actual _application route has closed list excluding new AccountOperationReportV1, so an otherwise valid new report disconnects runner. Actual coherent consumer must dispatch this DATA; existing public DTO is never physical completion authority.',
 'allowed_delta':'One closed application dispatch into real Runtime/account-operation owner; exact published request and actual fsynced UID1120 terminal-prefix correlation before any terminal state. Unknown/uncommitted or conflicting report cannot mint completed effect, retire physical cleanup debt or activate account. Preserve all old application types/peer/frame/epoch/timeout contracts.',
 'total_leased_paths':39,'new_uid_or_authority':False,'source_native_gates_phase_accepted':False,
 'next':'E11 cache proposal and whole existing source assertions preserved; concrete old-source failure/current gates and final integrated review before merge'}
target=HERE/'ROOT_SERVER_DISPATCH_PREFLIGHT.json';assert not target.exists()
target.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'));update,checked=api['update'],api['checked']
lines=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM';line=next(x for x in lines if x.startswith(prefix))
line=line.replace('exact38 disjoint','exact39 disjoint')
line+=(' BEFORE source edits Root extends SAMEgoal one exact E11 path src/trader/sys/service/server.py; actual _application excludes newreport and disconnectsrunner. '
 'Allow closed DATA dispatch/correlation only against genuine already-fsynced UID1120 completion; caller report cannot mint effects/debt retirement/activation. '
 'Proof ROOT_SERVER_DISPATCH_PREFLIGHT.json; no UID/frame/epoch/timeout widening. Existing38+1=39 exactpaths, finalsource/native/gates/review/phaseOPEN.')
lease_prefix='  Exactlease (';lease=next(x for x in lines if x.startswith(lease_prefix))
assert lease.endswith('.') and NAME not in lease
lease=lease.replace('38 paths; original35 + Root-serialized3','39 paths; original35 + Root-serialized3 + E11 native server dispatch')[:-1]+', '+NAME+'.'
rowprefix='| P6 genuine HUMAN LOGOUT/REMOVE producer |';row=next(x for x in lines if x.startswith(rowprefix)).replace('exact38 disjoint','exact39 disjoint')
update(ROOT,checked(ROOT,'git','rev-parse','HEAD'),'docs: claim actual account report application consumer before source edits',[(prefix,line),(lease_prefix,lease),(rowprefix,row)],
 '- ROOT ربط مسار الخروج يشمل الآن مستقبِل الرسالة الفعلي؛ حُجز الملف لصاحب Core قبل تعديله. رسالة العامل بيانات للمطابقة فقط، ولا تُغني عن إثبات Root أو الإكمال المحفوظ. القبول الكامل ما زال مفتوحًا.')
print('SERVER_PREFLIGHT_SHA256',hashlib.sha256(target.read_bytes()).hexdigest(),flush=True)
