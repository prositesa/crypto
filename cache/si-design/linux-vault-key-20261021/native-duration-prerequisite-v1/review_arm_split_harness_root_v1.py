"""Review-only ARM retry partition; no actual guard, release, test or container."""
import ast
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
fixed = {
 'arm_split_host_r11_v2.py': '34873b6b5f257d1836b726aa013f28e80741909becf8b7c7d3effc51fd3b6c71',
 'arm_split_inner_r11_v1.py': 'db4c9c4a2f324a1fb7fabd945f19cc45420f068acd7c6da953b8667ba05d108c',
 'arm-split-plan-r11-v2.json': 'b8a0e13e3d868084de59f8e82f4ac22322b189d8c360c4914d9f35e1c53aa050',
 'runtime-source981-pins.json': 'd24576138f7d85165e9d344aed57ab9717ae1b65d3eb9c60dcb47d0c7243a399',
 'runtime-stopped-RED-completed-root-v1.json': 'bd3cbc352d0af3bbf90da57c4030b531de111141eb699c56f03f4b866391320b',
 'runtime-stopped-RED-independent-peer-r11-v2.json': 'af5b5b5843057881b3d3aab924ef5590aecc11d0d75dc51dd4f67e8c400f7fb4'}
assert all(sha(H / p) == h for p, h in fixed.items())
for rel in ['arm_split_host_r11_v2.py', 'arm_split_inner_r11_v1.py']: ast.parse((H / rel).read_bytes())
plan = read(H / 'arm-split-plan-r11-v2.json')
assert [(g['leg'], g['cohort'], g['expected_cases']) for g in plan['cohorts']] == [('A', 'NEW43', 43), ('A', 'GLOBAL4', 4), ('B', 'NEW43', 43), ('B', 'GLOBAL4', 4)]
assert all(g['hard_timeout_seconds'] == 300 for g in plan['cohorts'])
assert all(sha(H / 'runtime-source' / n) == h for n, h in read(H / 'runtime-source981-pins.json').items())
for leg in ['A', 'B']:
 groups = [g for g in plan['cohorts'] if g['leg'] == leg]
 one, two = [set(g['expected_nodeids']) for g in groups]
 assert len(one) == 43 and len(two) == 4 and not one & two
 assert one | two == set(plan['original47_expected_nodeids'])
out = H / 'arm-split-harness-completed-root-review-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({
 'status': 'ROOT_ARM_SPLIT_HARNESS_V2_REVIEW_CLOSED_RELEASE_DEFERRED',
 'evidence_pins': fixed, 'all47_maintained_disjoint43plus4_perARMleg': True,
 'inspection': [
  'Private original981 snapshot/source6/config/old conftest untouched; distinct fresh actual guard and SAME2 not copied into snapshot',
  'Fresh43/4/43/4 sequentialMAXONE networknone pinnedARM image/UID1000/readonly/512MiB/originallocaleUTF8/Hypothesis',
  'Original inner source guards and full hook/XML/vv capture; no old37 or AMD rerun, no old partial45 donation',
  'Each functional subprocess hard300; bounded30 kill and30 exact ownedname query; no furthercohort unless absent; raw metadata errors preservedRED',
  'Originalv1 unbounded cleanup flaw retained as PREPARED_NOT_EXECUTED, only hostmetadata repaired in v2'],
 'no_runtime_by_reviewer': True, 'timeout_cause_proven': False,
 'product_five_second_budget_policy_or_financial_limits_changed': False,
 'next': 'Root must freeze fresh actual main/docs/SAME2 after current one-test focused closure and whole checkpoint, then bind this review and exact v2 in a new explicit release. No execution yet.'}, indent=2) + '\n').encode())
print(json.dumps({'review_sha256': sha(out), 'runtime_release_created': False}))
