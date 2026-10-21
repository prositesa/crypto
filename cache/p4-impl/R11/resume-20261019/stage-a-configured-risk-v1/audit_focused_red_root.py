"""Root completed StageA focus raw/source audit; no product imports or execution."""
from pathlib import Path
import ast,hashlib,json,re,subprocess
r=Path('C:/Users/NSDAA/CRYPTO');h=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=r).decode().strip()
freeze=h/'focused-before.json';assert sha(freeze)=='16497f8fd98ad6efdf7b99636df43eaf5e7d874ecb6569ccfe3524d93caf4bb0'
f=json.loads(freeze.read_text());pins=f['pins'];assert len(pins)==966
assert set(pins)==set(filter(None,git('ls-files','-z').split('\0')))
assert f['head']==f['origin']==git('rev-parse','HEAD')==git('rev-parse','origin/main')
assert all(sha(r/p)==s for p,s in pins.items())
selectors=['tests/unit/ctl/test_stage_a_wiring.py','tests/unit/ctl/test_native_risk_config_source.py','tests/unit/ctl/test_paper_fee_wiring.py','tests/architecture']
def count(path):
    total=0
    for n in ast.parse(path.read_text()).body:
        if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith('test_'):continue
        cases=1
        for d in n.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                assert isinstance(d.args[1],(ast.List,ast.Tuple)),n.name
                cases*=len(d.args[1].elts)
        total+=cases
    return total
assert [count(r/p) for p in selectors[:3]]==[47,35,28]
run=r/'.cache/linux-gate/R11-STAGE-A-CONFIG/run-0001'
summary=json.loads((run/'summary.json').read_text());raw=(run/'pytest-B.log').read_text(encoding='utf-8')
markers=[x.removeprefix('LINUX-GATE-RESULT ') for x in raw.splitlines() if x.startswith('LINUX-GATE-RESULT ')]
assert len(markers)==1;marker=json.loads(markers[0]);assert marker['steps']==summary['steps']
assert summary['verdict']=='RED' and len(summary['findings'])==2 and summary['head']==f['head']
assert marker['python']==summary['python']=='3.14.8' and marker['machine']=='x86_64'
steps=marker['steps'];assert set(steps)=={'snapshot','install','pytest-B'}
assert steps['snapshot']['exit']==steps['snapshot']['skipped']==steps['install']['exit']==0
assert steps['snapshot']['files']==967
report=steps['pytest-B']['report'];assert report['outcomes']=={'passed':613,'failed':1}
assert report['deselected']==0 and report['exit_status']==steps['pytest-B']['exit']==1
assert len(report['failures'])==1 and not report['skips']
commands=[x for x in raw.splitlines() if x.startswith('===== pytest-B: ')]
assert len(commands)==1 and commands[0].endswith(' '.join(selectors))
arguments=commands[0].partition(' -m pytest ')[2]
assert arguments and not re.search(r'(?:^| )(-k|-m|--deselect|--ignore|--ignore-glob)(?:[ =]|$)',arguments)
assert ' -c ' not in commands[0] and ' -e /work' in raw
assert all(sha(r/p)==s for p,s in pins.items())
ledger=json.loads((r/'scripts/linux_ledger.json').read_text())
failure=report['failures'][0]
known=[x for x in ledger['pytest'] if x['leg']=='B' and x['id']==failure['id'] and x['kind']==failure['kind']]
assert len(known)==1 and known[0]['fingerprint']==failure['fingerprint']=='035b2369db979e3797d6801c5aa5b580e364a3614a25e266a84d92d2eb1e8e47'
normalizers=[(r'0x[0-9a-fA-F]+','0x?'),(r"(?:/scratch|/tmp|/var/tmp)/[^\s'\"`,;:()\[\]{}]*",'<tmp>'),(r'\.py:\d+','.py:N'),(r'\bline \d+','line N'),(r'\bpid[=: ]+\d+','pid=N')]
lines=[]
for line in raw.splitlines():
    if not line.startswith('E '):continue
    for pattern,replacement in normalizers:line=re.sub(pattern,replacement,line)
    lines.append(line.rstrip())
assert hashlib.sha256('\n'.join(lines).encode('utf-8',errors='backslashreplace')).hexdigest()==failure['fingerprint']
assert [x[:400] for x in lines[:80]]==failure['lines']
out=h/'focused-root-red-audit-run0001.json';assert not out.exists()
out.write_text(json.dumps({'schema':'same-r11-stage-a-configured-risk-root-focused-known-red-audit-v1','run':'R11-STAGE-A-CONFIG/run-0001','verdict':'RED','outcomes':report['outcomes'],'selectors':selectors,'source_freeze_sha256':sha(freeze),'source_files':966,'all_source_bytes_and_pathset_exact_before_after':True,'raw_marker_equals_summary':True,'raw_sha256':{p.name:sha(p) for p in run.iterdir() if p.is_file()},'case_counts':{'StageA':47,'StageA_new':21,'native_risk':35,'fee':28,'architecture':504},'deselected':0,'failures':report['failures'],'sole_failure_exact_original_ledger':True,'novel_failures':[],'architecture_actual_cases_derived_from_report':504,'initial_unexecuted_architecture266_count_assumption_rejected':True,'skips':{},'full_stage_a_gate_pending':True,'full_R11_complete':False},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'passed':613,'source_files':966}))
