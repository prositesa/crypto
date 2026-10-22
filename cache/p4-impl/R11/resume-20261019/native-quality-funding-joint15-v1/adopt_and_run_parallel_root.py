"""Adopt the published exact15 and run independent actual suites on one frozen epoch."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import time

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=root).decode().strip()
claimfile = here / 'joint15-claim.json'
assert sha(claimfile) == '7b4de84d824e4f4ecfb392a65d3aee15feaad29d22cb6e03f29a1011ef9a3b73'
claim = load(claimfile)
head = git('rev-parse', 'HEAD')
assert head == git('rev-parse', 'origin/main') and head.startswith('d45870d9')
assert not git('status', '--porcelain')
assert sha(root / 'docs/HANDOFF.md') == claim['postclaim_handoff_sha256']
assert all(sha(Path(n)) == d for n, d in claim['shared_memory_pins'].items())
tracked = {n:sha(root/n) for n in git('ls-files').splitlines()}
assert len(tracked) == 976
assert all(tracked[n] == d for n,d in claim['preclaim_tracked976_pins'].items() if n != 'docs/HANDOFF.md')
paths = claim['paths15']
assert len(paths) == 15
backup = here / 'actual15-preimages'
backup.mkdir(exist_ok=False)
for name, row in paths.items():
    assert sha(Path(row['candidate'])) == row['candidate_sha256']
    before = row['preimage_sha256']
    if before is None:
        assert not (root/name).exists()
    else:
        assert sha(root/name) == before
        target = backup/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((root/name).read_bytes())
for name, row in paths.items():
    target = root/name
    if row['preimage_sha256'] is None:
        assert not target.exists()
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as f:
            f.write(Path(row['candidate']).read_bytes())
    else:
        assert sha(target) == row['preimage_sha256']
        target.write_bytes(Path(row['candidate']).read_bytes())
pins = {**tracked, **{n:r['candidate_sha256'] for n,r in paths.items()}}
assert len(pins) == 980
inventory = runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
extras = inventory() - set(pins)
assert extras == {'.claude/settings.local.json'}
extra_pins = {n:sha(root/n) for n in extras}
status = git('status','--porcelain')
freeze = {'published_claim_head':head,'claim_sha256':sha(claimfile),'paths15':paths,
    'actual_expected980_pins':pins,'shared_memory_pins':claim['shared_memory_pins'],
    'ignored_extra_file_pins_hash_only_no_config_content':extra_pins,
    'status_porcelain':status,'snapshot_expected981_files':981,'other965_tracked_bytes_unchanged':True}
def stable():
    assert all(sha(root/n)==d for n,d in pins.items())
    assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
    assert all(sha(root/n)==d for n,d in extra_pins.items())
    assert inventory()==set(pins)|extras
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==head
    assert git('status','--porcelain')==status
stable()
adoption = here/'actual15-adoption-and-freeze.json'
assert not adoption.exists()
adoption.write_text(json.dumps(freeze,indent=2)+'\n',encoding='utf-8')
native = ['tests/unit/ctl/test_native_quality_producer.py',
    'tests/unit/marketdata/test_native_quality_inputs.py',
    'tests/unit/ctl/test_native_quality_operation_binding.py',
    'tests/unit/marketdata/test_static_rules.py',
    'tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract',
    'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src',
    'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src']
funding = ['tests/unit/domain/test_funding_history.py',
    'tests/unit/binance_market/test_coin_m_funding_history.py',
    'tests/unit/binance_market/test_market_endpoints.py',
    'tests/unit/binance_read/test_scope_law.py',
    'tests/unit/binance_market/test_market_client.py']
suites = {'native':('R11-DOWNWARD-NATIVE-FOCUSED',native),
    'funding':('R11-FUNDING-HISTORY-FOCUSED',funding)}
def run(name,item):
    label,selectors=item
    command=['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label',label,'--leg','B','--','--tb=line','-vv',*selectors]
    start=time.monotonic()
    with (here/(name+'-focused-host.stdout.txt')).open('xb') as stdout,(here/(name+'-focused-host.stderr.txt')).open('xb') as stderr:
        done=subprocess.run(command,cwd=root,stdout=stdout,stderr=stderr)
    receipt={'suite':name,'label':label,'command':command,'exit':done.returncode,
        'seconds':round(time.monotonic()-start,3),'freeze_sha256':sha(adoption),
        'shared_architecture_scope_HYG_once_in_native_suite_covers_all980':True,
        'raw_completed_requires_root_and_peer_audits':True,'component_or_whole_acceptance':False}
    out=here/(name+'-focused-host-result.json')
    out.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'receipt':str(out),'sha256':sha(out),'exit':done.returncode}),flush=True)
    return receipt
print(json.dumps({'status':'ACTUAL15_ADOPTED_BOTH_FOCUSED_RUNNING_ONE_FROZEN980_SAME2_981',
    'adoption_sha256':sha(adoption),'labels':[s[0] for s in suites.values()]}),flush=True)
with ThreadPoolExecutor(max_workers=2) as executor:
    futures=[executor.submit(run,n,item) for n,item in suites.items()]
    results=[future.result() for future in as_completed(futures)]
stable()
out=here/'joint-focused-host-result.json'
out.write_text(json.dumps({'status':'BOTH_FOCUSED_TERMINAL','results':results,
    'all980_SAME2_inventory981_hashonly_head_status_exact':True,
    'root_and_two_independent_focused_audits_required_before_edits':True,
    'combined_whole_pending':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'exits':[x['exit'] for x in results]}),flush=True)
for name in suites:
    print(name+': '+(here/(name+'-focused-host.stdout.txt')).read_text(encoding='utf-8')[-2600:])
    print((here/(name+'-focused-host.stderr.txt')).read_text(encoding='utf-8')[-700:])
raise SystemExit(int(any(r['exit'] for r in results)))
