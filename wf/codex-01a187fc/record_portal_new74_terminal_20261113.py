"""Parent-delegated Portal HANDOFF-only terminal record; preserve exact actual evidence."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-runtime-next-v1'
E = Q / 'remaining74-v1'
N = E / 'DIAG-P6-PORTAL-REMAINING74-A'
O = E / 'terminal-record-v1'
H = '45c3b662e4a51bcb9f3d79473f03eef01546c124'
T = 'c8f9526d05a6b4526722b7cc410c15c07a9ba094'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not O.exists()
actualpath = N / 'ROOT_ACTUAL_RESULT.json'
assert sha(actualpath.read_bytes()) == '95c6e7f3b59e25b629bb9ccb908b3aeedb2dc364651aed924655ee8142a18cd2'
actual = json.loads(actualpath.read_bytes())
assert actual['head'] == H and actual['tree'] == T and actual['exit'] == 1
assert actual['outcomes'] == {'failed': 1, 'passed': 73} and actual['skips'] == {} and actual['deselected'] == 0
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
assert actual['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING' and len(actual['failures']) == 1
preflightpath = E / 'PREFLIGHT.json'
assert sha(preflightpath.read_bytes()) == '282d2e99b7e1da9a5d01c53620858dd062f096da0efa0c39d072528d5e13cede'
preflight = json.loads(preflightpath.read_bytes())
pins = preflight['source9_pins']
assert len(pins) == 9 and preflight['head'] == H and preflight['tree'] == T
pgpath = Q / 'pregate-v1/RESULT.json'
assert sha(pgpath.read_bytes()) == preflight['pregate_sha256'] == '6378636440d0c57f699c84695031c5e412fdbe2549f0e9163c95818e2ac01a38'
pg = json.loads(pgpath.read_bytes())
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
assert before == after == json.loads((Q / 'pregate-v1/AFTER.json').read_bytes())
assert before['git_metadata_count'] == before['physical_included_count'] == 2539
assert 'deploy/router/bootstrap.toml' not in before['files']
assert all(before['files'][name]['sha256'] == value for name, value in pins.items())
effective = preflight['effective6_pins']
frozen = Path(json.loads((N / 'START.json').read_bytes())['worktree'])
assert frozen.is_relative_to(R / '.claude/worktrees')
assert {name: sha(((R if name.startswith('.cache/') else frozen) / name).read_bytes()) for name in effective} == effective
assert all(sha((frozen / name).read_bytes()) == value for name, value in pins.items())
rows = json.loads((E / 'SELECTED_NEW74_AST.json').read_bytes())
assert len(rows) == 19 and sum(row['literal_cases'] for row in rows) == 74
failed_id = actual['failures'][0]['id']
assert failed_id == 'tests/unit/brain/test_adminwire.py::test_private_projection_envelope_cap_refuses_instead_of_truncating_rows'
failed_rows = [row for row in rows if row['selector'] == failed_id]
assert len(failed_rows) == 1 and failed_rows[0]['literal_cases'] == 1
passing = [row for row in rows if row['selector'] != failed_id]
assert len(passing) == 18 and sum(row['literal_cases'] for row in passing) == 73
for row in rows:
    assert before['files'][row['selector'].split('::')[0]]['sha256'] == row['source_sha256']
summarypath = N / 'actual-results/summary.json'
assert sha(summarypath.read_bytes()) == actual['actual_artifacts']['summary.json']['sha256']
report = json.loads(summarypath.read_bytes())['steps']['pytest-A']['report']
assert report['outcomes'] == actual['outcomes'] and not {'passed_ids', 'nodeids'} & report.keys()
healthy_path = Q / 'healthy-first-v1/DIAG-P6-PORTAL-CORE-HEALTHY1-A/ROOT_ACTUAL_RESULT.json'
assert sha(healthy_path.read_bytes()) == preflight['healthy1_result_sha256'] == 'd38c88349e6bcdf7a06e9e2c50cb4b345df5296f593ded002b3bbaef50e2b725'
healthy = json.loads(healthy_path.read_bytes())
assert healthy['outcomes'] == {'passed': 1} and healthy['head'] == H and healthy['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert all(sha((R / name).read_bytes()) == value for name, value in preflight['tool_pins'].items())
O.mkdir()
membership = {'head': H, 'tree': T, 'actual_result_sha256': sha(actualpath.read_bytes()), 'actual_outcomes': actual['outcomes'],
              'actual_failed_nodeids': [failed_id], 'original_report_keys': sorted(report),
              'individual_actual_positive_nodeids_available': False, 'individual_actual_positive_nodeids': None,
              'passing_function_count': len(passing), 'source_bound_passing_case_count': sum(row['literal_cases'] for row in passing),
              'source_bound_passing_scopes': passing,
              'derivation': 'Complete observed74 report, no skips/errors/collection/deselection and one plain failed function/case; the other18 whole selected functions cover73 actualpasses. Frozen AST/cardinality/source hashes, not a fabricated original positive-ID log.',
              'scope': 'EXISTING_ACTUAL_RESULT_AND_SOURCE_MEMBERSHIP_ONLY_NO_REPLAY'}
membership_path = E / 'PASSING73_SCOPE_MEMBERSHIP.json'
assert not membership_path.exists()
membership_path.write_text(json.dumps(membership, indent=2) + '\n', encoding='utf-8')
failed_path = E / 'FAILED1_ONLY_SELECTORS.json'
assert not failed_path.exists()
failed_path.write_text(json.dumps([failed_id], indent=2) + '\n', encoding='utf-8')
terminal = {'tested_head': H, 'tested_tree': T, 'tracked_count': 2539, 'actual_result_sha256': sha(actualpath.read_bytes()),
            'identity': actual['identity'], 'scope': actual['scope'], 'exit': actual['exit'], 'outcomes': actual['outcomes'],
            'source9_review_sha256': preflight['independent_source9_review_sha256'], 'source9_pins': pins,
            'all2539_RAW_and_metadata_before_after_match_original_PG': before == after,
            'effective6_before_after_exact': effective, 'failure': actual['failures'][0],
            'passing_membership_sha256': sha(membership_path.read_bytes()), 'healthy1_distinct_sha256': sha(healthy_path.read_bytes()),
            'normal64_started': False, 'schema_cap_subject': 'UNQUALIFIED_PENDING_EXACT_DIAGNOSIS_AND_TARGETED_REPAIR',
            'disposition': 'STOP; no source edits or replay of73/healthy1/legacy37/Current3. Parent source claim required before any repair. Normal64 blocked by this Portal1 plus known upstream Current3 until repaired/joined/qualified.',
            'runtime_authority': 'Fixture x86 diagnostic only; no real UID1001/1002, Root authority, paired HTTP/TLS/SSE/default/cohort/real-account or phase acceptance.'}
terminalpath = E / 'TERMINAL_RESULT.json'
assert not terminalpath.exists()
terminalpath.write_text(json.dumps(terminal, indent=2) + '\n', encoding='utf-8')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def put(path, value):
    with path.open('xb') as stream:
        stream.write((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))
def git(label, *args):
    command = ['git', '-c', 'core.fsmonitor=false', *args]
    with (O / (label + '.stdout.log')).open('xb') as out, (O / (label + '.stderr.log')).open('xb') as err:
        child = subprocess.Popen(command, cwd=W, env=env, stdout=out, stderr=err)
        put(O / (label + '.PROCESS.json'), {'command': command, 'pid': child.pid, 'workflow_pid': os.getpid()})
        code = child.wait()
    raw = (O / (label + '.stdout.log')).read_bytes()
    put(O / (label + '.RESULT.json'), {'exit': code, 'stdout_sha256': sha(raw), 'stderr_sha256': sha((O / (label + '.stderr.log')).read_bytes())})
    if code:
        raise SystemExit(code)
    return raw
assert git('head-before', 'rev-parse', 'HEAD').decode().strip() == '727b845ca9630b8711df5326fd2049276760b7b8'
assert git('branch', 'branch', '--show-current').decode().strip() == 'codex/p6-portal-core-ipc'
assert not git('status-before', 'status', '--porcelain').strip()
assert not git('index-before', 'diff', '--cached', '--name-only').strip()
assert all(sha((W / name).read_bytes()) == value for name, value in pins.items())
hf = W / 'docs/HANDOFF.md'
old = hf.read_bytes()
nl = '\r\n' if b'\r\n' in old else '\n'
text = old.decode('utf-8')
assert '\r' not in text.replace(nl, '')
now_rows = [part for part in text.split(nl + nl) if part.startswith('ANSWER ') and 'PORTALCOREIPC ' in part]
board_rows = [line for line in text.splitlines() if line.startswith('| P6 private portal Core IPC consumer |')]
summary_rows = [line for line in text.splitlines() if line.startswith('- نجح أول اختبار قراءة منCore إلى عميل البوابة علىLinux')]
assert len(now_rows) == len(board_rows) == len(summary_rows) == 1
artifacts = actual['actual_artifacts']
state = (f"Actual NEW74 diagnostic TERMINAL RED1FAIL73PASS/CLEAN on H{H}/T{T}/2539, all2539 public RAW+Git metadata before/after exact and matching originalPG64; step{actual['seconds']}s, no skips/deselection. "
         f"ROOT {sha(actualpath.read_bytes())}, receipt {artifacts['receipt.json']['sha256']}, raw {artifacts['pytest-A.log']['sha256']}; terminal {sha(terminalpath.read_bytes())}, passing membership {sha(membership_path.read_bytes())}. "
         'Sole failure tests/unit/brain/test_adminwire.py::test_private_projection_envelope_cap_refuses_instead_of_truncating_rows line448: expected WireError regex frame size, actual invalid message. Schema/envelope-cap subject UNQUALIFIED pending exact diagnosis by delegated SafeBox owner; no product defect, cap bypass, sole cause or oracle remedy inferred. '
         'Source-bound18 wholly passing function scopes cover73 actualpasses; original recorder omits individual positive nodeIDs, no invented IDs or replay. Derivation282d2e99: Adminnew5fn21 +Core13fn34 minus exacthealthy1 +Arch2fn20=19fn74; old37 codec functions and old129architecture definitions exact. '
         'Earlier healthy1 PASSd38c8834/CLEAN/6.9s on SAME H45 source2539 remains distinct, not freshwhole75; legacy37/healthy1/Current3 never selected here. OriginalPG63786364 GREEN64 retained; source9/effective6 beforeafter held and independent integrated SOURCE_ONLY_C0634590/open0 remains source-only. IR01/IR02/ARCH01 prior findings/repairs7494/f7cc and old static/preparation failures retained historically. '
         'STOP normal64: known upstream Current remaining2353FAIL232PASS9f1f on source0c6 is inherited byH45 and this newPortal1 also needs qualification; no full64 or other tests dispatched. Root will claim only captest before edit, qualify SAME native strict reply/schema+canonical payload cap, original private pack exact cap refusal and separate public sanitization, keep128rows/limits and all oldassertions; pending static/review/newfreeze/PG/failed1-only release. Source9 HOLD; no source edits by checkowner. '
         'Current repair/source/PG remains Parent Root separate; no CurrentW edits. Parent current-device HTTP runtime implementation is separately claimed and cannot borrow this gate credit. Required affected/private90/legacy37, actual1001/1002 custody, paired HTTP/TLS/SSE/device lifetime/default/cohort/VERSION/history/release/finaltrain/verifiedmerge/deploy/full6 remain OPEN. '
         'Effective samepath answers2b73 qualifiedd4cce: realaccount sign-ins/Kimi/captures/canaries/L0L1 probes BLOCKED until P7/P8 acceptance, no early sign-in/auth credit. PR194 OPEN/DRAFT/noautoMerge; latestsync99892 LOCK_HELD/cache/memory mirror UNCONFIRMED/no break. Delegated p6_gate_orchestrator owns Portal Git/index/HF docs-result only until clean release to ParentRoot; source authors HOLD.')
new_now = 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / PORTAL AUTHORS: PORTALCOREIPC ' + state
new_row = '| P6 private portal Core IPC consumer | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator docs-result / win-naji; [Draft#194](https://github.com/prositesa/crypto/pull/194) | ' + state + ' |'
new_summary = '- انتهت حالات البوابة الجديدة بـ٧٣ نجاحًا وإخفاق واحد في اختبار حد حجم الرسالة، مع ثبات المصدر وحفظ الاختبار الناجح السابق منفصلًا. إثبات حد الحجم غير مؤهل حتى التشخيص والتصحيح المحدد؛ النطاق الكامل متوقف أيضًا على إخفاقات الخزنة الثلاث وربط إصلاحها. المرحلة٦ ما زالت مفتوحة.'
replacements = [(now_rows[0], new_now), (board_rows[0], new_row), (summary_rows[0], new_summary)]
updated = text
for original, replacement in replacements:
    assert updated.count(original) == 1
    updated = updated.replace(original, replacement, 1)
inverse = updated
for original, replacement in reversed(replacements):
    assert inverse.count(replacement) == 1
    inverse = inverse.replace(replacement, original, 1)
assert inverse.encode('utf-8') == old
(O / 'HANDOFF.before.md').write_bytes(old)
put(O / 'HANDOFF_DELTA.json', {'only_owned_Now_row_Arabic': True, 'whole_byte_inverse_exact': inverse.encode('utf-8') == old,
                              'before_sha256': sha(old), 'after_sha256': sha(updated.encode('utf-8'))})
assert hf.read_bytes() == old
hf.write_bytes(updated.encode('utf-8'))
git('stage', 'add', '--', 'docs/HANDOFF.md')
assert git('staged', 'diff', '--cached', '--name-only').decode('utf-8').splitlines() == ['docs/HANDOFF.md']
git('commit', 'commit', '-m', 'docs(p6): preserve Portal new74 actual cap failure and passing scopes')
head = git('head-after', 'rev-parse', 'HEAD').decode().strip()
tree = git('tree-after', 'rev-parse', 'HEAD^{tree}').decode().strip()
assert git('commit-files', 'diff-tree', '--no-commit-id', '--name-only', '-r', 'HEAD').decode('utf-8').splitlines() == ['docs/HANDOFF.md']
inventory = [row.split(b'\t', 1)[1].decode('utf-8') for row in git('inventory-after', 'ls-tree', '-r', '-z', 'HEAD').split(b'\0') if row]
assert len(inventory) == 2539 and 'deploy/router/bootstrap.toml' not in inventory
assert all(sha((W / name).read_bytes()) == value for name, value in pins.items())
git('push', 'push', 'origin', 'HEAD:refs/heads/codex/p6-portal-core-ipc')
assert git('remote', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-core-ipc').decode().split()[0] == head
assert not git('status-after', 'status', '--porcelain').strip()
put(O / 'RESULT.json', {'head': head, 'tree': tree, 'parent': '727b845ca9630b8711df5326fd2049276760b7b8',
                        'tested_head': H, 'tested_tree': T, 'tracked_count': 2539, 'remote_verified': True,
                        'source9_after_exact': pins, 'actual_result_sha256': sha(actualpath.read_bytes()),
                        'terminal_sha256': sha(terminalpath.read_bytes()), 'passing_membership_sha256': sha(membership_path.read_bytes()),
                        'HF_only': True, 'only_owned_Now_row_Arabic': True, 'normal64_started': False,
                        'scope': 'ACTUAL_SCOPED_NEW74_RED_RESULT_DOCS_ONLY_NO_SOURCE_OR_PHASE_ACCEPTANCE'})
print(json.dumps({'head': head, 'tree': tree, 'result_sha256': sha((O / 'RESULT.json').read_bytes()),
                  'terminal_sha256': sha(terminalpath.read_bytes()), 'passing_membership_sha256': sha(membership_path.read_bytes()),
                  'outcomes': actual['outcomes'], 'normal64_started': False, 'remote_verified': True}))
