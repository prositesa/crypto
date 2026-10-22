"""Close BC02 at its observed oracle, preserving original pinned zero-credit stop."""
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
epoch = F / 'continuation-runtime-v2/epoch-1792663879690590200'; d = epoch / 'BC02'
tp = epoch / 'terminal.json'; assert sha(tp) == 'd302aa4a48af7a8e54f3e7c8666c347c51a8abac538ca3e8f178b9de11a27d0e'
t = load(tp); rec = load(d / 'receipt.json'); proof = load(d / 'proof.json'); case = load(F / 'mutants/BC02/case.json')
assert t['observed_first_oracle_kills'] == 0 and len(t['cases']) == 1 and t['prior_BC01_original_credited_kills'] == 0
assert rec['classification'] == 'UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP' and not rec['first_oracle_functional_kill']
assert not rec['metadata_errors'] and not rec['timed_out'] and rec['exit'] == proof['pytest_exit'] == 1
assert rec['proof'] == proof and rec['source30_and_selected_five_before_after_exact'] and rec['actual_guard_before_after_exact']
assert sha(d / 'receipt.json') == t['cases'][0]['receipt_sha256']
assert sha(d / 'stdout.txt') == rec['stdout_sha256'] and sha(d / 'stderr.txt') == rec['stderr_sha256']
assert sha(d / 'junit.xml') == proof['junit_raw_sha256'] and sha(d / 'owned-container-cleanup.json') == rec['cleanup_sha256']
cleanup = load(d / 'owned-container-cleanup.json')
assert cleanup['owned_absence_confirmed'] and cleanup['query_exit'] == 0 and not cleanup['kill_attempted']
assert not (d / 'owned-query-stdout.txt').read_bytes().strip() and t['all_owned_names_absent_confirmed']
assert proof['collected_unique_nodeids'] == [case['nodeid']] and proof['collection_errors'] == proof['deselected'] == []
assert [(x['when'], x['outcome']) for x in proof['phase_reports']] == [('setup', 'passed'), ('call', 'failed'), ('teardown', 'passed')]
trace = proof['phase_reports'][1]['longrepr']; rules = case['first_oracle_rules']
assert all(v in trace for k, v in rules.items() if k != 'required_message_fragment')
assert rules['required_message_fragment'] not in trace
assert re.findall(r'^([^\r\n]+\.py:\d+):', trace, re.M)[-1] == 'tests/unit/brain/test_output_check_owner.py:207'
assert trace.splitlines()[-1] == 'E   Failed: DID NOT RAISE GroundingContractError'
source = (B / 'source/tests/unit/brain/test_output_check_owner.py').read_bytes()
nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.With) and n.lineno == 207]
assert len(nodes) == 1 and ast.get_source_segment(source.decode(), nodes[0]).splitlines()[0] == rules['statement_fragment']
xml = ET.parse(d / 'junit.xml').getroot(); failures = list(xml.iter('failure'))
assert len(failures) == 1 and not list(xml.iter('error')) and not list(xml.iter('skipped'))
assert failures[0].text == trace and failures[0].attrib == {'message': 'Failed: DID NOT RAISE GroundingContractError'}
ep = load(H / 'evidence-pins-v2.json'); assert len(ep) == 40
assert all(sha(F / n) == v['sha256'] for n, v in ep.items())
gp = B / 'actual-guard-finite-causal5-root-v2.json'; g = load(gp)
assert sha(gp) == t['actual_guard_sha256'] == '6f8bf5f254010ea0c3840d204ae2a710e6dd23a302e0d2d2407090527a94d47b'
assert all(sha(R / n) == v for n, v in g['actual_source_pins'].items()) and len(g['actual_source_pins']) == 983
assert all(sha(Path(n)) == v for n, v in g['shared_memory_pins'].items())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode().strip()
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == g['head'] and not git('status', '--porcelain')
out = H / 'first-runtime-RED-completed-root-review-v2.json'; assert not out.exists()
result = {'status': 'ROOT_COMPLETED_CAUSAL5_FIRST_RED_BC02_ZERO_CREDIT_PRESERVED', 'terminal_sha256': sha(tp),
 'actual_attempted_cases': 1, 'complete_phase_reports': 3, 'official_credited_kills': 0,
 'not_run': ['BC03', 'BC04', 'BC05', 'BC06'], 'BC01_old_zero_preserved': True,
 'all_owned_names_absent': True, 'actual983_SAME2_HEAD_origin_status_exact': True,
 'actual_first_failure': 'Original frozen refused helper With pytest.raises at line207. Native hook and XML both say Failed: DID NOT RAISE GroundingContractError. Planned location/statement/class fragments match; only old fully-qualified <class ...> message spelling is absent.',
 'classification_scope': 'Preserve host RED/official0 under its pinned literals. No early product refusal, infrastructure failure or later assertion credit inferred. Observed planned oracle is recorded separately, without automatic zero-to-kill transfer.',
 'no_runtime_retry_or_mutant_source_fixture_change': True,
 'next': 'Different terminal peer before a separately reviewed metadata-only continuation of four unstarted cases. Native message matching must remain tied to original frozen pytest.raises AST/helper final frame and matching XML; no BC01/BC02 or baseline rerun.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'official_credited_kills': 0, 'planned_refused_oracle_reached': True}))
