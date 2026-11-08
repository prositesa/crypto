from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO')
w=r/'.claude/worktrees/p5-native-paper-funding'
branch='codex/p5-native-paper-funding'
base='c33d882455b6c440c118514c77f037cbe4fddc76'
def git(*args):
    return subprocess.check_output(['git',*args],cwd=r,text=True,encoding='utf-8').strip()
assert git('status','--porcelain')==''
assert not w.exists() and not git('branch','--list',branch)
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/funding-native-facts-v1'
plans={name:hashlib.sha256((r/path).read_bytes()).hexdigest() for name,path in {'P5':'.cache/p5-design/PLAN.md','MV':'.cache/mv-design/PLAN.md'}.items()}
assert plans=={'P5':'d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2','MV':'a7f9d9be9bac82a3b80fff0b757ed3ab0b36df4c0b7e94342d1b94588c960a08'}, plans
measurement=json.loads((q/'PUBLIC_WEIGHT_COUNTER_V2.json').read_text(encoding='utf-8'))
assert measurement['qualification']=='BOUNDED_PUBLIC_COUNTER_OBSERVATION_ONLY'
claim={
    'utc':datetime.now(timezone.utc).isoformat(),'owner':'Root01a187fc / win-naji','base':base,'branch':branch,'worktree':str(w),
    'goal':'Supply actual owned Binance USD-M funding facts for existing PAPER financial-source contract, not a new financial engine or capital decision',
    'effective_plans':plans,'effective_owner':'P5 E10/E15 + MV20 original public funding/profile producer; no phase1-4 reopening or extra trading privilege',
    'source_lease':[
        'NEW src/trader_domain/usdm_funding_history.py: strict bounded factual request/row/page/observed types; original COIN-M contract unchanged',
        'NEW src/trader/adapters/binance/funding_budget.py: one shared documented fundingRate/fundingInfo500/5min request quota per actual shared budget/Clock, no retry/new thread',
        'src/trader/adapters/binance/market_endpoints.py: additive unsigned USD-M fundingRate endpoint and existing market table entry only',
        'src/trader/adapters/binance/parse_market_rest.py: additive strict USD-M known-field parser, no old parser body edits',
        'src/trader/adapters/binance/market_client.py: additive bounded explicit/observed funding methods plus original-operation EOF refs/imports only, no old request/clock/financial body changes',
        'NEW src/trader/sys/service/paper_funding.py: actual original native source/market/clock-bound paired observations and closed capture provenance, DATA only, no ACTIVE/risk/entry authority'
    ],
    'test_lease':['NEW tests/unit/domain/test_usdm_funding_history.py','NEW tests/unit/binance_market/test_usdm_funding_history.py','NEW tests/unit/service/test_paper_funding.py'],
    'source_scope_exclusions':'No E11 profile/config/4origin exporter file writes; no Source156/UID134 files, financial math/default numbers, risk predicate, schema/ledger, secret or router change.',
    'source_facts':'Official Binance unsigned fapi fundingRate history/real-time funding docs; shared500/5min documented. Public3-read diagnostic9a28 proves bounded observed normal-weight increment0, not a permanent API guarantee. Existing budget minimum1 charged conservatively as engineering overhead, distinct from claiming documented APIweight1. Original missing-header diagnostic bd05 retained.',
    'acceptance':'Strict field representation/foreign types/count/window/order/dedup/no rate fabrication; actual shared quota and original read failure/cancel/body/owner provenance; distinct current estimate and last settled original data/interval/originalclock, missing facts HELD. Current pregate/affected architecture/import/hardening, actual new native positives and causal refusals, independent integrated review/verified merge/full5/6 still OPEN.',
    'native':'HOLD allDocker/router while Claude8Docker/7ARM exclusive; no old passes replayed',
}
out=q/'ROOT_SOURCE_CLAIM.json'; assert not out.exists()
out.write_text(json.dumps(claim,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
h=r/'docs/HANDOFF.md'; before=h.read_bytes(); s=before.decode('utf-8'); now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line=(f'ANSWER {now} TO CLAUDE/E11/UID/RECON: CLAIM Root01a187fc actualPAPERfunding nativefacts producer '
      f'{hashlib.sha256(out.read_bytes()).hexdigest()} on NEWtemporary{branch} fromfrozenC33profiledependency; '
      'canonicalcache/memory unchanged. Exact6 source paths/3newtests perROOT_SOURCE_CLAIM.json, disjoint '
      'E11/UID/Recon leases. AdditiveUSD-M publichistory+strictDATA/shared500-per5min/original observed '
      'pipeline and owned paired rate source; originalCOIN-M/financial/Source/primary bodies unchanged. '
      'CurrentAPI docs and actualbounded3publicread9a28 show missinghistoryheader/ordinaryincrement0; '
      'chargeexistingbudget minimum1 conservatively asENGINEERING cost, do not claimAPIweight1. '
      'No ratecopy/None-to-zero/clockrestamp/userfinancialnumber, capitalallocation remainsitsowncontract. '
      'Oldunqualifiedbd05retained. Meaningfulnative/sourceproof/currentPG/review/merge needed, allnewnativeHOLD '
      'forClaude fullgates; no phase/READYclaim.')
anchor='## Now (current entries only)'; assert s.count(anchor)==1;s=s.replace(anchor,anchor+'\n\n'+line,1)
row='| P5 PAPER owned native funding facts | Root01a187fc / win-naji / codex/p5-native-paper-funding | CLAIMED exact6sources/3newtests fromC33 sharedprofiledependency underP5d89/MVa7/MV20. Actual publicfundinghistory/paired-current observation/originalclock/sharedquota producer missing; bounded publiccounter0 is diagnostic only, no financial/native authority. Capital/FinancialSource/GR1/fullgates/phase OPEN; CPUHOLD Claude8Docker/7ARM. |'
assert '| P5 PAPER owned native funding facts |' not in s
anchor=next(x for x in s.splitlines() if x.startswith('| P5 PAPER capital/funding composition |'))
s=s.replace(anchor,anchor+'\n'+row,1)
assert h.read_bytes()==before and git('status','--porcelain')==''
h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=r,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=r,check=True)
subprocess.run(['git','commit','-m','Claim actual PAPER funding fact producer under existing phase scope'],cwd=r,check=True)
subprocess.run(['git','push','origin','main'],cwd=r,check=True)
subprocess.run(['git','worktree','add','-b',branch,str(w),base],cwd=r,check=True)
branch_h=w/'docs/HANDOFF.md'; b=branch_h.read_bytes(); t=b.decode('utf-8'); t=t.replace('## Now (current entries only)','## Now (current entries only)\n\n'+line,1)
board=next(x for x in t.splitlines() if x.startswith('| P5 PAPER MARKET_LOT_SIZE fidelity |'))
t=t.replace(board,board+'\n'+row,1)
assert branch_h.read_bytes()==b; branch_h.write_bytes(t.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=w,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=w,check=True)
subprocess.run(['git','commit','-m','Claim genuine PAPER funding observation producer before source'],cwd=w,check=True)
subprocess.run(['git','push','-u','origin',branch],cwd=w,check=True)
print(json.dumps({'canonical':git('rev-parse','HEAD'),'branch_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=w,text=True).strip(),'worktree':str(w)}))
