"""Check actual claimed3 then run normal whole affected216 selection on frozen sources."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import time

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
adoption=here/'actual3-adoption.json'
assert sha(adoption)=='812022b684194b05111c6f05a526a941c44a6b71ecfbf3ed91a266425a36f347'
p=json.loads(adoption.read_bytes());pins=p['actual_expected969_pins']
meta=runpy.run_path(str(here.parent.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')
def stable():
    assert len(pins)==969 and all(sha(root/n)==d for n,d in pins.items())
    assert all(sha(Path(n))==d for n,d in p['shared_memory_pins'].items())
    assert all(sha(root/n)==d for n,d in p['ignored_extra_file_pins_hash_only_no_config_content'].items())
    assert meta['inventory']()==set(pins)|set(p['ignored_extra_file_pins_hash_only_no_config_content'])
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==p['published_claim_head']
    assert git('status','--porcelain')==p['status']
stable()
out=here/'actual-statics-run0001';out.mkdir(exist_ok=False)
python=str(root/'.venv/Scripts/python.exe');paths=p['adopted_paths']
commands={
    'ruff-check':[python,'-I','-B','-m','ruff','check','--no-cache','--output-format','json',*paths],
    'ruff-format':[python,'-I','-B','-m','ruff','format','--check','--no-cache',*paths],
    'mypy-strict3':[python,'-I','-B','-m','mypy','--strict','--follow-imports=silent','--cache-dir',str(out/'cache'),*paths],
}
rows=[]
for label,command in commands.items():
    done=subprocess.run(command,cwd=root,capture_output=True,timeout=300)
    for stream in ('stdout','stderr'):
        (out/(label+'.'+stream)).write_bytes(getattr(done,stream))
    rows.append({'label':label,'command':command,'exit':done.returncode,
        'stdout_sha256':sha(out/(label+'.stdout')),'stderr_sha256':sha(out/(label+'.stderr'))})
stable()
statics=out/'receipt.json'
statics.write_text(json.dumps({'checks':rows,'adoption_sha256':sha(adoption),'all969_same2_inventory970_exact':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'statics_receipt':str(statics),'sha256':sha(statics),'exits':[r['exit'] for r in rows]}),flush=True)
if any(row['exit'] for row in rows):
    raise SystemExit(1)
tests=[
    'tests/unit/ctl/test_native_guard_policy_binding.py',
    'tests/unit/ctl/test_native_risk_policy_binding.py',
    'tests/unit/ctl/test_paper_fee_wiring.py',
    'tests/unit/ctl/test_native_risk_config_source.py',
    'tests/unit/ctl/test_stage_a_wiring.py',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_publication_after_guard_prepare_preserves_the_winner_and_refuses_rebase',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_before_guard_cas_preserves_the_winner',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_after_activation_keeps_guard_current',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_current_financial_and_config_changes_fail_closed_without_erasing_history',
    'tests/unit/ctl/test_paper_guard_wiring.py::test_historical_duplicate_and_sticky_close_use_no_current_source_or_factory',
    'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src',
]
label='R11-GUARD-IMPORT-RUNTIME-ACTUAL216'
command=['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label',label,'--leg','B','--','--tb=line',*tests]
freeze={**p,'expected_cases':216,'label':label,'command':command,'statics_sha256':sha(statics)}
before=here/'actual216-before.json';assert not before.exists()
before.write_text(json.dumps(freeze,indent=2)+'\n',encoding='utf-8')
started=time.monotonic()
with (here/'actual216-host.stdout.txt').open('xb') as stdout,(here/'actual216-host.stderr.txt').open('xb') as stderr:
    done=subprocess.run(command,cwd=root,stdout=stdout,stderr=stderr)
stable()
result=here/'actual216-host-result.json';assert not result.exists()
result.write_text(json.dumps({'exit':done.returncode,'seconds':round(time.monotonic()-started,3),
    'freeze_sha256':sha(before),'command':command,'all969_same2_inventory970_hashonly_and_head_status_exact':True,
    'raw_audits_required':True,'whole_or_full_R11_acceptance':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(result),'sha256':sha(result),'exit':done.returncode}),flush=True)
print((here/'actual216-host.stdout.txt').read_text(encoding='utf-8')[-5000:])
print((here/'actual216-host.stderr.txt').read_text(encoding='utf-8')[-1500:])
raise SystemExit(done.returncode)
