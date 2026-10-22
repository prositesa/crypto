"""Root completed diagnostic RED audit, zero partial pass credit."""
import hashlib
import json
import re
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; R = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
epoch = H / 'scope-stage-runtime/epoch-1792664267269334200'; d = epoch / 'arm64-A-SCOPE'
tp = epoch / 'terminal.json'; assert sha(tp) == '675b06d07f9c6b66b8ff344e2b8e8076ea6847d203196bfb9e7e29dfbd105e4b'
t = load(tp); rec = load(d / 'receipt.json'); cleanup = load(d / 'owned-container-cleanup.json')
assert t['status'] == 'RED_STOPPED' and len(t['cohorts']) == 1 and t['unions'] == {}
assert sha(d / 'receipt.json') == t['cohorts'][0]['receipt_sha256'] == 'eb5906cf7dfe9b7c5ecc76fb15f42ec69e1c7155f416ab999d5f84f5d883d564'
assert rec['exit'] == 124 and rec['timed_out'] and rec['proof'] is None
assert rec['metadata_errors'] == ['AssertionError'] and rec['successful_unique_vv_nodeids'] == [] and rec['xml_nodeids'] == []
assert rec['private_source981_before_after_exact'] and rec['actual_guard_before_after_exact'] and t['final_source_guard_exact']
assert sha(d / 'stdout.txt') == rec['stdout_sha256'] and sha(d / 'stderr.txt') == rec['stderr_sha256']
assert sha(d / 'owned-container-cleanup.json') == rec['owned_cleanup_sha256']
assert cleanup['kill_attempted'] and cleanup['kill_exit'] == cleanup['query_exit'] == 0
assert cleanup['owned_absence_confirmed'] and not cleanup['kill_timeout'] and not cleanup['query_timeout']
assert sha(d / 'owned-container-query-stdout.txt') == cleanup['query_stdout_sha256'] and not (d / 'owned-container-query-stdout.txt').read_bytes().strip()
assert t['all_started_owned_names_absent_confirmed'] and t['cache_slot_free_claim']
raw = (d / 'stdout.txt').read_bytes(); stderr = (d / 'stderr.txt').read_text()
fences = [json.loads(line.split(b' ', 1)[1]) for line in raw.splitlines() if line.startswith(b'DURATION_SCOPE_STAGE_FENCE ')]
assert fences == rec['stage_fences'] and len(fences) == 1
assert fences[0]['stage'] == rec['last_completed_stage'] == 'PYTEST_ENTER'
assert fences[0]['architecture'] == 'arm64' and fences[0]['leg'] == 'A' and fences[0]['pytest_exit'] is None
assert type(fences[0]['tool_monotonic_ns']) is int and fences[0]['tool_monotonic_ns'] >= 0
assert b'collected 1 item' in raw and b'DURATION_ARM_COHORT_RESULT ' not in raw
assert not re.search(rb'^tests/[^\r\n]+ (?:PASSED|FAILED|ERROR)', raw, re.M)
assert 'Timeout (0:02:00)!' in stderr and 'scope.py", line 920 in _stream_findings' in stderr
assert not (d / 'proof.json').exists() and not (d / 'report.xml').exists() and not (epoch / 'arm64-B-SCOPE').exists()
gp = H / 'actual-guard-scope-stage-root-v1.json'; g = load(gp)
assert sha(gp) == t['actual_guard_sha256'] == '64750d5c353fa927fff9737686f3430cc3bd7d13dd937c18965b337c37aae53f'
assert all(sha(R / n) == v for n, v in g['actual_source_pins'].items()) and len(g['actual_source_pins']) == g['actual_filtered_file_count'] == 983
assert all(sha(Path(n)) == v for n, v in g['shared_memory_pins'].items())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode().strip()
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == g['head'] and not git('status', '--porcelain')
assert sha(H / 'runtime-source981-pins.json') == t['private_source981_pins_sha256'] == 'd24576138f7d85165e9d344aed57ab9717ae1b65d3eb9c60dcb47d0c7243a399'
plan = load(H / 'scope-stage-plan-linux-v1.json')
assert all(len(set(v['complete_ids'])) == 46 for v in plan['retained_complete46_per_leg'].values())
out = H / 'scope-stage-runtime-RED-completed-root-review-v1.json'; assert not out.exists()
result = {'status': 'ROOT_COMPLETED_SCOPE_STAGE_RED_ZERO_COMPLETION_CREDIT', 'terminal_sha256': sha(tp),
 'attempted': 'ARM-A-SCOPE', 'exit': 124, 'hard_budget_seconds': 300, 'observed_host_seconds_including_cleanup': rec['seconds'],
 'complete_cases': 0, 'phase_reports_or_XML_claimed': 0, 'B_SCOPE': 'NOT_RUN', 'retained_complete_cases_each_ARM_leg': 46,
 'observed_stage_prefix': fences, 'last_reached_boundary': 'PYTEST_ENTER only; collected1 and incomplete case line; pytest did not return before host timeout.',
 'sampled_stack_only': 'Original120s faulthandler shows scope.py920 _stream_findings -> scan_scope_law -> scan_files -> tripwires157. It locates one sampled execution point; it proves no infinite loop, CPU/IO/teardown cause or product Clock/performance defect.',
 'host_metadata_AssertionError': 'No completed inner result marker exists after timeout, so host rejects proof extraction. No actual product assertion failure is observed.',
 'private981_host_guard_actual983_SAME2_HEAD_origin_cleanstatus_exact': True, 'owned_kill0_query0_absence_confirmed': True,
 'old_RED_and46each_retained_no47_or_partial_credit': True,
 'limits': 'Control tool diagnostic only; no source/policy/config/budget/5s relaxation or actual SI3/Clock acceptance. No automatic retry. Source-only review of sampled scanner is permitted, not a proven performance fix or implementation grant.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'complete_cases': 0, 'last_stage': 'PYTEST_ENTER'}))
