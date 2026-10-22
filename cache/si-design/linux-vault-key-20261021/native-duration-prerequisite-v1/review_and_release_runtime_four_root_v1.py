"""Review the filtered code snapshot and guarded harness before any private functional run."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
plan_path=here/'runtime-plan-linux-01a16039-v1.json'
assert sha(plan_path)=='489df4f02e6696109c5ea81f8a9429327953de430d17d4fa2630adc6f9fdae6d'
p=load(plan_path); pins_path=here/'runtime-source981-pins.json'; assert sha(pins_path)=='d24576138f7d85165e9d344aed57ab9717ae1b65d3eb9c60dcb47d0c7243a399'
pins=load(pins_path); assert len(pins)==981
freeze=load(root/'.cache/p4-impl/R11/resume-20261019/native-quality-funding-joint15-v1/combined-whole2-before.json')
tracked=set(freeze['pins']); assert len(tracked)==980
expected=tracked-{'.claude/settings.json'}|{'src/trader_safebox/_duration.py','tests/safebox/test_duration.py'}
assert set(pins)==expected
assert all(not (here/'runtime-source'/n).exists() for n in ['.claude/settings.json','.claude/settings.local.json','.env','.git'])
assert {q.relative_to(here/'runtime-source').as_posix() for q in (here/'runtime-source').rglob('*') if q.is_file()}==set(pins)
assert all(sha(here/'runtime-source'/n)==d for n,d in pins.items())
candidate=load(here/'packet.json')['candidate6_pins']
assert all(pins[n]==d for n,d in candidate.items())
others=set(pins)-set(candidate); assert len(others)==975
assert all(pins[n]==freeze['pins'][n] for n in others)
assert pins['tests/conftest.py']==freeze['pins']['tests/conftest.py']=='a7b7a5db4160da44cd671c712ba77508f0726dfc67760fc85f4c3f437a8ac55f'
assert p['runtime_files']==981 and p['base_tracked_files']==979 and p['other_original_tracked_raw_exact']==975
assert len(p['selectors'])==10 and len(p['expected_families'])==15
assert p['module_static_forecasts']=={'tests/safebox/test_duration.py':16,'tests/unit/boundary/test_clock_rule.py':26,'tests/architecture/test_tripwires.py':5}
for label in ['host_runner','inner_runner']:
    assert sha(here/p[label]['path'])==p[label]['sha256']; ast.parse((here/p[label]['path']).read_bytes())
assert p['host_runner']['sha256']=='2c2237acaf31933aa7ef5f1ee91d85c8b871558c4b5416288354d27f645dcff5'
assert p['inner_runner']['sha256']=='f845ab8d580dce07ba094607f478b3f9f11bba6f85ddc412762d7a844be0f77b'
assert sha(here/'source-static-completed-root-review-v1.json')==p['root_source_static_review_sha256']=='3845e8d6d232e8b0faa2ab3bf70e618b608521769b292028048e75bdd541d24d'
assert sha(here/'source-static-completed-independent-peer-r11-v1.json')==p['independent_source_static_review_sha256']=='2c554ad58809acc97a81c426d52353c2c166b9c9b18fa6407b6b63a86b703631'
assert sha(here/'packet.json')==p['source_static_packet_sha256']=='bc92858b08f5de583d13a4747d1884fc216118a564d0baa673a255e0d9b6065d'
for n,d in freeze['pins'].items(): assert sha(root/n)==d
assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
git=lambda *a:subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head'] and not git('status','--porcelain')
review=here/'runtime-harness-completed-root-review-v1.json'; assert not review.exists()
review.write_text(json.dumps({'status':'ROOT_REVIEWED_PRIVATE981_HARNESS_NOT_EXECUTED','plan_sha256':sha(plan_path),'source981_pins_sha256':sha(pins_path),'all_code_and_original_conftest_included':True,'tracked_Claude_config_and_ignored_configs_excluded_no_content_read_or_stubs':True,'input_inventory':'tracked979 + new2 =981, other975 original code bytes exact; different set from actual whole gate980+ignored1.','host_inner_read_in_full':True,'VV_spaces_preparation_bug_fixed_before_runtime_old_prepared_versions_retained':True,'expected_new43_plus_changed_global_HYGscope_suppression4':47,'old37_or_reader_kernel_frame_repeated':False,'actual980_SAME2_HEAD_origin_status_unchanged':True,'no_current_policy_exception_or_actual_adoption':True},indent=2)+'\n',encoding='utf-8')
grant=here/'runtime-root-release-four-v1.json'; assert not grant.exists()
value={'status':'ROOT_RELEASE_DURATION_FOCUSED_RUNTIME_FOUR_LEGS','host_runner_sha256':p['host_runner']['sha256'],'inner_runner_sha256':p['inner_runner']['sha256'],'runtime_plan_sha256':sha(plan_path),'runtime_source981_pins_sha256':sha(pins_path),'source_static_packet_sha256':sha(here/'packet.json'),'root_source_static_review_sha256':p['root_source_static_review_sha256'],'independent_source_static_review_sha256':p['independent_source_static_review_sha256'],'root_harness_review_sha256':sha(review),'execution':'Four fresh immutable AMD64A/B and ARMA/B sequential, MAXONE cachefunctional; exact10 selectors. No old37/reader/kernel/frame baseline reruns. Original conftest/strict pytest config/profile gate, per-node vv/hooks/rawXML and original981 pins before/after.','failure':'Stop remaining legs on any RED/drift. Counts and first oracles observed, never relabel or weaken. Distinguish harness/infra and product failure. No runtime beyond four without separate root review.','acceptance_limit':'Private proposed duration/clock-policy behavior only. CurrentCLK rule, actualMANIFEST/fullowner/5s acquisition/UTC/core/R11 remain untouched and unaccepted.'}
grant.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'root_harness_review_sha256':sha(review),'release':str(grant),'release_sha256':sha(grant)}))
