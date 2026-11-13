"""Preserve the actual bounded failed23 result, without upgrading the RED whole54."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-startup-formal54-v1/failed23-diagnostic-actual-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
bound = json.loads((E / 'BINDING.json').read_bytes())
N = E / bound['label']
actualpath = N / 'ROOT_ACTUAL_RESULT.json'
actual = json.loads(actualpath.read_bytes())
assert actual['head'] == bound['head'] and actual['tree'] == bound['tree']
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
assert actual['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING' and actual['label'] == bound['label']
artifacts = actual['actual_artifacts']
receiptpath = N / 'actual-results/receipt.json'
assert sha(receiptpath.read_bytes()) == artifacts['receipt.json']['sha256']
receipt = json.loads(receiptpath.read_bytes())
assert receipt['scope'] == actual['scope'] and receipt['exit'] == actual['exit']
assert receipt['command'][0:4] == ['scripts/linux_gate.py', 'pytest', '--leg', 'A']
assert receipt['command'][receipt['command'].index('--') + 1:] == bound['selectors']
summarypath = N / 'actual-results/summary.json'
assert sha(summarypath.read_bytes()) == artifacts['summary.json']['sha256']
report = json.loads(summarypath.read_bytes())['steps']['pytest-A']['report']
assert report['failures'] == actual['failures'] and report['outcomes'] == actual['outcomes']
P = B / 'root-startup-formal54-v1/failed23-fixture-pregate-v1'
assert sha((P / 'RESULT.json').read_bytes()) == bound['pregate_result_sha256']
assert sha((P / 'AFTER.json').read_bytes()) == bound['pregate_after_sha256']
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
assert before == after == json.loads((P / 'AFTER.json').read_bytes())
assert before['git_metadata_count'] == before['physical_included_count'] == 2513
assert 'deploy/router/bootstrap.toml' not in before['files']
pins = bound['source37_pins']
assert len(pins) == 37 and all(after['files'][name]['sha256'] == pin and sha((W / name).read_bytes()) == pin for name, pin in pins.items())
effective_after = {name: sha(((R if name.startswith('.cache/') else W) / name).read_bytes()) for name in bound['effective6_pins']}
input_issues = [] if effective_after == bound['effective6_pins'] else ['Effective6 drifted after dispatch; hold further qualification.']
assert sha((R / bound['wrapper_relative']).read_bytes()) == bound['wrapper_sha256']
failed_ids = [row['id'] for row in actual['failures']]
selected = bound['selected_actual_case_ids']
assert len(selected) == len(set(selected)) == 23
assert set(failed_ids) <= set(selected) and len(failed_ids) == len(set(failed_ids))
green = actual['exit'] == 0 and actual['verdict'] == 'GREEN' and actual['outcomes'] == {'passed': 23} and not actual['failures'] and not actual['skips'] and actual['deselected'] == 0 and not input_issues
membership = {'method': 'Frozen literal AST expansion of exact15selectors. Original reporter emits positive count, failures and skip IDs, not positive node-ID list.',
              'selected23': selected, 'excluded_prior_pass3': bound['excluded_prior_pass3'],
              'actual_outcomes': actual['outcomes'], 'actual_failed_ids': failed_ids, 'actual_skip_ids': report['skip_ids'],
              'all_selected_cases_passed_by_complete_count_and_no_failure_skip_deselection': green,
              'positive_ids_emitted_by_original_report': False,
              'qualified_whole54': False}
membership_path = E / 'SOURCE_BOUND_SELECTED23_MEMBERSHIP.json'
assert not membership_path.exists()
membership_path.write_text(json.dumps(membership, indent=2) + '\n', encoding='utf-8')
disposition = {'head': bound['head'], 'tree': bound['tree'], 'source_count': 2513,
               'actual_result_sha256': sha(actualpath.read_bytes()), 'scope': actual['scope'],
               'exit': actual['exit'], 'verdict': actual['verdict'], 'outcomes': actual['outcomes'],
               'failures': actual['failures'], 'skips': actual['skips'], 'skip_ids': report['skip_ids'],
               'deselected': actual['deselected'], 'seconds': actual['seconds'], 'identity': actual['identity'],
               'source37_pins_after': pins, 'effective6_after': effective_after, 'input_issues': input_issues,
               'qualified_failed23_diagnostic_only': green, 'original_normal54': 'RED23FAIL11764PASS ce905 preserved; diagnostic does not upgrade it',
               'phase_acceptance': False, 'next': 'STOP for Root and exact owner disposition/shared-input qualification. No automatic tests, normal64, full54 replay, native, default, merge or deploy.'}
dp = E / 'TERMINAL_DISPOSITION.json'
assert not dp.exists()
dp.write_text(json.dumps(disposition, indent=2) + '\n', encoding='utf-8')
commit_result = B / 'root-homes-pin-repair-v1/current-failed23-dispatch-commit-v1/RESULT.json'
dispatch = json.loads(commit_result.read_bytes())
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip()
assert head == dispatch['head'] and dispatch['remote_verified']
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
status = ('All23 exact formerly failed cases PASS/CLEAN on this source only; prior3 and11764 not replayed. Root shared-input/caller-delta qualification and furthergate disposition still required.' if green else
          'STOP actual non-GREEN/identity/input issue; notify Root and exact source owner, retain actualfailedIDs/tracebacks and passingcount. No automatic source/oracle/product/timeout/grant changes or replay.')
state = (f"Former exactfailed23 DIAGNOSTIC TERMINAL exit={actual['exit']}/verdict={actual['verdict']}/outcomes={json.dumps(actual['outcomes'], sort_keys=True)}, "
         f"skips={json.dumps(actual['skips'], sort_keys=True)}/skipIDs={json.dumps(report['skip_ids'], sort_keys=True)}/deselected={actual['deselected']}/seconds={actual['seconds']}. "
         f"SourceH{bound['head']}/T{bound['tree']}/2513 CLEAN/all2513publicRAW+metadata beforeafter exactly currentPG{bound['pregate_result_sha256']}; source37/MF86e3/effective6 held, inputissues={json.dumps(input_issues)}. "
         f"ROOT{sha(actualpath.read_bytes())}/receipt{artifacts['receipt.json']['sha256']}/raw{artifacts['pytest-A.log']['sha256']}/disposition{sha(dp.read_bytes())}/selectedmembership{sha(membership_path.read_bytes())}. "
         "Exact15strings expanded11fn26nativecases minusPackTrue/ctorReader/Publisher3PASS=23actualce905failedIDs; no oldpassing3/11764 replay, no inventedpositiveIDlist. "
         "Approvedfinitewrapper70355/original4ce1byteinverse2aa3/riskguard/original3da845/diagnosticflags/capture/cleanup/da27archive held; CP715d/static4PASScd94/proof21fa/RootSOURCE_C0f3c6 reused. "
         + status + " OriginalNORMAL54 on8fb/T112b staysRED23FAIL11764PASS/CLEAN2683.5s ROOTce905/raw452861c9/receipt8c6e23; this focusedresult is not whole54GREEN/fulltask/fullphaseacceptance. "
         "OriginalRuffimportsort/sourceproof-helper safe refusals/old4F2P/cdfed/88fca/remaining2353FAIL232PASS/interrupted243INFRA3/137/strictsummaryABSENT and allscopedresults remain preserved. "
         "No production/policy/sharedfixture/RootABI/UID/grant/budget/deadline/productoraclerelaxation; onlyfourcallerfixtureinputs changed. ParentPortalW/HTTP5 separate. "
         "NEXT Root actualfailedowner disposition ifRED, or qualifiedtest4 callerinputbridge/ordinaryPortaljoin/newPG ifPASS; normal64 staysHOLD absentRootrelease. "
         "Native/default/cohort/VERSION/history/fullwholegates/HTTPS/SSE/fullB11UI/writes/readers/finaltrain/IRacceptance/verifiedmerge/release/deploy/full6 OPEN. "
         "Answers2b73 qualifiedd4cce: realprovider signins/Kimirenewal/canaries/captures/probes BLOCKEDuntilP7P8acceptance. Latestoriginalsync7331LOCK_HELD/e03c/no break/cachememorymirrorUNCONFIRMED. "
         "Delegated Gate CurrentGit/index/HF docsresult lease untilexplicitcleanrelease; sourceauthorsHOLD, PR193 OPEN/DRAFT/noautoMerge. No source/main/router/LIVE/paid/productionaction.")
event = {'expected_head': head, 'evidence_leaf': 'current-failed23-result-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / STARTUP OWNERS: CURRENTSTARTUP ' + state,
         'row': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator CurrentWGitHF / win-naji; Draft193 | ' + state + ' |',
         'summary_prefix': '- نجح فحص النسخة الجديدة وثبتت ملفاتها',
         'summary': ('- نجحت الحالات٢٣ التي أخفقت سابقًا بعد استكمال تجهيز ملفات STATUS، مع ثبات المصدر ودون إعادة الحالات الناجحة. هذا نجاح تشخيصي محدود؛ نتيجة النطاق الكامل الأصلية محفوظة، وتأهيل الاعتمادات والبوابة والراوتر والقبول الكامل للمرحلة٦ باقية.' if green else
                     '- حُفظت نتيجة تشخيص الحالات٢٣ الفاشلة سابقًا مع السجلات وهوية المصدر، وتوقف التشغيل لتشخيص المالك. لا إعادة تلقائية لما نجح، ولا قبول للنطاق الكامل أو للمرحلة٦.'),
         'commit_message': 'docs: preserve exact former failed23 diagnostic result without whole-gate upgrade',
         'scope': 'ACTUAL_FAILED23_DIAGNOSTIC_ONLY_ORIGINAL_NORMAL54_RED_RETAINED'}
eventpath = R / '_wf/codex-01a187fc/startup_failed23_terminal_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(eventpath), 'event_sha256': sha(eventpath.read_bytes()),
                  'actual_result_sha256': sha(actualpath.read_bytes()), 'disposition_sha256': sha(dp.read_bytes()),
                  'outcomes': actual['outcomes'], 'diagnostic23_green_only': green, 'input_issues': input_issues}))
