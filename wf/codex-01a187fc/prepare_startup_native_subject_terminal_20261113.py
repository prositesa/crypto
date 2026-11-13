"""Archive-linked subject-oracle proof and one exact terminal HANDOFF event."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import re
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-native-subject-qualification-v1'
N = E / 'DIAG-P6-STARTUP-NATIVE-SUBJECT2-A'
H = '0c6aee68b3ae222a573e6b6302e2ed13b30fc5a7'
T = '9d88d7daadb893a1ccd3a1802bb85b035813318a'
NAME = 'tests/safebox/attestd/test_current_status_native_execution.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
actualpath = N / 'ROOT_ACTUAL_RESULT.json'
actual = json.loads(actualpath.read_bytes())
assert actual['head'] == H and actual['tree'] == T
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
assert actual['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
artifacts = actual['actual_artifacts']
preflightpath = E / 'PREFLIGHT.json'
assert sha(preflightpath.read_bytes()) == 'bc1e9d86121755b5e8b5b010e076102b9b527e739af365ccbc45f04295a32887'
preflight = json.loads(preflightpath.read_bytes())
assert preflight['head'] == H and preflight['tree'] == T
pins = preflight['source_pins']
assert len(pins) == 33 and all(sha((W / name).read_bytes()) == value for name, value in pins.items())
start = json.loads((N / 'START.json').read_bytes())
frozen = Path(start['worktree'])
assert frozen.is_relative_to(R / '.claude/worktrees')
source = (frozen / NAME).read_bytes()
assert sha(source) == pins[NAME] == '77c1f3653eb3ac68b98fa4dbad85bb77af035bb044000478dada17a4fefe09cc'
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
assert before == after and before['head'] == H and before['tree'] == T
assert all(before['files'][name]['sha256'] == value for name, value in pins.items())
tree = ast.parse(source.decode('utf-8'))
function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup')
oracles = [ast.parse(text).body[0] for text in preflight['required_subject_oracles_after_actual_execute']]
trials = [node for node in ast.walk(function) if isinstance(node, ast.Try) and len(node.body) >= 4 and isinstance(node.body[0], ast.With) and all(ast.dump(node.body[index + 1]) == ast.dump(oracle) for index, oracle in enumerate(oracles))]
assert len(trials) == 1
assert ast.dump(trials[0].body[0].body[0]) == ast.dump(ast.parse('await rig.service.execute(rig.profile, rig.check, cancel)').body[0])
passed = actual['exit'] == 0 and actual['outcomes'] == {'passed': 2} and not actual['failures'] and actual['skips'] == {} and actual['deselected'] == 0
rawpath = N / 'actual-results/pytest-A.log'
raw = rawpath.read_bytes()
assert sha(raw) == artifacts['pytest-A.log']['sha256']
notes = []
fixed_failure_lines = []
for index, line in enumerate(raw.decode('utf-8').splitlines(), 1):
    match = re.fullmatch(r'\s*E\s+native fixture RPC observation: (\{.*\})\s*', line)
    if match:
        row = json.loads(match.group(1))
        assert set(row) == {'rpc_done', 'rpc_cancelled', 'rpc_frames_kind', 'rpc_frames', 'rpc_exception_type', 'requests_count', 'root_granted', 'native_present', 'reply_formats'}
        assert all(type(row[key]) is bool for key in ['rpc_done', 'rpc_cancelled', 'root_granted', 'native_present'])
        assert type(row['requests_count']) is int and row['requests_count'] >= 0
        assert row['rpc_frames_kind'] in {'stack', 'traceback'} and len(row['rpc_frames']) <= 8 and len(row['reply_formats']) <= 8
        assert set(row['reply_formats']) <= {'brain.status-current.reply.v2', 'brain.status-current.denied.v2', 'unrecognized-format'}
        assert row['rpc_exception_type'] is None or re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+', row['rpc_exception_type'])
        assert all(set(frame) == {'file', 'function', 'line'} for frame in row['rpc_frames'])
        notes.append({'raw_line': index, 'observation': row})
    elif re.fullmatch(r'\s*E\s+native fixture RPC observation failed\s*', line):
        fixed_failure_lines.append(index)
subject_proof = {'head': H, 'tree': T, 'source_sha256': sha(source), 'actual_result_sha256': sha(actualpath.read_bytes()),
                 'identity': actual['identity'], 'outcomes': actual['outcomes'], 'exit': actual['exit'],
                 'unconditional_subject_oracles_after_actual_execute': [ast.unparse(node) for node in oracles],
                 'oracle_lines': [node.lineno for node in trials[0].body[1:4]],
                 'oracles_qualified_by_actual_two_case_pass_and_exact_frozen_controlflow': passed,
                 'inference_boundary': 'A PASS executes the three direct fixture assertions in each selected case; this is fixture grant/native HelperSession/one-request evidence, no physical Root permission or real-account authentication.',
                 'actual_before_cleanup_notes': notes, 'fixed_observer_failure_note_lines': fixed_failure_lines,
                 'no_selected_frame_override': preflight['no_selected_frame_override'], 'unchanged_cleanup_fault_budget': 50,
                 'scope': 'EXACT_FAILED2_FIXTURE_SUBJECT_ONLY_NO_SOLE_LATENCY_CAUSE_OR_PHASE_ACCEPTANCE'}
proofpath = N / 'SUBJECT_ORACLE_QUALIFICATION.json'
assert not proofpath.exists()
proofpath.write_text(json.dumps(subject_proof, indent=2) + '\n', encoding='utf-8')
pgpath = E / 'pregate/RESULT.json'
pg = json.loads(pgpath.read_bytes())
assert pg['exit'] == 0 and pg['head'] == H and pg['tree'] == T and pg['included_RAW_and_all_metadata_before_after_exact']
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip() == H
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
disposition = ('Both failed native-cleanup cases now PASS and their three new direct fixture subject assertions actually passed after execute: grant Event set, exact native HelperSession, exactly one request. No physical Root permission or real-account auth inferred; this qualifies restored fixture subject only, not a sole latency explanation for prior RED.' if passed else
               'Actual failed2 remains RED/unqualified as reported; archive first cause and bounded observer notes, STOP and report Root plus SafeBox owner, no automatic source/product/timeout/harness edits.')
state = (f"Actual NATIVE-SUBJECT2 only source H{H}/T{T}/2513 exit={actual['exit']}, outcomes={json.dumps(actual['outcomes'], sort_keys=True)}, verdict={actual['verdict']}, CLEAN/all2513 RAW+metadata before-after exact, seconds={actual['seconds']}; ROOT {sha(actualpath.read_bytes())}, receipt {artifacts['receipt.json']['sha256']}, raw {sha(raw)}. "
         f"Fresh original defaultPG GREEN{len(pg['actual_affected_paths'])} SHA{sha(pgpath.read_bytes())}. Subject-oracle/frozen-AST qualification {sha(proofpath.read_bytes())}; actual metadata notes={len(notes)}, fixed observer-failure notes={len(fixed_failure_lines)}. "
         + disposition + ' '
         'SourceCP35d2/Native77c1/staticb510/proofd8cc/independentRootSOURCE_C0b5bca reused; only test frame50 override removed to restore original constructor1000, terminal/cleanup fault50/min/cancel/collect/session deadline and all101 old payload/assertion/observer/finally/product constants unchanged. '
         'MF existingFILE1ec→77c1 ONLY/newMF872f4133/all321physical/inverse/deepTOML/kinds/PIN/INVARIANT/7locks proof47b2e6bb held. Sourceother31/policy/prod/Core3a11 exact. '
         'Prior unconfirmed2 REDcdfed and observation2 RED88fca/notes1c742 remain historical actual failures, no relabel; newpipe1 PASS6a1fb/repairedCore4 PASS98fd/original4F2P9e25 preserved, no old1/4/6 replay. '
         'Original243 remains INTERRUPTED/UNQUALIFIED/INCOMPLETE INFRA3/137/strictsummaryABSENT/receipt2a4a/cleanup3854, no whole250 result. '
         'STOP for Root next release; no remaining237/235/formal54/native/default/cohort/portal/VERSION/finaltrain/merge/deploy/full6 acceptance. '
         'Effective samepath answers2b73 qualifiedd4cce keeps real-account sign-ins/captures/canaries/L0L1 probes BLOCKED until P7/P8 acceptance; no early sign-in/auth credit. '
         'Delegated p6_gate_orchestrator exclusive CurrentW Git/index/HF until clean release to ParentRoot; authors HOLD, PortalW ParentRoot separate. PR193 OPEN/DRAFT/noautoMerge, sync99892LOCK_HELD/cache mirror UNCONFIRMED/no lock break.')
prefix = '- اجتاز تصحيح تجهيز الحالتين الفحص الثابت ومراجعة المصدر:'
assert sum(line.startswith(prefix) for line in (W / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()) == 1
event = {'expected_head': H, 'evidence_leaf': 'native-subject2-result-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / STARTUP AUTHORS: CURRENTSTARTUP ' + state,
         'row': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF / win-naji; codex/p6-current-status-startup | ' + state + ' [Draft PR193](https://github.com/prositesa/crypto/pull/193). |',
         'summary_prefix': prefix,
         'summary': ('- نجحت حالتا التنظيف المحددتان بعد تصحيح التجهيز، واجتازتا إثبات منح الجلسة ونوعها وعدد الطلبات. هذا تحقق محدود في تجهيز الاختبار؛ النتائج السابقة ومحاولة٢٤٣ غير المكتملة محفوظة، والقبول الكامل للمرحلة٦ ما زال مفتوحًا والتسجيل الحقيقي مؤجل إلى قبول٧و٨.' if passed else '- سُجل فشل حالتي تجهيز التنظيف مع حفظ السبب والرصد المحدود قبل التنظيف وثبات المصدر. توقف التنفيذ للتشخيص؛ النتائج السابقة ومحاولة٢٤٣ غير المكتملة والقبول الكامل للمرحلة٦ باقية.'),
         'commit_message': 'docs: preserve exact native cleanup subject2 result and remaining Phase6 debt',
         'scope': 'ACTUAL_SCOPED_FIXTURE_SUBJECT2_ONLY_STOP_NO_PHYSICAL_ROOT_REAL_AUTH_OR_PHASE_ACCEPTANCE'}
eventpath = R / '_wf/codex-01a187fc/startup_native_subject_terminal_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(eventpath), 'event_sha256': sha(eventpath.read_bytes()), 'actual_result_sha256': sha(actualpath.read_bytes()), 'subject_proof_sha256': sha(proofpath.read_bytes()), 'outcomes': actual['outcomes'], 'subject_oracles_qualified_by_actual_pass': passed, 'actual_notes': notes}))
