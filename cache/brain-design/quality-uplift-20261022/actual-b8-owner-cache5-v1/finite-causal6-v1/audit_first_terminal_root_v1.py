"""Close the actual first finite attempt without changing its pinned zero-credit classification."""
import ast
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
H = Path(__file__).resolve().parent; B = H.parent; R = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode()
epoch = H / 'runtime/epoch-1792662809654163700'; d = epoch / 'BC01'
tp = epoch / 'terminal.json'; assert sha(tp) == '07bd6170755401577819834e974efabd46c788c09aefa99e1ce8929239cdd6d2'
t = load(tp); receipt = load(d / 'receipt.json'); proof = load(d / 'proof.json'); cleanup = load(d / 'owned-container-cleanup.json')
assert len(t['cases']) == 1 and t['observed_first_oracle_kills'] == 0 and t['status'] == 'STOPPED_NOT_ALL_SIX_CLASSIFIED'
assert receipt['classification'] == 'UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP' and not receipt['first_oracle_functional_kill']
assert not receipt['metadata_errors'] and not receipt['timed_out'] and receipt['exit'] == proof['pytest_exit'] == 1
assert receipt['proof'] == proof and receipt['source30_and_all_six_before_after_exact'] and receipt['actual_guard_before_after_exact']
assert sha(d / 'receipt.json') == t['cases'][0]['receipt_sha256']
assert sha(d / 'stdout.txt') == receipt['stdout_sha256'] and sha(d / 'stderr.txt') == receipt['stderr_sha256']
assert sha(d / 'junit.xml') == proof['junit_raw_sha256'] and sha(d / 'owned-container-cleanup.json') == receipt['cleanup_sha256']
assert cleanup['owned_absence_confirmed'] and cleanup['query_exit'] == 0 and not cleanup['kill_attempted']
assert not (d / 'owned-query-stdout.txt').read_bytes().strip() and t['all_owned_names_absent_confirmed']
case = load(H / 'mutants/BC01/case.json'); node = case['nodeid']
assert proof['collected_unique_nodeids'] == [node] and proof['collection_errors'] == proof['deselected'] == []
phases = proof['phase_reports']
assert [(p['when'], p['outcome']) for p in phases] == [('setup', 'passed'), ('call', 'failed'), ('teardown', 'passed')]
longrepr = phases[1]['longrepr']; rules = case['first_oracle_rules']
assert rules['source_location_fragment'] in longrepr and rules['statement_fragment'] in longrepr
assert rules['class_fragment'] == 'AssertionError' and rules['class_fragment'] not in longrepr
frames = re.findall(r'^([^\r\n]+\.py:\d+):', longrepr, re.M)
assert frames[-1] == 'tests/unit/brain/test_prompt_binding.py:154'
source = (B / 'source/tests/unit/brain/test_prompt_binding.py').read_bytes()
asserts = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Assert) and n.lineno == 154]
assert len(asserts) == 1 and ast.get_source_segment(source.decode(), asserts[0]) == rules['statement_fragment']
xml = ET.parse(d / 'junit.xml').getroot(); failures = list(xml.iter('failure'))
assert len(failures) == 1 and not list(xml.iter('error')) and not list(xml.iter('skipped'))
assert failures[0].text == longrepr and failures[0].get('message', '').startswith('assert ')
assert failures[0].get('type') is None
evidence = load(H / 'evidence-pins-v1.json'); assert len(evidence) == 203 and all(sha(H / n) == value for n, value in evidence.items())
gp = B / 'actual-guard-finite-causal6-root-v1.json'; g = load(gp)
assert sha(gp) == t['actual_guard_sha256'] == '1ec60ba03822848c88767b0e7f2fe21945fb4cb10f5ed7a790480a51f72f6d75'
assert all(sha(R / n) == value for n, value in g['actual_source_pins'].items()) and len(g['actual_source_pins']) == 983
assert all(sha(Path(n)) == value for n, value in g['shared_memory_pins'].items())
assert git('rev-parse', 'HEAD').strip() == git('rev-parse', 'origin/main').strip() == g['head'] and git('status', '--porcelain') == ''
out = H / 'first-runtime-RED-completed-root-review-v1.json'; assert not out.exists()
result = {'status': 'ROOT_COMPLETED_FINITE6_FIRST_RED_ZERO_CREDIT_PRESERVED', 'terminal_sha256': sha(tp),
 'actual_attempted_cases': 1, 'complete_phase_reports': 3, 'call_failures': 1, 'credited_kills_under_original_rules': 0,
 'not_run': ['BC02', 'BC03', 'BC04', 'BC05', 'BC06'], 'all_owned_names_absent': True,
 'actual983_SAME2_HEAD_origin_cleanstatus_exact': True, 'original_preparation203_pins_exact': True,
 'observed_actual_first_oracle': 'The planned frozen assert at test_prompt_binding.py:154 (core_text_pair inequality) fails with equal hashes. Setup/teardown pass and XML failure text equals hook longrepr. No earlier refusal or later assertion is credited.',
 'classification_diagnosis': 'Pinned rules additionally require literal AssertionError in call longrepr. Original pytest --tb=short assertion rewriting emits E assert instead, XML message starts assert and has no type attribute. Host class-fragment check alone fails. Retain original RED/zero credited kills, despite observing the planned assertion.',
 'no_mutant_or_original_source_fixture_or_runtime_retry': True,
 'next': 'Different completed peer/addendum before any further private job. Metadata-only future continuation may fix the finite trusted assertion classifier and run only5 unstarted cases; never rerun BC01 or baseline automatically. No automatic old zero-credit reclassification, actual B8/CFE/phase acceptance or later assertion donation.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'original_credited_kills': 0, 'planned_first_assertion_reached': True}))
