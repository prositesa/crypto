"""Preserve the measured complete Portal64 legA result and remaining acceptance."""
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
E = Q / 'portal-normal64-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
preflightpath = E / 'PREFLIGHT.json'
pf = json.loads(preflightpath.read_bytes())
N = E / pf['label']
actualpath = N / 'ROOT_ACTUAL_RESULT.json'
actual = json.loads(actualpath.read_bytes())
assert actual['head'] == pf['head'] and actual['tree'] == pf['tree']
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
assert isinstance(actual['scope'], dict) and actual['scope']['delta'] is False
assert actual['scope']['required'] == pf['actual_affected_paths'] and len(actual['scope']['required']) == 64
assert actual['scope']['base'] == pf['current_default_merge_base']
assert set(pf['current54_coverage_exact']) <= set(actual['scope']['required'])
artifacts = actual['actual_artifacts']
receiptpath = N / 'actual-results/receipt.json'
assert sha(receiptpath.read_bytes()) == artifacts['receipt.json']['sha256']
receipt = json.loads(receiptpath.read_bytes())
assert receipt['scope'] == actual['scope'] and receipt['exit'] == actual['exit']
assert receipt['command'][0:4] == ['scripts/linux_gate.py', 'pytest', '--leg', 'A']
assert receipt['command'][receipt['command'].index('--') + 1:] == pf['actual_affected_paths']
assert not any(value == '--diagnostic' or value.startswith('--delta-base') for value in receipt['command'])
summarypath = N / 'actual-results/summary.json'
assert sha(summarypath.read_bytes()) == artifacts['summary.json']['sha256']
summary = json.loads(summarypath.read_bytes())
report = summary['steps']['pytest-A']['report']
assert report['failures'] == actual['failures'] and report['outcomes'] == actual['outcomes']
assert report['skips'] == actual['skips']
P = Q / 'fixture4-pregate-v1'
assert sha((P / 'RESULT.json').read_bytes()) == pf['pregate_sha256']
assert sha((P / 'AFTER.json').read_bytes()) == pf['pregate_after_sha256']
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
assert before == after == json.loads((P / 'AFTER.json').read_bytes())
assert before['git_metadata_count'] == before['physical_included_count'] == 2539
assert 'deploy/router/bootstrap.toml' not in before['files']
pins = pf['source45_qualified_pins']
assert len(pins) == 45 and all(after['files'][name]['sha256'] == pin and sha((W / name).read_bytes()) == pin for name, pin in pins.items())
effective_after = {name: sha(((R if name.startswith('.cache/') else W) / name).read_bytes()) for name in pf['effective6_pins']}
tools_after = {name: sha((R / name).read_bytes()) for name in pf['tool_pins']}
issues = []
if effective_after != pf['effective6_pins']:
    issues.append('Effective6 drifted after dispatch; retain actual result and hold further qualification.')
if tools_after != pf['tool_pins']:
    issues.append('Tool bytes drifted after dispatch; retain actual result and hold further qualification.')
green = actual['exit'] == 0 and actual['verdict'] == 'GREEN' and not actual['failures'] and not actual['skips'] and actual['deselected'] == 0 and not issues
disposition = {'head': pf['head'], 'tree': pf['tree'], 'count': 2539, 'actual_result_sha256': sha(actualpath.read_bytes()),
               'scope': actual['scope'], 'exit': actual['exit'], 'verdict': actual['verdict'], 'identity': actual['identity'],
               'outcomes': actual['outcomes'], 'failures': actual['failures'], 'skips': actual['skips'], 'skip_ids': report['skip_ids'],
               'deselected': actual['deselected'], 'seconds': actual['seconds'], 'original_gate_findings': summary['findings'],
               'source45_after': pins, 'effective6_after': effective_after, 'tool_pins_after': tools_after, 'input_issues': issues,
               'qualified_complete_Portal_affected64_leg_A_only': green,
               'original_current_normal54': 'Original8fb ce905 RED23FAIL11764PASS retained; not relabeled by this different composed-source Portal64 result.',
               'positive_case_ids_emitted_by_original_report': False,
               'positive_case_identity_note': 'Original reporter records count, failed IDs, skip IDs and exact full scope; no positive node-ID list invented.',
               'phase_acceptance': False, 'next': ('Root explicitly authorized first original legB on the SAME frozen source after this A result is recorded and fresh inputs/default scope qualify; no A replay or other scope.' if green else 'STOP for Root and exact owner disposition; no dependent B or other tests.')}
dp = E / 'TERMINAL_DISPOSITION.json'
assert not dp.exists()
dp.write_text(json.dumps(disposition, indent=2) + '\n', encoding='utf-8')
dispatch = json.loads((E / 'dispatch-commit-v1/RESULT.json').read_bytes())
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip()
assert head == dispatch['head'] and dispatch['remote_verified']
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
status = ('The first complete affected Portal legA qualifies GREEN on these exact composed inputs only; Root explicitly released first original legB on this SAME freeze after A record and fresh preflight. LegB/fulltask/native/default/phase acceptance remain OPEN until their actual required results.' if green else
          'STOP actual failure/refusal/input issue preserved; notifyRoot+exactowner for diagnosis from actualfailedIDs/tracebacks. No automatic source/oracle/product/grant/budget/timeout changes or replay.')
state = (f"FIRST ORIGINAL NORMAL completeactual64 legA TERMINAL exit={actual['exit']}/verdict={actual['verdict']}/outcomes={json.dumps(actual['outcomes'], sort_keys=True)}, "
         f"skips={json.dumps(actual['skips'], sort_keys=True)}/skipIDs={json.dumps(report['skip_ids'], sort_keys=True)}/deselected={actual['deselected']}/seconds={actual['seconds']}. "
         f"SourceH{pf['head']}/T{pf['tree']}/2539 CLEAN/all2539publicRAW+metadata beforeafter exactly matching newPG{pf['pregate_sha256']}; "
         f"ROOT{sha(actualpath.read_bytes())}/receipt{artifacts['receipt.json']['sha256']}/raw{artifacts['pytest-A.log']['sha256']}/disposition{sha(dp.read_bytes())}. "
         f"Actualnormalreceipt defaultbase{actual['scope']['base']}/deltafalse/requiredexact64 and allCurrent54paths covered; no diagnostic/base/delta/scopeoverride, originalgatefindings={len(summary['findings'])}. "
         f"Source45=Portal9+Current37 withsoleexistingreviewedPortalbrain6613 vsCurrent7b8; allother36/currentfixture4/package/init/grant/config/MF86e3/all321/7locks/effective6 held, inputissues={json.dumps(issues)}. "
         + status + " OriginalCurrentNORMAL54on8fb/T112b remainsRED23FAIL11764PASS/CLEANce905/raw452861c9/receipt8c6e23, no historicalwhole54relabeled. "
         "Exactrepaired23DIAGNOSTIC2049/CLEAN upstream8e57 and priorPortalhealthy1d38c/old74RED73P1F95c6/repairedcap1a0ba preserved; previous75distinctacrossreceipts notfreshwhole75. "
         "This first requiredwholePortalA followednewsource/importgrant/input qualification; collection/passcounts measured by originaltool, originalreport omitspositiveIDlist and none invented. "
         "Approvednormal64adapter8e448 solelengthguardinverse383826/proof74c389/original3da845/capture/cleanup/canonicalc48archive unchanged. ExistingSOURCE_C0634590+cap08c157+fixture4f3c6/ordinaryjoin/PG preserved; static/preparationrefusals and all earlierfailures/interruptions retained. "
         "NEXT STOP for actualfailureowner disposition ifRED; ifGREEN recordthisA first, then qualifyinputs/defaultscope and run the explicitlyauthorized first originalB on SAMEfreeze/actual64, withoutA replay/source/timeout/scope changes. No other automatic tests/merge/deploy. "
         "DelegatedGate exclusivePortalGit/index/HF docsresult lease untilcleanrelease; source9HOLD/noCurrentW edits. ParentHTTPsafeoperandrepaircb27/7320 separateW, no borrowed gatecredit. "
         "ActualUID1001/1002/cohort/defaultTLS/SSE/otherB11reads+writes/Arabicassets/VERSION/history/fullbothlegs/finaltrain/integratedacceptance/verifiedmerge/release/deploy/full6 OPEN regardlessthisleg. "
         "Answers2b73/d4cce realprovider signins/Kimirenewal/captures/canaries/probes BLOCKEDuntilP7P8acceptance. Latestoriginalsync7331LOCK_HELD/e03c/cachememorymirrorUNCONFIRMED/no break. PR194OPEN/DRAFT/noautoMerge. No source/main/router/LIVE/paid/productionactions.")
event = {'expected_head': head, 'evidence_leaf': 'terminal-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / PORTAL OWNERS: PORTALCOREIPC ' + state,
         'row': '| P6 private portal Core IPC consumer | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator PortalGitHF / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | ' + state + ' |',
         'summary_prefix': '- نجح فحص نسخة البوابة المجمعة وثبتت مدخلاتها',
         'summary': ('- نجح أول فحص كامل لنطاق البوابة المتأثر في الجزءA مع ثبات المصدر وحفظ العدد الفعلي في الإيصال. التالي الجزءB المصرح به على النسخة نفسها بعد فحص مدخلاته؛ الراوتر والتشغيل الافتراضي والإصدار والقبول الكامل للمرحلة٦ باقية.' if green else
                     '- حُفظت النتيجة غير الناجحة لأول فحص كامل لنطاق البوابة المتأثر مع السجلات وهوية المصدر. توقف التشغيل لتشخيص المالك؛ لا إصلاح أو إعادة تلقائية، والقبول الكامل للمرحلة٦ مفتوح.'),
         'commit_message': 'docs: preserve first original complete Portal64 legA result and acceptance debt',
         'scope': 'ACTUAL_ORIGINAL_NORMAL_PORTAL_AFFECTED64_LEG_A_ONLY_NO_PHASE_ACCEPTANCE'}
eventpath = R / '_wf/codex-01a187fc/portal_normal64_terminal_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(eventpath), 'event_sha256': sha(eventpath.read_bytes()), 'actual_result_sha256': sha(actualpath.read_bytes()),
                  'disposition_sha256': sha(dp.read_bytes()), 'outcomes': actual['outcomes'], 'qualified_complete_Portal_A_only': green, 'input_issues': issues}))
