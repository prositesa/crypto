"""Close only a root-announced terminal B8 continuation from retained raw evidence."""
import argparse
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
H = Path(__file__).resolve().parent; R = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode()
p = argparse.ArgumentParser(); p.add_argument('--terminal-sha256', required=True); a = p.parse_args()
epoch = H / 'continuation-runtime-v2/epoch-1792662468954753300'
terminal_path = epoch / 'terminal.json'; assert sha(terminal_path) == a.terminal_sha256
t = load(terminal_path); plan = load(H / 'runtime-plan-v2.json')
assert sha(H / 'runtime-continuation-root-release-v2.json') == t['root_release_sha256'] == '95e34ecdc716015db6406ced8d45b2e7854d1016373f26a0d16ed7605a5eaea5'
gp = H / 'actual-guard-continuation-root-v2.json'; assert sha(gp) == t['actual_guard_sha256'] == '7e6ac44cda1d47c7dd919ea7af55a119884825b17b4e71ea0c697f68ad4b6dab'
g = load(gp)
def stable():
 assert all(sha(R / n) == d for n, d in g['actual_source_pins'].items())
 assert all(sha(Path(n)) == d for n, d in g['shared_memory_pins'].items())
 names = set(git('ls-files', '--cached', '--others', '--exclude-standard', '-z').split('\0')) - {''}
 names.remove('.claude/settings.json')
 assert names == set(g['actual_source_pins']) and len(names) == g['actual_filtered_file_count'] == 983
 assert git('rev-parse', 'HEAD').strip() == git('rev-parse', 'origin/main').strip() == g['head']
 assert git('status', '--porcelain') == g['git_status_porcelain'] == ''
 assert git('ls-files', '-s', '--', '.claude/settings.json') == g['excluded_tracked_Claude_config_git_metadata']
stable()
assert t['status'] == 'ALL_FOUR_CONTINUATION_COHORTS_GREEN_AMD_A_CROSS_EPOCH_UNION66'
assert t['all_owned_names_absent_confirmed'] and t['cache_slot_free_claim'] and t['no_single66_AMD_A_claim']
assert len(t['legs']) == 4
rows = []; evidence = {str(terminal_path.relative_to(H)): sha(terminal_path)}
for item, group in zip(t['legs'], plan['legs'], strict=True):
 d = epoch / item['directory']; receipt_path = d / 'receipt.json'
 assert sha(receipt_path) == item['receipt_sha256']
 rec = load(receipt_path); proof = load(d / 'proof.json'); cleanup = load(d / 'owned-container-cleanup.json')
 assert rec['proof'] == proof and rec['status'] == 'GREEN_NEW_MODULES_ONLY' and rec['exit'] == 0
 assert not rec['timed_out'] and not rec['metadata_errors'] and rec['actual_guard_before_after_exact'] and rec['private_source30_before_after_exact']
 assert sha(d / 'stdout.txt') == rec['stdout_sha256'] and sha(d / 'stderr.txt') == rec['stderr_sha256']
 assert sha(d / 'report.xml') == proof['junit_raw_sha256'] and sha(d / 'owned-container-cleanup.json') == rec['owned_cleanup_sha256']
 assert cleanup['owned_absence_confirmed'] and cleanup['query_exit'] == 0 and not cleanup['kill_attempted']
 assert not (d / 'owned-container-query-stdout.txt').read_bytes().strip()
 assert sha(d / 'owned-container-query-stdout.txt') == cleanup['query_stdout_sha256']
 assert sha(d / 'owned-container-query-stderr.txt') == cleanup['query_stderr_sha256']
 raw = (d / 'stdout.txt').read_bytes()
 blocks = [json.loads(line.split(b' ', 1)[1]) for line in raw.splitlines() if line.startswith(b'B8_OWNER_NEW_MODULE_RESULT ')]
 assert len(blocks) == 1; raw_proof = blocks[0]; raw_proof.pop('junit_raw_base64')
 assert raw_proof == proof
 ids = group['expected_nodeids']
 vv = [m.group(1).decode() for m in re.finditer(rb'^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$', raw, re.M)]
 xml = ET.parse(d / 'report.xml').getroot()
 xmlids = [n.attrib['classname'].replace('.', '/') + '.py::' + n.attrib['name'] for n in xml.iter('testcase')]
 assert not any(list(xml.iter(tag)) for tag in ['failure', 'error', 'skipped'])
 assert vv == xmlids == proof['collected_unique_nodeids'] == ids and len(set(ids)) == group['expected_cases']
 assert proof['phase_reports'] == [{'nodeid': n, 'when': w, 'outcome': 'passed', 'longrepr': None} for n in ids for w in ['setup', 'call', 'teardown']]
 assert proof['collection_errors'] == proof['deselected'] == [] and proof['pytest_exit'] == 0
 assert proof['observed_module_case_counts'] == group['expected_module_case_counts_from_AST_and_prior_actual_IDs']
 assert proof['observed_family_case_counts'] == group['expected_family_case_counts_from_AST_and_prior_actual_IDs']
 assert rec['image'] == plan['images'][group['architecture']]
 assert proof['network_interfaces'] == ['lo'] and proof['security_status'] == {'CapEff': '0000000000000000', 'NoNewPrivs': '1'}
 assert proof['uid'] == proof['gid'] == 1000 and proof['HOME'] == '/home/tester'
 assert proof['original_full_conftest_without_stub'] and proof['hypothesis_max_examples'] == 500
 rows.append({'cohort': item['directory'], 'observed_cases': len(ids), 'observed_complete_phase_reports': len(proof['phase_reports'])})
 for name in ['receipt.json', 'proof.json', 'report.xml', 'stdout.txt', 'stderr.txt', 'owned-container-cleanup.json']:
  evidence[str((d / name).relative_to(H))] = sha(d / name)
reuse = plan['reused_AMD_A63']; assert all(sha(H / n) == d for n, d in reuse['artifact_pins'].items())
old = load(H / reuse['proof_path'])
passed = [x['nodeid'] for x in old['phase_reports'] if x['when'] == 'call' and x['outcome'] == 'passed']
assert passed == reuse['ids'] and len(set(passed)) == 63 and old['pytest_exit'] == 1
fresh = load(epoch / 'amd64-A/proof.json')['collected_unique_nodeids']
assert not set(fresh) & set(passed) and set(fresh) | set(passed) == set(plan['full66_expected_nodeids_prospective'])
pins = load(H / 'runtime-input-pins-v2.json')
assert len(pins) == 30 and all(sha(H / 'runtime-source-v2' / n) == d for n, d in pins.items())
assert sum(row['observed_cases'] for row in rows) == 201 and sum(row['observed_complete_phase_reports'] for row in rows) == 603
stable()
out = H / 'runtime-continuation-completed-root-review-v2.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'ROOT_COMPLETED_B8_V2_CONTINUATION_GREEN', 'terminal_sha256': sha(terminal_path),
 'cohorts': rows, 'fresh_cases': 201, 'fresh_complete_phase_reports': 603,
 'AMD_A_old63_plus_fresh3_disjoint_union66_not_single66': True,
 'actual983_filtered_SAME2_HEAD_origin_cleanstatus_exact': True, 'runtime30_exact': True,
 'all_four_owned_names_absent': True, 'old_RED65_not_relabelled': True, 'evidence_pins': evidence,
 'actual_B8_CFE_phase_Clock_provider_or_financial_acceptance': False,
 'next': 'Different completed execution peer before any edits. Finite causal6 and duration diagnostic are separately released, never concurrent private functional jobs.'}, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'fresh_cases': 201, 'fresh_phases': 603}))
