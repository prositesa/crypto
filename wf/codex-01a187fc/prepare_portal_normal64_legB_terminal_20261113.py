"""Record the measured first NORMAL B and its exact A/source relation; no phase claim."""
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
O = E / 'leg-b-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
pfpath = O / 'PREFLIGHT.json'
assert sha(pfpath.read_bytes()) == '7c284639456b247a794098144897eee34dd67e4df5ef608fcad2df9bfe14e81d'
pf = json.loads(pfpath.read_bytes())
N = O / pf['label']
actualpath = N / 'ROOT_ACTUAL_RESULT.json'
actual = json.loads(actualpath.read_bytes())
assert actual['head'] == pf['head'] and actual['tree'] == pf['tree'] and actual['label'] == pf['label']
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
assert isinstance(actual['scope'], dict) and actual['scope']['delta'] is False
assert actual['scope']['required'] == pf['actual_affected_paths'] and len(actual['scope']['required']) == 64
assert actual['scope']['base'] == pf['default_merge_base']
assert set(pf['current54_coverage_exact']) <= set(actual['scope']['required'])
artifacts = actual['actual_artifacts']
receiptpath = N / 'actual-results/receipt.json'
assert sha(receiptpath.read_bytes()) == artifacts['receipt.json']['sha256']
receipt = json.loads(receiptpath.read_bytes())
assert receipt['scope'] == actual['scope'] and receipt['exit'] == actual['exit']
assert receipt['command'][0:4] == ['scripts/linux_gate.py', 'pytest', '--leg', 'B']
assert receipt['command'][receipt['command'].index('--') + 1:] == pf['actual_affected_paths']
assert not any(value == '--diagnostic' or value.startswith('--delta-base') for value in receipt['command'])
summarypath = N / 'actual-results/summary.json'
assert sha(summarypath.read_bytes()) == artifacts['summary.json']['sha256']
summary = json.loads(summarypath.read_bytes())
report = summary['steps']['pytest-B']['report']
assert report['failures'] == actual['failures'] and report['outcomes'] == actual['outcomes'] and report['skips'] == actual['skips']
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
    issues.append('Effective6 drifted after B dispatch; preserve the actual result and hold joint qualification.')
if tools_after != pf['tool_pins']:
    issues.append('Tool bytes drifted after B dispatch; preserve the actual result and hold qualification.')
A = E / 'PRE-P6-PORTAL-CORE64-A'
apath = A / 'ROOT_ACTUAL_RESULT.json'
assert sha(apath.read_bytes()) == pf['source_A_result_sha256'] == '6b5b311a5006e0f12791860a65ddf561fa1d05006a88cdbfa8798ac28f07b791'
ar = json.loads(apath.read_bytes())
assert ar['head'] == actual['head'] and ar['tree'] == actual['tree'] and ar['scope'] == actual['scope']
assert ar['exit'] == 0 and ar['verdict'] == 'GREEN' and ar['identity'] == actual['identity']
assert json.loads((A / 'BEFORE.json').read_bytes()) == json.loads((A / 'AFTER.json').read_bytes()) == before
if sum(actual['outcomes'].values()) != sum(ar['outcomes'].values()):
    issues.append('Measured A/B case counts differ on the same source and exact64 scope; Root must qualify the difference before joint acceptance.')
green = actual['exit'] == 0 and actual['verdict'] == 'GREEN' and not actual['failures'] and not actual['skips'] and actual['deselected'] == 0 and not issues
joint = {'head': actual['head'], 'tree': actual['tree'], 'tracked_count': 2539, 'normal_scope': actual['scope'],
         'A_result_sha256': sha(apath.read_bytes()), 'A_outcomes': ar['outcomes'], 'A_seconds': ar['seconds'],
         'B_result_sha256': sha(actualpath.read_bytes()), 'B_outcomes': actual['outcomes'], 'B_seconds': actual['seconds'],
         'all_A_B_PG_RAW_and_metadata_exact_same_source': True, 'source45_after': pins,
         'effective6_after': effective_after, 'tool_pins_after': tools_after, 'input_issues': issues,
         'both_original_NORMAL_affected64_pytest_legs_GREEN_only': green,
         'not_a_fabricated_combined_gate_receipt': True, 'phase_acceptance': False,
         'remaining': 'Actual native UID/cohort/default/TLS/SSE/other B11/VERSION/full phase gates/integrated acceptance/final train/verified merge/release/deploy remain OPEN.'}
jp = E / 'A_B_SOURCE_BOUND_RESULTS.json'
assert not jp.exists()
jp.write_text(json.dumps(joint, indent=2) + '\n', encoding='utf-8')
disposition = {'head': actual['head'], 'tree': actual['tree'], 'tracked_count': 2539, 'actual_B_result_sha256': sha(actualpath.read_bytes()),
               'exit': actual['exit'], 'verdict': actual['verdict'], 'scope': actual['scope'], 'identity': actual['identity'],
               'outcomes': actual['outcomes'], 'failures': actual['failures'], 'skips': actual['skips'], 'skip_ids': report['skip_ids'],
               'deselected': actual['deselected'], 'seconds': actual['seconds'], 'original_gate_findings': summary['findings'],
               'joint_A_B_result_sha256': sha(jp.read_bytes()), 'input_issues': issues,
               'positive_node_ID_list_emitted_by_original_report': False,
               'positive_note': 'Actual positive count and exact64 scope retained; no unrecorded positive node IDs invented.',
               'phase_acceptance': False, 'next': 'STOP after B record/push and clean release for Root disposition; no automatic source fix, repeat, native/default/merge/deploy.'}
dp = O / 'TERMINAL_DISPOSITION.json'
assert not dp.exists()
dp.write_text(json.dumps(disposition, indent=2) + '\n', encoding='utf-8')
dispatch = json.loads((E / 'legB-dispatch-commit-v1/RESULT.json').read_bytes())
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip()
assert head == dispatch['head'] and dispatch['remote_verified']
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
status = ('Both first original NORMAL affected64 pytest legs qualify GREEN on the same exact composed source; this is bounded A/B scope evidence, not Phase6/full runtime acceptance.' if green else
          'STOP actual B failure/refusal/input issue retained; notify Root and exact owner for actual trace diagnosis. A GREEN remains separate, B is not upgraded and no automatic remedy/replay is allowed.')
state = (f"First original NORMAL complete64 legB TERMINAL exit={actual['exit']}/verdict={actual['verdict']}/outcomes={json.dumps(actual['outcomes'], sort_keys=True)}, "
         f"skips={json.dumps(actual['skips'], sort_keys=True)}/skipIDs={json.dumps(report['skip_ids'], sort_keys=True)}/deselected={actual['deselected']}/seconds={actual['seconds']}. "
         f"SAME source H{actual['head']}/T{actual['tree']}/2539 CLEAN/all2539 RAW+metadata B-before/B-after/A-before/A-after/PG exact; source45/effective6/tools held, issues={json.dumps(issues)}. "
         f"B ROOT{sha(actualpath.read_bytes())}/receipt{artifacts['receipt.json']['sha256']}/raw{artifacts['pytest-B.log']['sha256']}/disposition{sha(dp.read_bytes())}; joint source-bound A/B record{sha(jp.read_bytes())}. "
         f"A previously recorded in HF{pf['source_A_HF_commit']}: actual {json.dumps(ar['outcomes'], sort_keys=True)}/CLEAN/{ar['seconds']}s/ROOT{sha(apath.read_bytes())}; no A replay. "
         f"Both actual normal receipts use same defaultbase{actual['scope']['base']}/deltafalse/requiredexact64 containing current54; approved8e448/original845, no diagnostic/base/delta/scope/timeout changes or fork. "
         + status + " Original Current54 ce905 stays historical RED23FAIL11764PASS; fixed23 diagnostic2049 and Portal healthy1d38c/remaining74RED95c6/cap1a0ba retained separately, not relabeled. "
         "Portal9 sourceC0634590+cap08c157 plus Current37 fixture4C0f3c6/actual23 and sole existing reviewed Portalfactory6613 vsCurrent7b8 qualified; source45/MF86e3/321/7locks/package/init/grant/doc inputs held. "
         "Counts and failed/skip IDs are original measured outputs; no positive node-ID list invented, no synthetic combined linux_gate gate receipt. Static/proof-helper/import-sort refusals and old interrupted243/strictsummaryABSENT remain preserved. "
         "NEXT explicit clean PortalW Git/index/HF release to Root after this same result commit/push. Any actual RED goes to exact owner diagnosis; no additional tests/source repair/repeat/native/default/merge/deploy dispatched. "
         "Actual UID1001/1002/native/cohort/default/TLS/SSE/otherB11 reads+writes/Arabicassets/VERSION/history/full phase gates/integratedacceptance/finaltrain/verifiedmerge/release/deploy/full6 OPEN regardless A/B. Parent HTTP source7 otherW independent, no borrowed acceptance. "
         "Answers2b73/d4cce realprovider signins/Kimirenewal/captures/canaries/probes BLOCKEDuntilP7P8acceptance. Latest sync7331LOCK_HELD/e03c/mirrorUNCONFIRMED/no lock break. PR194 OPEN/DRAFT/noautoMerge. Source9HOLD; no CurrentW/main/source/router/LIVE/paid/production action.")
event = {'expected_head': head, 'evidence_leaf': 'legB-terminal-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / PORTAL OWNERS: PORTALCOREIPC ' + state,
         'row': '| P6 private portal Core IPC consumer | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator PortalGitHF / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | ' + state + ' |',
         'summary_prefix': '- وُثّق نجاح الجزءA وثبتت مدخلات النسخة نفسها',
         'summary': ('- نجح نطاق البوابة المتأثر كاملًا في الجزأينA وB على النسخة نفسها، مع ثبات المصدر وحفظ الإيصالين والعدد الفعلي لكل جزء. التأهيل الأصلي والتشغيل الافتراضي والإصدار والقبول الكامل للمرحلة٦ باقية.' if green else
                     '- حُفظت نتيجة الجزءB غير الناجحة مع بقاء نجاحA منفصلًا، وتوقف التشغيل لتشخيص المالك. لا قبول مشترك للجزأين ولا إعادة تلقائية؛ المرحلة٦ ما زالت مفتوحة.'),
         'commit_message': 'docs: preserve first Portal64 normal legB and same-source A/B evidence',
         'scope': 'ACTUAL_ORIGINAL_NORMAL_PORTAL64_A_B_SOURCE_EVIDENCE_ONLY_NO_PHASE_ACCEPTANCE'}
ep = R / '_wf/codex-01a187fc/portal_normal64_legB_terminal_event_20261113.json'
assert not ep.exists()
ep.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(ep), 'event_sha256': sha(ep.read_bytes()), 'B_result_sha256': sha(actualpath.read_bytes()),
                  'joint_A_B_sha256': sha(jp.read_bytes()), 'B_outcomes': actual['outcomes'],
                  'both_original_affected64_legs_green_only': green, 'input_issues': issues}))
