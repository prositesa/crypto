"""Close four actual finite outcomes, keeping every original classifier credit."""
import ast
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
H = Path(__file__).resolve().parent; F = H.parent; B = F.parent; R = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
epoch = F / 'continuation-runtime-v3/epoch-1792664781161521300'
tp = epoch / 'terminal.json'; assert sha(tp) == 'ea9a6fdb189cff3798fd5967e7391c2167de29766a25ac0a04d3ab373e06d0b8'
t = load(tp); plan = load(F / 'runtime-continuation-plan-v3.json')
assert [row['case_id'] for row in t['cases']] == ['BC03', 'BC04', 'BC05', 'BC06']
assert t['status'] == 'STOPPED_NOT_ALL_FOUR_CONTINUATION_CASES_CLASSIFIED' and t['observed_first_oracle_kills'] == 3
assert t['prior_BC01_original_credited_kills'] == t['prior_BC02_original_credited_kills'] == 0
assert t['all_owned_names_absent_confirmed'] and t['cache_slot_free_claim']
rows = []; evidence = {str(tp.relative_to(F)): sha(tp)}
for entry, case in zip(t['cases'], plan['cases'], strict=True):
 d = epoch / case['id']; rec = load(d / 'receipt.json'); proof = load(d / 'proof.json')
 assert sha(d / 'receipt.json') == entry['receipt_sha256'] and rec['proof'] == proof
 assert rec['exit'] == proof['pytest_exit'] == 1 and not rec['timed_out'] and rec['metadata_errors'] == []
 assert rec['source30_and_selected_four_before_after_exact'] and rec['actual_guard_before_after_exact']
 assert sha(d / 'stdout.txt') == rec['stdout_sha256'] and sha(d / 'stderr.txt') == rec['stderr_sha256']
 assert sha(d / 'junit.xml') == proof['junit_raw_sha256'] and sha(d / 'owned-container-cleanup.json') == rec['cleanup_sha256']
 cleanup = load(d / 'owned-container-cleanup.json')
 assert cleanup['query_exit'] == 0 and cleanup['owned_absence_confirmed'] and not cleanup['kill_attempted']
 assert sha(d / 'owned-query-stdout.txt') == cleanup['query_stdout_sha256'] and not (d / 'owned-query-stdout.txt').read_bytes().strip()
 assert proof['collected_unique_nodeids'] == [case['nodeid']] and proof['collection_errors'] == proof['deselected'] == []
 phases = proof['phase_reports']
 assert [(x['when'], x['outcome']) for x in phases] == [('setup', 'passed'), ('call', 'failed'), ('teardown', 'passed')]
 trace = phases[1]['longrepr']; rules = case['first_oracle_rules']
 frames = re.findall(r'^([^\r\n]+\.py:\d+):', trace, re.M)
 line = {'BC03': 337, 'BC04': 207, 'BC05': 207, 'BC06': 485}[case['id']]
 assert frames[-1] == 'tests/unit/brain/test_output_check_owner.py:' + str(line)
 assert rules['statement_fragment'] in trace
 xml = ET.parse(d / 'junit.xml').getroot(); failures = list(xml.iter('failure'))
 assert len(failures) == 1 and failures[0].text == trace and not list(xml.iter('error')) and not list(xml.iter('skipped'))
 msg = failures[0].attrib['message']
 source = (F / case['source_relative'] / 'tests/unit/brain/test_output_check_owner.py').read_bytes()
 if case['id'] in ('BC03', 'BC06'):
  nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Assert) and n.lineno == line]
  assert len(nodes) == 1 and ast.get_source_segment(source.decode(), nodes[0]) == rules['statement_fragment']
  assert msg.startswith('assert ') if case['id'] == 'BC03' else msg.startswith('AssertionError: assert ')
 else:
  assert msg == 'Failed: DID NOT RAISE GroundingContractError'
  assert trace.splitlines()[-1] == 'E   ' + msg
 raw = (d / 'stdout.txt').read_bytes()
 vv = [(m.group(1).decode(), m.group(2).decode()) for m in re.finditer(rb'^(tests/[^\r\n]+?::[^\r\n]+?) (PASSED|FAILED)(?: \[\s*\d+%\])?\r?$', raw, re.M)]
 assert vv == [(case['nodeid'], 'FAILED')]
 credited = case['id'] != 'BC06'
 assert rec['first_oracle_functional_kill'] == entry['kill'] == credited
 assert rec['classification'] == ('INTENDED_FIRST_ORACLE_FUNCTIONAL_FAILURE' if credited else 'UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP')
 rows.append({'case_id': case['id'], 'observed_complete_phases': 3, 'actual_first_oracle_line': line, 'official_credited_kill': credited,
  'actual_planned_oracle_reached': True, 'xml_message': msg})
 for name in ['receipt.json', 'proof.json', 'junit.xml', 'stdout.txt', 'stderr.txt', 'owned-container-cleanup.json']:
  evidence[str((d / name).relative_to(F))] = sha(d / name)
gp = B / 'actual-guard-finite-causal4-root-v3.json'; g = load(gp)
assert sha(gp) == t['actual_guard_sha256'] == '7b06ad74879b0be7337a08574b71530489adc91079a4e0247efb0fd583589f1d'
assert all(sha(R / n) == v for n, v in g['actual_source_pins'].items()) and len(g['actual_source_pins']) == 983
assert all(sha(Path(n)) == v for n, v in g['shared_memory_pins'].items())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode().strip()
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == g['head'] and not git('status', '--porcelain')
assert all(sha(B / n) == v for n, v in plan['immutable_basis'].items())
out = H / 'runtime-completed-root-review-v3.json'; assert not out.exists()
result = {'status': 'ROOT_COMPLETED_FOUR_FINITE_OUTCOMES_ORIGINAL_RED_AND_CREDITS_PRESERVED',
 'terminal_sha256': sha(tp), 'rows': rows, 'four_cases_complete_phases': 12, 'official_new_credited_kills': 3,
 'BC06_official_zero': True, 'BC01_BC02_old_official_zero': True, 'all_six_cases_attempted_once_across_three_epochs': True,
 'BC06_diagnosis': 'Planned original identity Assert485 is reached. Native pytest XML/message explicitly prefixes AssertionError: assert, whereas v2/v3 finite matcher admits only assert prefix. Preserve official0 and RED, no automatic transfer or rerun. Other cases use native different formatting; no global formatter causal claim.',
 'all_owned_absent_actual983_SAME2_HEAD_origin_cleanstatus_exact': True, 'evidence_pins': evidence,
 'later_assertion_credit_or_baseline_rerun': False,
 'limits': 'Observed intended first-oracle locations and pinned official classifier credits are distinct. Never claim six official kills, all-classified GREEN, actual B8/CFE/Clock/phase or financial acceptance. Separate different execution peer before edits; no remaining unstarted finite case.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'official_credited_kills': 3, 'observed_cases': 4}))
