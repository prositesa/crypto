"""Canonical normal54 terminal disposition and same-task HANDOFF event, never a phase upgrade."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-startup-formal54-v1'
N = E / 'PRE-P6-STARTUP-CURRENT54-A'
H = '8fb909673c07d0307fdc737ac0e1b7f829c3f4c5'
T = '112b93c81300ecf6ed35425dfb44ea42fcd4ebe5'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
pfpath = E / 'PREFLIGHT.json'
assert sha(pfpath.read_bytes()) == 'e0f34bc81586e841ac36c10c149757d5aa8c9f3dc8d8f7e761f00fba00972aa1'
pf = json.loads(pfpath.read_bytes())
actualpath = N / 'ROOT_ACTUAL_RESULT.json'
actual = json.loads(actualpath.read_bytes())
assert actual['head'] == H and actual['tree'] == T
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
assert isinstance(actual['scope'], dict) and actual['scope']['delta'] is False
assert actual['scope']['required'] == pf['actual_affected_paths']
assert len(actual['scope']['required']) == 54 and actual['scope']['base'] == pf['current_default_merge_base']
artifacts = actual['actual_artifacts']
summarypath = N / 'actual-results/summary.json'
assert sha(summarypath.read_bytes()) == artifacts['summary.json']['sha256']
summary_actual = json.loads(summarypath.read_bytes())
report_actual = summary_actual['steps']['pytest-A']['report']
assert report_actual['failures'] == actual['failures']
assert report_actual['outcomes'] == actual['outcomes']
assert report_actual['skips'] == actual['skips']
assert len(summary_actual['findings']) == 1 + len(actual['failures'])
receiptpath = N / 'actual-results/receipt.json'
assert sha(receiptpath.read_bytes()) == artifacts['receipt.json']['sha256']
receipt = json.loads(receiptpath.read_bytes())
assert receipt['scope'] == actual['scope'] and receipt['exit'] == actual['exit']
assert receipt['command'][0:4] == ['scripts/linux_gate.py', 'pytest', '--leg', 'A']
assert receipt['command'][receipt['command'].index('--') + 1:] == pf['actual_affected_paths']
assert not any(value == '--diagnostic' or value.startswith('--delta-base') for value in receipt['command'])
start = json.loads((N / 'START.json').read_bytes())
F = Path(start['worktree'])
assert F.is_relative_to(R / '.claude/worktrees')
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
pgafter = json.loads((B / 'root-remaining235-v1/failed3-mapping-pregate-v1/AFTER.json').read_bytes())
assert before == after == pgafter and before['head'] == H and before['tree'] == T
assert before['git_metadata_count'] == before['physical_included_count'] == 2513
assert 'deploy/router/bootstrap.toml' not in before['files']
pins = pf['source33_pins']
assert len(pins) == 33 and all(after['files'][name]['sha256'] == value for name, value in pins.items())
assert all(sha((W / name).read_bytes()) == value for name, value in pins.items())
effective_after = {name: sha(((R if name.startswith('.cache/') else F) / name).read_bytes()) for name in pf['effective6_pins']}
tools_after = {name: sha((R / name).read_bytes()) for name in pf['tool_pins']}
extra_input_issues = []
if effective_after != pf['effective6_pins']:
    extra_input_issues.append('Effective authority/plan inputs drifted after dispatch; preserve actual result but hold further acceptance pending qualification.')
if tools_after != pf['tool_pins']:
    extra_input_issues.append('Original tool bytes drifted after dispatch; preserve actual result but hold qualification.')
green = actual['exit'] == 0 and actual['verdict'] == 'GREEN' and not actual['failures'] and not extra_input_issues
disposition = {'head': H, 'tree': T, 'actual_result_sha256': sha(actualpath.read_bytes()),
               'actual_scope': actual['scope'], 'normal_default_scope_exact54': actual['scope']['required'] == pf['actual_affected_paths'],
               'identity': actual['identity'], 'exit': actual['exit'], 'verdict': actual['verdict'],
               'outcomes': actual['outcomes'], 'skips': actual['skips'], 'deselected': actual['deselected'],
               'failures': actual['failures'], 'source33_pins_after': pins, 'effective6_after': effective_after,
               'skip_ids': report_actual['skip_ids'], 'original_gate_findings': summary_actual['findings'],
               'positive_case_ids_recorded_by_original_report': False,
               'positive_membership_note': 'Original reporter records positive count, failed IDs and skip IDs; no positive node-ID list was emitted or invented. Exact normal54 scope and all source inputs are archived.',
               'tool_pins_after': tools_after, 'additional_input_issues': extra_input_issues,
               'qualified_complete_affected_leg_A_GREEN_only': green,
               'phase_acceptance': False,
               'next': 'STOP for Root disposition; no automatic legB/native/default/merge/deploy or source remedy.'}
dispositionpath = E / 'TERMINAL_DISPOSITION.json'
assert not dispositionpath.exists()
dispositionpath.write_text(json.dumps(disposition, indent=2) + '\n', encoding='utf-8')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip()
assert head == '7debf19cc8a9a60293895317f500e2918d659c9d'
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
actual_text = (f"First ORIGINAL NORMAL complete current affected54 legA TERMINAL exit={actual['exit']}/verdict={actual['verdict']}, outcomes={json.dumps(actual['outcomes'], sort_keys=True)}, "
               f"skips={json.dumps(actual['skips'], sort_keys=True)}, skipIDs={json.dumps(report_actual['skip_ids'], sort_keys=True)}, deselected={actual['deselected']}, seconds={actual['seconds']}; "
               f"source H{H}/T{T}/2513, CLEAN/all2513 publicRAW+Git metadata before-after exact and matching originalPG54. "
               f"ROOT {sha(actualpath.read_bytes())}, receipt {artifacts['receipt.json']['sha256']}, raw {artifacts['pytest-A.log']['sha256']}, disposition {sha(dispositionpath.read_bytes())}. "
               f"Actual receipt normal scope defaultbase={actual['scope']['base']}, delta=false, required exact54 from currentPG a27ba76c; no diagnostic/base/delta/scope override. "
               f"Original gate findings={len(summary_actual['findings'])}: one nonzero-step finding plus {len(actual['failures'])} actual failed IDs, not an extra failed test. Full IDs/fingerprints/tracebacks and skip-ID mapping remain in strict archive; original reporter emits positive count only, no positive node-ID list invented. ")
if green:
    status_text = 'Complete current affected legA qualifies GREEN on these exact inputs; this is first required whole affected task legA, not full task/phase acceptance. No additional tests automatically dispatched.'
else:
    status_text = ('STOP: original failure/refusal/input issue preserved; Root and exact source owner diagnosis required, no automatic source/oracle/product/grant/budget/timeout/harness changes or replay of passing scopes. '
                   'Failed IDs/fingerprints remain in actual archive, not inferred from live markers. ' + json.dumps(extra_input_issues))
historical = (' Distinct earlier new-control qualification remains healthy1/failed4/newpipe/subject2/remaining235232PASS plus repaired3 actualPASS289e; no uninterrupted243GREEN or freshwhole250 claim. '
              'All original4F2P/cdfed/88fca/remaining2353FAIL232PASS and interrupted243 INFRA3/137/strictsummaryABSENT/receipt2a4a retained, no relabel. '
              'Source33 Coretest3a59/Native46118/MF86e3/policycd702 and integratedsource7fd4+71fa+2cbc+e0e2, originalPG/current metadata/input qualification e0f34bc8 reused; no production changes by checkowner. '
              'Effective6/7locks/321manifest and answers2b73 qualifiedd4cce scope remain as disposition pins; real-account sign-ins/Kimi/captures/canaries/L0L1 probes BLOCKED until P7/P8 acceptance. '
              'Native ARM/default/cohort, portal paired HTTP/TLS/SSE/custody, VERSION/history/release/finaltrain/verifiedmerge/deploy/full6 remain OPEN regardless this leg result. '
              'Parent PortalW/HTTP source work separate, no borrowed gate/native/role acceptance. PR193 OPEN/DRAFT/noautoMerge. '
              'Latest originalsync85499 terminalLOCK_HELD/no break/cache-memorymirrorUNCONFIRMED; existing shared memory update remains Parent-managed. '
              'Delegated p6_gate_orchestrator owns CurrentW Git/index/HF docs-result until explicit clean release to Root; sourceauthors HOLD, no main/source/router/production actions.')
state = actual_text + status_text + historical
prefix = '- تأهل المصدر الحالي ومدخلاته بعد نجاح الحالات الثلاث المصححة'
assert sum(line.startswith(prefix) for line in (W / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()) == 1
summary = ('- نجح النطاق المتأثر الحالي كاملًا في الجزءA بالأداة الأصلية، مع ثبات المصدر وحفظ عدد الاختبارات الفعلي في الإيصال. هذا قبول لذلك الجزء فقط؛ الراوتر والتشغيل الافتراضي والبوابة والإصدار والقبول الكامل للمرحلة٦ باقية.' if green else
           '- حُفظت النتيجة غير الناجحة للنطاق المتأثر الكامل في الجزءA مع السجلات وهوية المصدر. توقف التنفيذ لتشخيص المالك؛ لا تغيير تلقائي للمصدر أو الحدود، والقبول الكامل للمرحلة٦ ما زال مفتوحًا.')
event = {'expected_head': head, 'evidence_leaf': 'current-formal54-result-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / STARTUP AUTHORS: CURRENTSTARTUP ' + state,
         'row': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF / win-naji; codex/p6-current-status-startup | ' + state + ' [Draft PR193](https://github.com/prositesa/crypto/pull/193). |',
         'summary_prefix': prefix, 'summary': summary,
         'commit_message': 'docs: preserve original complete current54 legA result and remaining Phase6 acceptance',
         'scope': 'ACTUAL_ORIGINAL_NORMAL_AFFECTED54_LEG_A_ONLY_NO_PHASE_ACCEPTANCE'}
eventpath = R / '_wf/codex-01a187fc/startup_current_formal54_terminal_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(eventpath), 'event_sha256': sha(eventpath.read_bytes()), 'actual_result_sha256': sha(actualpath.read_bytes()),
                  'disposition_sha256': sha(dispositionpath.read_bytes()), 'exit': actual['exit'], 'outcomes': actual['outcomes'],
                  'qualified_whole_affected_leg_A_only': green, 'additional_input_issues': extra_input_issues}))
