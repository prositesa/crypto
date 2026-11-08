from pathlib import Path
import ast,hashlib,json,subprocess,sys
r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/p5-native-paper-funding';head='9c5825d9e0aba6dd321d7d5f84394cdcca767950'
q=r/'.cache/integration/funding38-native-window';g=lambda *a:subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip()
assert g('rev-parse','HEAD')==head and not g('status','--porcelain')
pg=json.loads((q/'PG_FUNDING38_RUNNER_9C5_RECEIPT.json').read_text(encoding='utf-8'));assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
files=['tests/unit/domain/test_usdm_funding_history.py','tests/unit/binance_market/test_usdm_funding_history.py','tests/unit/service/test_paper_funding.py'];selectors=[];cases=0
for f in files:
    t=ast.parse((w/f).read_text(encoding='utf-8'))
    for n in t.body:
        if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith('test_'):continue
        count=1
        for d in n.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                names=ast.literal_eval(d.args[0]);names=names.split(',') if isinstance(names,str) else names;assert 'request' not in names
                assert isinstance(d.args[1],(ast.List,ast.Tuple));count*=len(d.args[1].elts)
        cases+=count;selectors.append(f+'::'+n.name)
first='tests/unit/service/test_paper_funding.py::test_actual_wire_pair_and_unrelated_updates';selectors.remove(first);selectors.insert(0,first);assert cases==38
label='ROOT-FUNDING38-RUNNER9C5-ARM';command=[sys.executable,'-I','-B','-X','utf8',str(r/'_wf/claude-85437152/run_with_receipt.py'),str(w),label,'router-pytest','--leg','B','--label',label,'--','-x',*selectors]
p=q/'NATIVE38_RUNNER_RETRY_PREPARED_JOB.json';assert not p.exists();p.write_text(json.dumps({'head':head,'command':command,'cases':cases,'first':'Actual original HTTPX2/WebSocket/SystemClock wire positive BEFORE negative/constructor/data controls','literal_and_reserved_preflight':True,'source_before_after':'Official immutable tracked snapshot/clean receipts required','native':'All38 UNRUN before invocation'},indent=2)+'\n',encoding='utf-8')
raise SystemExit(subprocess.run(command,cwd=r).returncode)
