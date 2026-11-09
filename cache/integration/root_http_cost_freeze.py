from pathlib import Path
from datetime import UTC,datetime
from dataclasses import dataclass,field
from types import CodeType
from time import perf_counter_ns
import ast,hashlib,json,subprocess,sys,asyncio
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-journal-controlled';D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/http-phase-diagnostic-v1'
def git(*a):return subprocess.run(['git',*a],cwd=W,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
test='tests/unit/service/test_native_paper_order_records.py';text=(W/test).read_text(encoding='utf-8');tree=ast.parse(text)
node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='_OriginalHttpObservation')
exec(compile(ast.Module(body=[node],type_ignores=[]),'<standalone-original-cost-recorder>','exec'),globals())
def sample():return 7
observation=_OriginalHttpObservation({sample.__code__:'COST_SAMPLE'},perf_counter_ns(),0,4)
tool=next(n for n in range(6) if sys.monitoring.get_tool(n) is None);sys.monitoring.use_tool_id(tool,'standalone-cost-recorder')
try:
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_START,observation.begin)
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_RETURN,observation.returned)
    sys.monitoring.set_local_events(tool,sample.__code__,sys.monitoring.events.PY_START|sys.monitoring.events.PY_RETURN)
    assert sample()==7
finally:
    sys.monitoring.set_local_events(tool,sample.__code__,0);sys.monitoring.free_tool_id(tool)
assert observation.costs['COST_SAMPLE'][0]==1 and observation.costs['COST_SAMPLE'][1]>0 and not observation.cost_open and not observation.cost_overlap
baseline=ast.parse(git('show','07cc18c32a84b19ea8b443a49ddcbb5cff9eaf03:'+test))
extra={'trader.marketdata.publisher','trader.risk.market_source','trader_domain.market_source'}
def inverse(t):
    t.body=[n for n in t.body if not (isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in {'_OriginalHttpObservation','_observe_original_http'}) and not (isinstance(n,ast.ImportFrom) and n.module in extra)]
    return ast.dump(t,include_attributes=False)
assert inverse(tree)==inverse(baseline)
p=D/'COST_PROOF.json';p.write_text(json.dumps({'grade':'THREE_ORIGINAL_CODE_DURATION_DIAGNOSTIC_NATIVE_UNRUN','base':'07cc18c32a84b19ea8b443a49ddcbb5cff9eaf03','inverse':'All other module AST exact after newdiagnostic and3imports removed; production unchanged','standalone_local_callback_test':observation.costs,'cleanup':True,'costs':'Three fixed original synchronous CodeObjects count/total/max; overlap/open explicitUNKNOWN. Bounded3 dictionary, no payload/clock/method patch. Existing partialHTTP trace preserved; doesnotprove uniquecause.'},indent=2)+'\n',encoding='utf-8')
h=W/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO ROOT/CLAUDE: Three original syncCode elapsed counters implemented onlyNEWcontrolleddiagnostic; allothermoduleAST/productexact07cc. StandalonelocalSTART/RETURN actualcallback/count/total/max/cleanup PASS, new3dictionary/no payload/monkeypatch; oldpartialtrace retained. Ruff/format/mypy1 GREEN after oneimport-order prep correction, no waiver. COST_PROOF saved. CurrentPG nextthenonlyfailedMANUAL1; cause notyetproved.'
assert h.read_text(encoding='utf-8')==old;h.write_text(old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1),encoding='utf-8',newline='\n')
git('add',test,'docs/HANDOFF.md');print(git('commit','-m','Measure original quality publication cost without replacing production calls'),flush=True);print(git('push','origin','HEAD'),flush=True)
head=git('rev-parse','HEAD');(D/'COST_FROZEN.json').write_text(json.dumps({'head':head,'test_sha256':hashlib.sha256((W/test).read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8');print('FROZEN',head,flush=True)
