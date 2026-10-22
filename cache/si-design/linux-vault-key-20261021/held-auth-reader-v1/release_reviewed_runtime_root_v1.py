"""Explicit root release after source pair and full harness inspection."""
import ast
import hashlib
import json
from pathlib import Path

H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
fixed = {
    'runtime_host_guarded_linux_01a16039_v1.py': 'a6c78dd9e256f666ee6f35d2d699a2e1dca2b3fd96fac7f6804bcea7c51c5523',
    'runtime_inner_linux_01a16039_v1.py': '6d5359d06537a63f0286bed7c49ef08d0b945f7669be411487cb2b7c74064f7c',
    'runtime-plan-linux-01a16039-v1.json': 'dde77fb356710777ea30b6e5c2c37302dba81581f9cd08f38464b9802c306f92',
    'source22-pins.json': '30118ad7a608a01524df3f525991ae77e10347faf2bcd92fd9c39b9ef0eff83c',
    'source-static-preparation-packet-r11-v1.json': '5539fd98c128b44a2d3383296d61272e629b55959f2b13c1e2ea9f20712de8aa',
    'source-static-completed-root-review-v1.json': '0936292065906ab3cde4f36447341600edd6115db4fdf5fc3ac902d32411c7bd',
    'source-static-independent-peer-linux-01a16039-v2.json': 'df1a2837f54d183eb67b70448cfc7d517c7a0ae554b96523ac07106b3b004af7'}
assert all(sha(H / n) == v for n, v in fixed.items())
for n in list(fixed)[:2]: ast.parse((H / n).read_bytes())
plan = load(H / 'runtime-plan-linux-01a16039-v1.json')
expected = load(H / 'source22-pins.json')
assert len(expected) == 22
for folder in ['source', 'frozen-source22', 'runtime-source22']:
    actual = {p.relative_to(H / folder).as_posix(): sha(p) for p in (H / folder).rglob('*') if p.is_file()}
    assert actual == expected
assert sha(H / 'runtime-pytest.ini') == sha(H.parent / 'authenticated-reader-v1/pytest.ini') == plan['pytest_ini_sha256']
assert plan['module_selectors'] == ['tests/safebox/vault/test_held_index_auth.py', 'tests/safebox/vault/test_file_vault_read.py']
assert plan['case_forecast_not_executed'] == 98 and plan['family_forecast_not_collected'] == 39
review = H / 'runtime-harness-completed-root-review-v1.json'
assert not review.exists()
review.write_bytes((json.dumps({
    'status': 'ROOT_FULL_HELD_AUTH98_HARNESS_REVIEW_CLOSED_NO_EXECUTION_BY_REVIEWER',
    'evidence_pins': fixed, 'source22_source_frozen_runtime_exact': True,
    'original_isolated_reader_INI_raw_exact_no_stub': True,
    'inspection': [
        'Only NEW28 and affected reader70; no unchanged kernel53, no actual source or account mounts',
        'Four sequential fresh pinned containers MAXONE cachefunctional; readonly networknone uid1000 HOMEtester capdrop',
        'Real vault-test owner1000 mode0700 tmpfs; original strict INI/confcutdir with explicit rootdir/importlib/vv',
        'Full per-node setup/call/teardown once and raw XML+vv unique correspondence; observed98 required for completion',
        'A/B locale UTF8 and architecture3.14.8 checked, source22 beforeafter exact and unexpected imported product modules refused',
        'Timeout300 owned-name kill plus exact-name postquery; any RED stops remaining legs, allraw retained'],
    'schedule': 'Use available cachefunctional slot before not-yet-released durationARM continuation. Ordinary actual Linux focused job independent. Duration waits for heldauth terminal and ownedcontainer absence.',
    'public_owner_flock_five_seconds_generation_nonce_latestness_powerloss_actualSI3_acceptance': False}, indent=2) + '\n').encode())
release = H / 'runtime-root-release-four-v1.json'; assert not release.exists()
release.write_bytes((json.dumps({
    'status': 'ROOT_RELEASE_HELD_AUTH_READER98_RUNTIME_FOUR_LEGS',
    'host_runner_sha256': fixed['runtime_host_guarded_linux_01a16039_v1.py'],
    'inner_runner_sha256': fixed['runtime_inner_linux_01a16039_v1.py'],
    'runtime_plan_sha256': fixed['runtime-plan-linux-01a16039-v1.json'],
    'runtime_source22_pins_sha256': fixed['source22-pins.json'],
    'source_static_packet_sha256': fixed['source-static-preparation-packet-r11-v1.json'],
    'root_source_static_review_sha256': fixed['source-static-completed-root-review-v1.json'],
    'independent_source_static_review_sha256': fixed['source-static-independent-peer-linux-01a16039-v2.json'],
    'root_harness_review_sha256': sha(review), 'functional_slot_released': True,
    'case_forecast_only': 98, 'MAXONE_cachefunctional': True, 'no_actual_policy_owner_acceptance': True}, indent=2) + '\n').encode())
print(json.dumps({'review_sha256': sha(review), 'release_sha256': sha(release)}))
