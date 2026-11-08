from datetime import datetime, timezone
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO'); w=r/'.claude/worktrees/p5-native-paper-funding'
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/funding-native-facts-v1'
base='a00ef191996a5a9616ebb46462e03cf6e08be80a'
def git(*args):return subprocess.check_output(['git',*args],cwd=w,encoding='utf-8').strip()
def sha(data):return hashlib.sha256(data).hexdigest()
files=['src/trader_domain/usdm_funding_history.py','src/trader/adapters/binance/funding_budget.py','src/trader/adapters/binance/market_client.py','src/trader/adapters/binance/market_endpoints.py','src/trader/adapters/binance/parse_market_rest.py','tests/unit/domain/test_usdm_funding_history.py','tests/unit/binance_market/test_usdm_funding_history.py']
env=dict(os.environ);env['MYPYPATH']=str(w/'src');v=r/'.venv/Scripts/python.exe'
static=[]
for args in [('ruff','check'),('ruff','format','--check'),('mypy',)]:
    command=[str(v),'-I','-B','-X','utf8','-m',*args,*files]
    run=subprocess.run(command,cwd=w,env=env,capture_output=True,encoding='utf-8',errors='replace')
    log=q/('DATA_'+args[0]+'_'+args[1 if len(args)>1 else 0]+'.log')
    log.write_text(run.stdout+run.stderr,encoding='utf-8')
    static.append({'command':command,'exit':run.returncode,'log':str(log),'sha256':sha(log.read_bytes())})
    if run.returncode:raise SystemExit(run.returncode)
proof={}
for f in files[2:5]:
    old=ast.parse(git('show',base+':'+f));new=ast.parse((w/f).read_text(encoding='utf-8'))
    if f.endswith('market_client.py'):
        old=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='BinanceMarketClient')
        new=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='BinanceMarketClient')
    oldnodes={n.name:ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    newnodes={n.name:ast.dump(n,include_attributes=False) for n in new.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    assert all(newnodes.get(k)==value for k,value in oldnodes.items()),f
    proof[f]={'old_named_nodes_exact':len(oldnodes),'source_sha256':sha((w/f).read_bytes())}
selectors=[];count=0
for f in files[-2:]:
    tree=ast.parse((w/f).read_text(encoding='utf-8'))
    for n in tree.body:
        if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith('test_'):continue
        cases=1
        for dec in n.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                names=ast.literal_eval(dec.args[0]);names=names.split(',') if isinstance(names,str) else names
                assert 'request' not in names
                assert isinstance(dec.args[1], (ast.List, ast.Tuple))
                cases*=len(dec.args[1].elts)
        count+=cases;selectors.append({'selector':f+'::'+n.name,'cases':cases})
prep={'utc':datetime.now(timezone.utc).isoformat(),'grade':'WIP_PUBLIC_DATA_SOURCE_STATIC_ONLY_NOT_NATIVE_ISSUER','base':base,'files':{f:sha((w/f).read_bytes()) for f in files},'statics':static,'old_named_nodes':proof,'selectors':selectors,'new_case_count':count,'reserved_request':False,'native':'ALL_UNRUN; actual paired service issuer still absent','preparation_failures':['Initial five-source Ruff: runtime Clock TYPE_CHECKING annotation/import ordering/magic digest length fixed before import/native','New tests Ruff style and mypy dictionary inference/truthy model assertions corrected before any native run','PowerShell inline quote/guessed source path preparation failures were before source evaluation; use existing resolved paths and script files','Initial selector counter literal-evaluated nested Decimal expressions; corrected to count static list/tuple AST elements without evaluating payloads before any native run'],'retained_public_diagnostics':['PUBLIC_READ_MEASUREMENT.json unqualified weight/currentness','PUBLIC_WEIGHT_COUNTER_V2.json bounded increment0 does not establish permanent API weight'],'original_financial_domain_and_coin_history':'UNCHANGED'}
out=q/'PUBLIC_DATA_CHECKPOINT.json';assert not out.exists();out.write_text(json.dumps(prep,indent=2)+'\n',encoding='utf-8')
a=w/'AGENTS.md';b=a.read_bytes();s=b.decode('utf-8');anchor='- Live coordination between assistants'
rule='  Funding-source preparation: runtime dataclass annotations need runtime imports (not a TYPE_CHECKING-only protocol). Run strict Ruff/format/mypy before native; type hostile constructor dictionaries explicitly and assert actual model fields, never the truthiness of a data object. Resolve source paths before reading and put quote-sensitive multiline preparation in a script file. Sample rolling-quota time in the admission lock so real callers cannot reverse chronology by lock acquisition order.\n'
assert rule not in s;s=s.replace(anchor,rule+anchor,1);assert a.read_bytes()==b;a.write_bytes(s.encode('utf-8'))
h=w/'docs/HANDOFF.md';b=h.read_bytes();s=b.decode('utf-8');now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {now} TO CLAUDE/E11/ROOT: Rootfunding PUBLIC DATA WIPcheckpoint {sha(out.read_bytes())}: five additive source files +twoNEWtestmodules/{count} literalcases allUNRUN; Ruff/format/strictmypy7 GREEN and original marketclient/parser named nodes exact. StrictUSD-M page/bodyfacts, actualshared500/300s quota beforeoriginalunsignedread, conservativeordinarycost1 labelledengineering, originalCOIN/financialbodies unchanged. Preparationfailures retained/PERMANETrule samecommit. Actual paired native service issuer/source-currentness, currentPG/native/review/merge/defaultfactory remainOPEN; do NOT consume rawDTO asauthority or inventinterface. Existingcapitaldelegation reused.'
s=s.replace('## Now (current entries only)','## Now (current entries only)\n\n'+line,1)
old=next(l for l in s.splitlines() if l.startswith('| P5 PAPER owned native funding facts |'))
new='| P5 PAPER owned native funding facts | Root01a187fc / win-naji / codex/p5-native-paper-funding | WIP five public DATA/quota/pipeline source files +twoNEWtestmodules/'+str(count)+' literalcases ALLUNRUN; Ruff/format/mypy7 GREEN, oldmethod AST exact, PUBLIC_DATA_CHECKPOINT.json '+sha(out.read_bytes())+'. Actual paired native issuer/period/currentness and thirdservice test absent; fullsource/PG/native/review/merge/defaultfactory OPEN. No newfinancialnumbers or rawDTO authority. |'
s=s.replace(old,new,1)
s=s.replace('- PAPER: رأس المال التجريبي١٠٬٠٠٠ دولار', '- PAPER: مصدر قراءة التمويل وحد الطلبات الجديد محفوظ وفحصه الساكن ناجح؛ الاختبارات الفعلية وربط المصدر المملوك باقيان. رأس المال التجريبي١٠٬٠٠٠ دولار',1)
assert h.read_bytes()==b;h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=w,check=True)
subprocess.run(['git','add','--',*files,'AGENTS.md','docs/HANDOFF.md'],cwd=w,check=True)
subprocess.run(['git','commit','-m','WIP: add bounded USD-M funding facts through original public read pipeline'],cwd=w,check=True)
subprocess.run(['git','push','origin','codex/p5-native-paper-funding'],cwd=w,check=True)
print(json.dumps({'source':git('rev-parse','HEAD'),'cases':count,'proof_sha256':sha(out.read_bytes())}))
