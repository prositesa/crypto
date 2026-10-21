"""Root raw/source audit of completed run0005; no product imports or execution."""
from pathlib import Path
import ast,hashlib,json,re,subprocess
r=Path('C:/Users/NSDAA/CRYPTO'); h=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=r).decode().strip()
freeze=h/'focused-before.json'; assert sha(freeze)=='5d7d2ebb909bf04fb2def7043b8ee10a9253979712210bc95bc549d2716940c1'
f=json.loads(freeze.read_text()); pins=f['pins']; assert len(pins)==966
assert set(pins)==set(filter(None,git('ls-files','-z').split('\0')))|{'tests/unit/ctl/test_native_risk_config_source.py'}
assert f['head']==f['origin']==git('rev-parse','HEAD')==git('rev-parse','origin/main')
assert all(sha(r/p)==s for p,s in pins.items())
selectors=['tests/unit/risk/test_r10_replay_context.py','tests/unit/ctl/test_native_risk_config_source.py','tests/unit/ctl/test_paper_fee_wiring.py','tests/unit/ctl/test_stage_a_wiring.py','tests/unit/ctl/test_paper_config_wiring.py']
def count(path):
    result=0
    for n in ast.parse(path.read_text()).body:
        if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith('test_'): continue
        cases=1
        for d in n.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                assert isinstance(d.args[1],(ast.List,ast.Tuple)),n.name
                cases*=len(d.args[1].elts)
        result+=cases
    return result
assert count(r/selectors[0])==42 and count(r/selectors[1])==35
run=r/'.cache/linux-gate/R11-MODEL-FEES/run-0005'
summary=json.loads((run/'summary.json').read_text()); raw=(run/'pytest-B.log').read_text(encoding='utf-8')
markers=[x.removeprefix('LINUX-GATE-RESULT ') for x in raw.splitlines() if x.startswith('LINUX-GATE-RESULT ')]
assert len(markers)==1
marker=json.loads(markers[0]); assert marker['steps']==summary['steps']
assert summary['verdict']=='GREEN' and not summary['findings'] and summary['head']==f['head']
assert marker['python']==summary['python']=='3.14.8' and marker['machine']=='x86_64'
steps=marker['steps']; assert set(steps)=={'snapshot','install','pytest-B'}
assert steps['snapshot']['exit']==steps['snapshot']['skipped']==steps['install']['exit']==0
assert steps['snapshot']['files']>=len(pins)
report=steps['pytest-B']['report']
assert report['outcomes']=={'passed':250}
assert report['deselected']==report['exit_status']==steps['pytest-B']['exit']==0
assert report['failures']==[] and not report['skips']
commands=[x for x in raw.splitlines() if x.startswith('===== pytest-B: ')]
assert len(commands)==1 and commands[0].endswith(' '.join(selectors))
arguments=commands[0].partition(' -m pytest ')[2]
assert arguments and not re.search(r'(?:^| )(-k|-m|--deselect|--ignore|--ignore-glob)(?:[ =]|$)',arguments)
assert ' -c ' not in commands[0] and ' -e /work' in raw
assert all(sha(r/p)==s for p,s in pins.items())
out=h/'focused-root-audit-run0005.json'; assert not out.exists()
out.write_text(json.dumps({'schema':'same-r11-root-configured-risk-r10-focused-audit-v1','run':'R11-MODEL-FEES/run-0005','verdict':'GREEN','outcomes':report['outcomes'],'selectors':selectors,'source_freeze_sha256':sha(freeze),'source_files':966,'all_source_bytes_and_pathset_exact_before_after':True,'raw_marker_equals_summary':True,'raw_sha256':{p.name:sha(p) for p in run.iterdir() if p.is_file()},'case_counts':{'R10':42,'native_risk':35,'prior_ctl_groups':173},'deselected':0,'failures':[],'skips':{},'full_fee_run0004_remains_RED':True,'full_R11_complete':False},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'passed':250,'source_files':966}))
