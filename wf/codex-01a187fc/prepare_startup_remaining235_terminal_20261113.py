"""Record the complete bounded remaining235 result; RED forbids formal fallthrough."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-remaining235-v1'
N = E / 'DIAG-P6-STARTUP-REMAINING235-A'
H = '0c6aee68b3ae222a573e6b6302e2ed13b30fc5a7'
T = '9d88d7daadb893a1ccd3a1802bb85b035813318a'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
actualpath = N / 'ROOT_ACTUAL_RESULT.json'
assert sha(actualpath.read_bytes()) == '9f1f8f2db4d3e99d317829d35dda5d7306b2ec13cc08ca7167a569a3056be2a5'
actual = json.loads(actualpath.read_bytes())
assert actual['head'] == H and actual['tree'] == T
assert actual['exit'] == 1 and actual['outcomes'] == {'failed': 3, 'passed': 232}
assert actual['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
assert actual['skips'] == {} and actual['deselected'] == 0
assert len(actual['failures']) == 3
preflightpath = E / 'PREFLIGHT.json'
assert sha(preflightpath.read_bytes()) == '4139694cdc0fc12334617efc729458f1ff2f72e9050deaf7d72d9f065e823032'
preflight = json.loads(preflightpath.read_bytes())
assert preflight['head'] == H and preflight['tree'] == T and preflight['remaining_functions'] == 65 and preflight['remaining_literal_cases'] == 235
pins = preflight['source33_pins']
assert len(pins) == 33 and all(sha((W / name).read_bytes()) == value for name, value in pins.items())
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip()
assert head == 'bba15aabe8b54e2914fb26825303bf4decd87b9e'
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
assert {path.name for path in (E / 'formal54').iterdir()} == {'SELECTORS.json'}
failures = actual['failures']
failed_ids = [row['id'] for row in failures]
failed_functions = list(dict.fromkeys(value.split('[', 1)[0] for value in failed_ids))
assert len(failed_functions) == 2
(E / 'FAILED3_ACTUAL_IDS.json').write_text(json.dumps(failed_ids, indent=2) + '\n', encoding='utf-8')
(E / 'FAILED3_ONLY_FUNCTION_SELECTORS.json').write_text(json.dumps(failed_functions, indent=2) + '\n', encoding='utf-8')
classification = {'head': H, 'tree': T, 'actual_result_sha256': sha(actualpath.read_bytes()),
                  'exit': actual['exit'], 'outcomes': actual['outcomes'], 'identity': actual['identity'],
                  'scope': actual['scope'], 'failures': failures,
                  'formal54_started': False, 'formal_condition_met': False,
                  'disposition': 'STOP; original complete bounded235 result preserved; same SafeBox owner diagnosis required. No automatic source/oracle/product/timeout changes, no replay of passing232.',
                  'older243': 'Still INTERRUPTED/UNQUALIFIED/INCOMPLETE with strict summary absent; this different completed235 scope does not replace its status.'}
classificationpath = E / 'TERMINAL_CLASSIFICATION.json'
assert not classificationpath.exists()
classificationpath.write_text(json.dumps(classification, indent=2) + '\n', encoding='utf-8')
artifacts = actual['actual_artifacts']
state = (f"Actual REMAINING235 diagnostic TERMINAL RED exit1/3FAIL232PASS/CLEAN source H{H}/T{T}/2513; all2513 RAW+metadata before-after exact, step{actual['seconds']}s, no skips/deselection. "
         f"ROOT {sha(actualpath.read_bytes())}, receipt {artifacts['receipt.json']['sha256']}, raw {artifacts['pytest-A.log']['sha256']}; classification {sha(classificationpath.read_bytes())}. "
         'Failures: test_actual_core_denial_after_native_cleanup_retires_only_original_current_debt[revoke] and [forward-then-raise], actual PROV.CLI_ERROR versus expected CLI_ERROR; test_actual_core_preflight_denial_cancels_eligibility_without_root_launch, actual KeyError stdout_sha256 then RuntimeRefusedError STATUS_CLEANUP_UNCONFIRMED. '
         'These are observed errors, not an inferred product/oracle remedy or sole cause. Passing232 and complete actual3 failed IDs preserved; two whole-function selectors cover exactly3 failed cases for owner preparation, not dispatched. '
         'STOP: formal54 NOT DISPATCHED (only selector preparation exists); conditional GREEN/CLEAN prerequisite failed. Root/SafeBox owner must diagnose exact original tracebacks, claim any justified source repair before edit, freeze/pin/review/currentPG then only failed3 if released; no automatic product, RootABI, grant, budget/timeout, harness or oracle relaxation and no passing232 replay. '
         'Census/current input qualification4139694c:76fn250 minus11fn15 prior covered=65fn235; source33 Core3a11/Native77c1/MF872f/policycd702 and originalsource reviews held. Existing originalPG6a0ea59 GREEN54 reused; no redundant PG or defaultscope/formal probe after RED. '
         'Earlier nativeSubject2 PASS922802 with3 real fixture subject assertions qualifiedb30d15, newpipe1 PASS6a1fb, Core4PASS98fd+baseline2PASS9e25 inputbridges retained; no old1/4/6 replay. Earlier4F2P/cdfed/88fca actual REDs preserved. '
         'Original243 remains INTERRUPTED/UNQUALIFIED/INCOMPLETE INFRA3/137/strictsummaryABSENT/receipt2a4a/cleanup3854, no freshwhole250 or phase upgrade. '
         'No formal54/native/default/cohort/portal/VERSION/finaltrain/release/merge/deploy/full6 acceptance. Effective samepath answers2b73 qualifiedd4cce keeps real-account sign-ins/captures/canaries/L0L1 probes BLOCKED until P7/P8 acceptance. '
         'CurrentW delegated p6_gate_orchestrator exclusive Git/index/HF until explicit clean release to ParentRoot; no source changes by checkowner, source authors HOLD, Parent PortalW separate. PR193 OPEN/DRAFT/noautoMerge, sync99892 LOCK_HELD/cache mirror UNCONFIRMED/no break.')
prefix = '- حُجز تشغيل٢٣٥ حالة متبقية بعد مطابقة الإيصالات وشجرة المصدر واستبعاد الحالات المغطاة بدقة.'
assert sum(line.startswith(prefix) for line in (W / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()) == 1
event = {'expected_head': head, 'evidence_leaf': 'remaining235-result-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / STARTUP AUTHORS: CURRENTSTARTUP ' + state,
         'row': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF / win-naji; codex/p6-current-status-startup | ' + state + ' [Draft PR193](https://github.com/prositesa/crypto/pull/193). |',
         'summary_prefix': prefix, 'summary': '- انتهت الحالات المتبقية بـ٢٣٢ نجاحًا و٣ إخفاقات في اختبارَي الخزنة، مع ثبات المصدر وحفظ السجلات. توقف الانتقال إلى النطاق الكامل؛ التالي تشخيص الحالات الثلاث وإصلاحها تحت مالكها دون إعادة الناجح. محاولة٢٤٣ السابقة غير مكتملة والقبول الكامل للمرحلة٦ ما زال مفتوحًا.',
         'commit_message': 'docs: preserve remaining235 actual three failures and stop formal qualification',
         'scope': 'ACTUAL_DIAGNOSTIC_REMAINING235_RED_ONLY_FORMAL_NOT_DISPATCHED_NO_PHASE_ACCEPTANCE'}
eventpath = R / '_wf/codex-01a187fc/startup_remaining235_terminal_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(eventpath), 'event_sha256': sha(eventpath.read_bytes()), 'classification_sha256': sha(classificationpath.read_bytes()),
                  'actual_result_sha256': sha(actualpath.read_bytes()), 'receipt_sha256': artifacts['receipt.json']['sha256'], 'raw_sha256': artifacts['pytest-A.log']['sha256'], 'failed_case_ids': failed_ids, 'formal_started': False}))
