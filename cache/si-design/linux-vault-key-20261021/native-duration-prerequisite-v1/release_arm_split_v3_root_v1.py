"""Review metadata-only v3, bind fresh whole freeze and release four ARM cohorts."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[3]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode()
fixed = {
 'arm_split_host_r11_v3.py': 'f248104b757ea62a43f91068f9e5686d86ed69b6836e7da7e077509217cb4630',
 'arm_split_inner_r11_v1.py': 'db4c9c4a2f324a1fb7fabd945f19cc45420f068acd7c6da953b8667ba05d108c',
 'arm-split-plan-r11-v3.json': 'e815eda59b69899b31c960eeafaf044f464a098be6a8ec61e2e3cc24af0a96f4',
 'arm-split-harness-completed-root-review-v1.json': 'c6f41886fd1ccb99bed822ea20de2e520cd178c29b01a15dd7ae8f5d703e7bb4'}
assert all(sha(H / n) == h for n, h in fixed.items())
for n in ['arm_split_host_r11_v3.py', 'arm_split_inner_r11_v1.py']: ast.parse((H / n).read_bytes())
v2 = (H / 'arm_split_host_r11_v2.py').read_text(encoding='utf-8')
v3 = (H / 'arm_split_host_r11_v3.py').read_text(encoding='utf-8')
oldline = next(n for n in v2.splitlines(keepends=True) if n.startswith(' vv=[m.group(1).decode'))
replacement = ' vv=[]\n try:\n ' + oldline + ' except Exception as vv_error:\n  metadata_errors.append("vv-"+type(vv_error).__name__)\n'
assert v2.replace('arm_split_host_r11_v2.py', 'arm_split_host_r11_v3.py').replace('arm-split-plan-r11-v2.json', 'arm-split-plan-r11-v3.json').replace(oldline, replacement) == v3
plan, oldplan = read(H / 'arm-split-plan-r11-v3.json'), read(H / 'arm-split-plan-r11-v2.json')
for field in ['cohorts', 'candidate6_pins', 'images', 'environment', 'original47_expected_nodeids']: assert plan[field] == oldplan[field]
wholepath = ROOT / '.cache/p4-impl/R11/resume-20261019/coin-m-funding-knowledge-foundation-v1/facts-whole-before-root-v1.json'
assert sha(wholepath) == '4364626640b887c3f040c7dc603d8f7fc58b56d89197f7c3b903ea86631b2dfc'
whole = read(wholepath)
assert len(whole['pins']) == 982 and all(sha(ROOT / n) == d for n, d in whole['pins'].items())
assert all(sha(Path(n)) == d for n, d in whole['shared_memory_pins'].items())
assert git('rev-parse', 'HEAD').strip() == git('rev-parse', 'origin/main').strip() == whole['head'] and git('status', '--porcelain') == ''
review = H / 'arm-split-harness-completed-root-review-v2.json'; assert not review.exists()
review.write_bytes((json.dumps({'status': 'ROOT_ARM_SPLIT_V3_HARNESS_REVIEW_CLOSED', 'evidence_pins': fixed, 'v2_to_v3_only_guarded_vv_decode_and_version_names_proven': True, 'inner_plan43plus4_inputs_config_images_300_and_product5s_unchanged': True, 'old_v1_v2_preserved_unexecuted': True, 'scope': 'Four fresh ARM43/4/43/4 only, no AMD repeat or partial45 donation. Metadata faults and owned lifecycle remain RED/absence-gated. Actual freeze held separately, no actual policy adoption.'}, indent=2) + '\n').encode())
guardpath = H / 'arm-split-actual-guard-root-v3.json'; assert not guardpath.exists()
filtered = {n: d for n, d in whole['pins'].items() if n != '.claude/settings.json'}
assert len(filtered) == 981 and not any('.claude' in Path(n).parts or Path(n).name.startswith('.env') for n in filtered)
guard = {'schema': 'duration-arm-split.actual-guard.v1', 'workspace': str(ROOT), 'branch': 'main', 'head': whole['head'], 'origin_main': whole['head'], 'git_status_porcelain': git('status', '--porcelain'), 'actual_source_pins': filtered, 'actual_filtered_file_count': len(filtered), 'excluded_tracked_Claude_config_git_metadata': git('ls-files', '-s', '--', '.claude/settings.json'), 'shared_memory_pins': whole['shared_memory_pins'], 'distinction': 'Current actual tracked982 minus one Claude config=981. This is not the old private tested981; whole983 includes hash-only ignoredlocal1. No config content copied/displayed.'}
guardpath.write_bytes((json.dumps(guard, indent=2) + '\n').encode())
mapping = {'host_runner_sha256': 'arm_split_host_r11_v3.py', 'inner_runner_sha256': 'arm_split_inner_r11_v1.py', 'plan_sha256': 'arm-split-plan-r11-v3.json', 'runtime_source981_pins_sha256': 'runtime-source981-pins.json', 'source_static_packet_sha256': 'packet.json', 'root_source_static_review_sha256': 'source-static-completed-root-review-v1.json', 'independent_source_static_review_sha256': 'source-static-completed-independent-peer-r11-v1.json', 'independent_RED_peer_sha256': 'runtime-stopped-RED-independent-peer-r11-v2.json', 'independent_RED_manifest_sha256': 'runtime-stopped-RED-manifest-independent-addendum-r11-v1.json'}
release = H / 'arm-split-root-release-v3.json'; assert not release.exists()
release.write_bytes((json.dumps({'status': 'ROOT_RELEASE_DURATION_ARM_SPLIT47_FOUR_COHORTS', **{k: sha(H / n) for k, n in mapping.items()}, 'actual_guard_path': str(guardpath), 'actual_guard_sha256': sha(guardpath), 'root_harness_review_sha256': sha(review), 'whole_freeze_sha256': sha(wholepath), 'functional_slot_available_after_held_auth_four_owned_absence': True, 'MAXONE_cachefunctional': True, 'scope': 'Only exact four fresh ARM cohorts, all47 maintained per leg across disjoint43+4. Stop on any RED; no timeout increase or source/config/product-limit change; independent completed reviews before credit.'}, indent=2) + '\n').encode())
print(json.dumps({'review_sha256': sha(review), 'guard_sha256': sha(guardpath), 'release_sha256': sha(release)}))
