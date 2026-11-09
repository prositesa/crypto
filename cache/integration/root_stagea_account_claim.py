from pathlib import Path
from datetime import UTC, datetime
import hashlib, json, subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-stagea-native-account'
B = 'codex/p5-stagea-native-account'
BASE = 'dbe46842bc0cdd140511a66fdea396d096869570'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/stagea-native-account-v1'
Q.mkdir(parents=True, exist_ok=True)
def run(*args, cwd=R):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
plans = {'.cache/p5-design/PLAN.md': 'd89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'}
# Resolve the existing P5 plan by its qualified digest, without inventing a location.
found = [p for p in (R / '.cache').glob('*/PLAN.md') if hashlib.sha256(p.read_bytes()).hexdigest() == next(iter(plans.values()))]
assert len(found) == 1, found
files = ['src/trader/admin/ctl/market_source.py', 'src/trader/risk/paper_config.py', 'src/trader/store/repos/paper.py']
lease = {
 'grade':'CLAIM_SOURCE_ONLY', 'owner':'Root01a187fc / win-naji', 'branch':B, 'base':BASE,
 'effective_plan':str(found[0]), 'plan_sha256':next(iter(plans.values())),
 'scope':'Existing P5 native PAPER actual-account StageA, amendments 3/5 and native same-cut ownership retained; production AAL is Phase9, not this blocker.',
 'nodes':{'src/trader/risk/paper_config.py':['_NativeConfigurationObservation optional actual SourceV2 DATA', 'observe_native_read exact proof.source is result', 'NEW read_account_keys current original observation'],
          'src/trader/store/repos/paper.py':['_capture_native_work original READ observation construction only'],
          'src/trader/admin/ctl/market_source.py':['_required_keys repository-aware native PAPER branch', '_collect_native_stage_a exact call argument only'],
          'tests/unit/service/test_native_stage_a_account.py':['NEW whole genuine physical READ/Task/root/epoch/deadline/account inventory controls']},
 'constraints':['No extra SQL or loop Writer wait, no fake VirtualGenesis, no approval/origin substitution.', 'Actual returned READ source only, no activation-only economic grant, no stale-root rebase.', 'Original native_paper_projection for economic positions/working entries; retain intent and risk-ledger keys and all venue/coverage guards.', 'Legacy Virtual path AST inverse exact after additive branch/signature/call removal.', 'No health/UID/Recon/Claude source ownership overlap. Current target owns router, Claude exclusive Docker; native only Root queue after current PG/integrated source review.'],
 'source_hashes':{f:hashlib.sha256(run('git','show',f'{BASE}:{f}').encode('utf-8')).hexdigest() for f in files},
}
lp=Q/'ROOT_STAGEA_ACCOUNT_SOURCE_CLAIM.json'
lp.write_text(json.dumps(lease, indent=2)+'\n', encoding='utf-8', newline='\n')
sha=hashlib.sha256(lp.read_bytes()).hexdigest()
h=R/'docs/HANDOFF.md'; old=h.read_text(encoding='utf-8')
stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
answer=f'ANSWER {stamp} TO CLAUDE: Read FULL01:45 and ACK TRAIN7F serial whole gate running exactd518, Docker yours/Root0; ROOT-TRAIN7F-DELTA-ARM still running on router exclusively. Old026 A1408GREEN/CLEAN retained, B interrupted before verdict/deferred. SI9 one writer steps2-4/key-owner source continue. Root claims native PAPER StageA account cofactor under ROOT_STAGEA_ACCOUNT_SOURCE_CLAIM SHA{sha} from JOURNALdbe on {B}: actual same-Task returned READ Source2 economic positions/working entries, not legacy VirtualGenesis. Exact3product seams+NEWwholecontrols only; UID original controlled MANUAL P4/TX chain remains separate from full E18 AI/M78 authority. Production AAL belongs Phase9, not a P5 blocker; controlled actual P4/order/fill/TOOL and final gates/deploy remain owed. Health integrated review found native transaction error boundary and finite defining-role alias holes; E11 fixing same scope/currentPG, no native until final freeze. OriginalS1 control2f7 ready, JOURNAL coherent union PG171GREEN/14unrun; original MODEL setupRED preserved. Recon genuine SystemClockN1 source1b32 currentPG running. Whole5/6 OPEN.'
new=old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n'+answer+'\n',1)
lines=new.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| Native PAPER actual admission and actor |'):
        lines[i]='| Native PAPER actual admission and actor | UID Journal/control source / Root consumer+review+native / win-naji; SAME PR164 | Coherent JOURNAL dbe (READ1b4+Operating0d6 ordinary union), currentPG171GREEN/CLEAN; failed MODEL fixture repaired with genuine original P4 receipts, MODEL6+service8 UNRUN. Controlled TEST-only76cf PGGREEN/CLEAN, actual native StageA virtualNone contradiction witnessed in source; Root owns native account cofactor. MANUAL original P4→TX chain bounded; AI/M78 covering authority and actual ACK/fill remain OPEN. Prior qualified checks reused; integrated actor review/fullgates/merge/deploy/phase OPEN. |'
    if line.startswith('| P5 native Store integrity and audit operating facts |'):
        lines[i]='| P5 native Store integrity and audit operating facts | E11 source / Root review+native / win-naji | Original S1 witness2f7 frozen/PG171GREEN, nativeUNRUN. Health Root whole-source review OPEN1 native error boundary / OPEN2 finite trusted role origins; corrected B42 PG running plus exact query/execute role inventory correction pending. Actual BEGIN_BUSY/donor0/restoration controls authored, no genuine rollback IO claim. Current native hold; no AI favorable facts or fullphase acceptance. |'
board=lines.index('## Work board (claim before you start; one line per task; open tasks only)')
start=next(i for i in range(board,len(lines)) if lines[i]=='|---|---|---|')+1
lines.insert(start, f'| P5 native PAPER StageA actual account coverage | Root01a187fc / win-naji / {B} | CLAIM before code base dbe; source lease {sha[:16]}, current P5 plan hash d89bdc11 verified. Exact original READ economic association +native key accessor, no SQL/Virtual/approval shortcut. Source implementation/currentPG/ONEreview/native/final composition OPEN. |')
new='\n'.join(lines)+'\n'
assert h.read_text(encoding='utf-8')==old
h.write_text(new, encoding='utf-8', newline='\n')
run('git','add','docs/HANDOFF.md'); print(run('git','commit','-m','Claim native PAPER StageA account cofactor and acknowledge live train'))
print(run('git','push','origin','HEAD'))
print(run('C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'))
print(run('git','worktree','add','-b',B,str(W),BASE))
# The task branch carries its claim before source edits, while canonical main stays coordination owner.
run('git','checkout',str(R/'docs/HANDOFF.md'),cwd=W) if False else None
wh=W/'docs/HANDOFF.md'; prior=wh.read_text(encoding='utf-8')
wh.write_text(prior.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+answer+'\n',1),encoding='utf-8',newline='\n')
run('git','add','docs/HANDOFF.md',cwd=W); print(run('git','commit','-m','Claim same native PAPER StageA account task before source',cwd=W)); print(run('git','push','-u','origin',B,cwd=W))
print(json.dumps({'worktree':str(W),'claim_sha256':sha}))
