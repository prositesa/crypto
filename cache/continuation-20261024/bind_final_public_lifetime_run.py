from pathlib import Path
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/continuation-20261024'
out = base / 'r12-public-smoke-lifetime'
archive = base / 'linux-archives/P4-R12-FINAL'

def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

clock = base / 'r12-clock-repair/final-verification.json'
meter = base / 'r12-lifetime-weight-proposal/final/native-verification.json'
lifecycle = base / 'r12-clock-repair/lifetime-consumer-proposal/post-teardown-proof.json'
assert pin(clock)['sha256'] == '64b33abec19737bfd5358a774f809daeffd93a29a669110b8afa44a7b1e23da5'
assert pin(meter)['sha256'] == 'ca99b3257f7cd698e57296bcc77a57e888a13c8a25a9dcb8c4a320ba9f4d87b4'
assert pin(lifecycle)['sha256'] == '7c08e11c62da41ea2cef47c0fee7619c864d824c37fd4c82fd8c94e84cb86654'
c = json.loads(clock.read_bytes())
assert c['status'] == 'FOCUSED_NATIVE_INVALIDATED_CLOCK_TWO_GREEN'
assert c['native_report']['outcomes'] == {'passed': 2}
assert not c['native_report']['failures'] and not c['native_report']['skips']
manifest = json.loads((archive/'manifest.json').read_bytes())
assert manifest['head'] == c['head'] == 'dddaf3b50576d68acd9c160b73c90c92e42835b2'
assert pin(archive/'manifest.json')['sha256'] == c['manifest_sha256']
meter_manifest = json.loads((base/'linux-archives/P4-R12-LIFETIME/manifest.json').read_bytes())
budget = 'src/trader/adapters/binance/budget.py'
assert meter_manifest['head'] == '7afc7a91c50e1ea627daf45d49299a7524544617'
assert manifest['files'][budget] == meter_manifest['files'][budget] == 'fa6773b0d5305a6834f6ec080871bcb4fffac68e4983ccd4fc8f9c369478c864'
rels = [budget, 'src/trader/admin/ctl/risk_wiring.py', 'src/trader/admin/ctl/risk.py', 'src/trader/admin/ctl/risk_render.py', 'src/trader/adapters/binance/adapter.py']
proof = {
    'status': 'ROOT_BOUND_NATIVE_LIFETIME_METRIC_AFTER_TEARDOWN',
    'source_head': manifest['head'],
    'post_teardown_lifetime_metric': True,
    'source_file_pins': {rel: manifest['files'][rel] for rel in rels},
    'native_focused_evidence': [pin(clock), pin(meter), pin(lifecycle)],
    'meter_execution_source_head': meter_manifest['head'],
    'meter_source_byte_exact_on_final_tree': True,
    'scope': 'Fresh native shared FUTURES/COIN_M budget own successful admissions minus once-only proved-never-sent refunds; expiry and exchange/IP headers do not truncate it.',
    'consumer': 'Actual CheckResult through unmodified risk CLI/render; native final counter read after hub.stop and resource __aexit__, no result on required-clock failure.',
    'root_read_native_source_diff_and_lifecycle': True,
    'no_policy_change': 'Quota guards, ban/throttle/expiry/response methods and frozen BudgetSnapshot/_Charge retained by exact reversible AST proof. This is observation only.',
    'historical_A70_weight_remains_UNKNOWN': True,
    'whole_run_value_requires_one_actual_printed_metric': True,
    'old_limits_or_completed_tests_replays': 0,
    'phase4_complete': False,
}
target = out/'source-proof.json'
with target.open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(proof, stream, indent=2)
    stream.write('\n')
runner = out/'runner.py'
subprocess.run([sys.executable, '-I', str(runner), 'template'], cwd=root, check=True)
subprocess.run([sys.executable, '-I', str(runner), 'prepare', '--archive', str(archive), '--expect-head', manifest['head'], '--expect-manifest', c['manifest_sha256'], '--expect-zip', manifest['archive_sha256'], '--label', 'P4-R12-PUBLIC-FINAL'], cwd=root, check=True)
print(json.dumps({'source_proof': pin(target), 'network_executions': 0, 'released_for_actual_run': True}), flush=True)
