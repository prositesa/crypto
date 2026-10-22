"""Completed ARM split artifact closure:43 full and2 partial vv, never47 credit."""
import base64
import collections
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[3]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
pp = H / 'arm-split-runtime-completed-author-packet-r11-v1.json'
assert sha(pp) == '74a0b7ebc885d7e928b2b15c45fbee3b0930813566fed12b276ea2c1d12f8217'
p = read(pp)
for mapping in [p['artifacts'], p['external_basis']]:
 for n, digest in mapping.items(): assert sha(H / n) == digest, n
epoch = H / p['epoch']; tp = epoch / 'terminal.json'
assert sha(tp) == p['terminal_sha256'] == '0c9a16dfdadd1a4f3ff96ae4f87bdcf2bd5968f90632850192dc284e4b5004ad'
t = read(tp); assert t['status'] == 'RED_STOPPED' and t['cache_slot_free_claim'] is True and t['all_started_owned_names_absent_confirmed'] is True
assert [r['directory'] for r in t['cohorts']] == ['arm64-A-NEW43', 'arm64-A-GLOBAL4']
expected = read(H / 'runtime-source981-pins.json'); assert len(expected) == 981
assert {q.relative_to(H / 'runtime-source').as_posix(): sha(q) for q in (H / 'runtime-source').rglob('*') if q.is_file()} == expected
for name in ['arm64-A-NEW43', 'arm64-A-GLOBAL4']:
 leg = epoch / name; r = read(leg / 'receipt.json'); raw = (leg / 'stdout.txt').read_bytes()
 assert r['stdout_sha256'] == sha(leg / 'stdout.txt') and r['stderr_sha256'] == sha(leg / 'stderr.txt')
 clean = read(leg / 'owned-container-cleanup.json')
 assert sha(leg / 'owned-container-cleanup.json') == r['owned_cleanup_sha256']
 assert r['owned_absence_confirmed'] is True and clean['owned_absence_confirmed'] is True
 assert clean['query_exit'] == 0 and not (leg / 'owned-container-query-stdout.txt').read_bytes().strip()
 assert r['private_source981_before_after_exact'] and r['actual_guard_before_after_exact']
 vv = [v.decode() for v in re.findall(rb'^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$', raw, re.M)]
 if name.endswith('GLOBAL4'):
  assert r['exit'] == 124 and r['timed_out'] is True and r['seconds'] >= 300 and len(vv) == 2
  assert r['proof'] is None and not (leg / 'proof.json').exists() and not (leg / 'report.xml').exists()
  assert raw.rstrip().endswith(b'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src')
  assert clean['kill_exit'] == 0 and r['old_AMD_or_ARM45_partial_credit_donated'] is False
  continue
 assert r['exit'] == 0 and r['status'] == 'GREEN_SELECTED_COHORT_ONLY'
 proof = read(leg / 'proof.json'); assert proof == r['proof']
 blocks = [json.loads(v.split(b' ', 1)[1]) for v in raw.splitlines() if v.startswith(b'DURATION_ARM_COHORT_RESULT ')]
 assert len(blocks) == 1 and base64.b64decode(blocks[0].pop('junit_raw_base64'), validate=True) == (leg / 'report.xml').read_bytes()
 assert blocks[0] == proof and proof['junit_raw_sha256'] == sha(leg / 'report.xml')
 assert len(vv) == len(set(vv)) == 43 and vv == proof['collected_unique_nodeids'] == r['xml_nodeids']
 assert proof['pytest_exit'] == 0 and proof['collection_errors'] == proof['deselected'] == [] and proof['all_selected_passed_no_skips_errors']
 assert len(proof['reports']) == 129 and all(v['outcome'] == 'passed' for v in proof['reports'])
 assert collections.Counter((v['nodeid'], v['when']) for v in proof['reports']) == collections.Counter({(n, phase): 1 for n in vv for phase in ['setup', 'call', 'teardown']})
 cases = ET.fromstring((leg / 'report.xml').read_bytes()).findall('.//testcase')
 assert len(cases) == 43 and not any(list(v) for v in cases)
 assert collections.Counter(v.attrib['classname'].replace('.', '/') + '.py::' + v.attrib['name'] for v in cases) == collections.Counter(vv)
 assert proof['source981_before_after_exact'] and proof['original_conftest_loaded_without_stub'] and proof['original_conftest_sha256'] == expected['tests/conftest.py']
guard = read(H / 'arm-split-actual-guard-root-v3.json')
assert len(guard['actual_source_pins']) == 981 and all(sha(ROOT / n) == h for n, h in guard['actual_source_pins'].items())
assert all(sha(Path(n)) == h for n, h in guard['shared_memory_pins'].items())
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip() == guard['head']
out = H / 'arm-split-runtime-RED-completed-root-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'ROOT_ARM_SPLIT_COMPLETED_RED_ARTIFACT_REVIEW_CLOSED', 'author_packet_sha256': sha(pp), 'terminal_sha256': sha(tp), 'all_artifacts_and_external_pins_raw_exact': True, 'ARM_A_NEW43_complete_vv_hook_XML129phases': True, 'ARM_A_GLOBAL4_timeout124_partial2_vv_completion_credit': 0, 'ARM_B_new43_global4_not_started': True, 'tested_private981_actual_filtered981_distinct_epochs_exact': True, 'all_started_owned_names_absent_confirmed': True, 'no47_or_allfour_acceptance': True, 'latency_cause': 'UNPROVEN; scope-law last started, no product assertion failure observed', 'next': 'Different execution peer closure, then only separately reviewed nine-cohort continuation: retain completedA43, newB43 and all eight single-global A/B cases with original300/source/config/5s.'}, indent=2) + '\n').encode())
print(json.dumps({'review_sha256': sha(out), 'complete_ARM_A_new': 43, 'global_partial_credit': 0}))
