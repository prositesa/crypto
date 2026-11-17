from pathlib import Path
import ast,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');sha=lambda b:hashlib.sha256(b).hexdigest();p=R/'_wf/codex-01a187fc/run_default_execution_a4_r3_frozen_types_20261117.py';b=p.read_bytes();D=R/'.cache/p5-default-execution-a4-r3-type'
assert not (D/'START.json').exists() and not (D/'PROCESS.json').exists()
if (D/'FAILED_RUNNER_V1.py').exists():assert (D/'FAILED_RUNNER_V1.py').read_bytes()==b
else:
    with (D/'FAILED_RUNNER_V1.py').open('xb') as f:f.write(b)
if not (D/'PREPARATION_FAILURE.json').exists():
    with (D/'PREPARATION_FAILURE.json').open('xb') as f:f.write(json.dumps({'status':'PREPARATION_FAILED_BEFORE_MYPY','failure':'KeyError path: frozenR3 has logical_path and a delivery root, unlikeR1 schema','script_sha256':sha(b),'followup_failures':'inline PowerShell quoting SyntaxError; no v2 file created; dependent missing-file launch refused. These were orchestration failures, not Mypy/product results.','mypy_started':False,'runtime':False,'phase5':'OPEN'},sort_keys=True,indent=2).encode('utf-8'))
with (D/'ADDITIONAL_PREPARATION_FAILURE.json').open('xb') as f:f.write(json.dumps({'status':'PREPARATION_FAILED_BEFORE_MYPY','failure':'Overbroad schema assertion also matched legitimate long-row path key; narrowed to manifest loop only.','mypy_started':False,'phase5':'OPEN'},sort_keys=True,indent=2).encode('utf-8'))
s=b.decode('utf-8').replace("p5-default-execution-a4-r3-type'","p5-default-execution-a4-r3-type-v2'")
old="rows=freeze['files'];assert len(rows)==4"
assert s.count(old)==1
s=s.replace(old,old+"\nlease_raw=(TA/'P5_DEFAULT_NATIVE_PRIMARY_MARKET_EXECUTION4_CACHE_LEASE_20261117.json').read_bytes();assert sha(lease_raw)=='39ffae5a24d9669880dd09e1816649060ea432bd11359188b2850c48ef9208a9';lease=json.loads(lease_raw)")
s=s.replace("n=row['path'];assert n in","n=row['logical_path'];before=lease['existing'].get(n);assert n in").replace("row['before']","before").replace("p=Path(row['delivery']);","p=Path(freeze['delivery'])/n;")
assert "n=row['path']" not in s and "row['before']" not in s and "row['delivery']" not in s
ast.parse(s);q=p.with_name('run_default_execution_a4_r3_frozen_types_v2_20261117.py');assert not q.exists();q.write_bytes(s.encode('utf-8'));print('RUNNER_V2',sha(q.read_bytes()),flush=True)
