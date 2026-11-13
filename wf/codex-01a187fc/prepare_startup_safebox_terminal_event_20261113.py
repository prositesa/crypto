"""Prepare a checked terminal-result HANDOFF event; actual commit is a separate step."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-safebox-fixture1-qualification-v1'
H = '18f2dac9a02eee6bcc06a2bed3a87cc60b1a0d4a'
T = '8b32c13dd6f25333f90b6a126d00be866b260e30'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert len(sys.argv) == 2 and sys.argv[1] in {'newpipe1', 'unconfirmed2'}
mode = sys.argv[1]
label = {'newpipe1': 'DIAG-P6-STARTUP-NEWPIPE1-A', 'unconfirmed2': 'DIAG-P6-STARTUP-UNCONFIRMED2-A'}[mode]
N = E / mode / label
actual_path = N / 'ROOT_ACTUAL_RESULT.json'
actual = json.loads(actual_path.read_bytes())
assert actual['head'] == H and actual['tree'] == T
assert actual['label'] == label and actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert actual['included_RAW_and_all_metadata_before_after_exact']
assert actual['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert actual['machine'] == 'x86_64' and actual['python'] == '3.14.8'
pgpath = E / 'pregate/RESULT.json'
pg = json.loads(pgpath.read_bytes())
assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0
assert pg['included_RAW_and_all_metadata_before_after_exact'] and len(pg['actual_affected_paths']) == 54
sourcepath = B / 'root-homes-pin-repair-v1/safebox-fixture1-source-commit-v1/RESULT.json'
assert sha(sourcepath.read_bytes()) == 'cb67aed6eb8e17c1601eb119ba4467356b58af7f0a29a71f9d8166cae2aef919'
source = json.loads(sourcepath.read_bytes())
assert source['head'] == H and len(source['source_pins']) == 33
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain').strip()
for name, expected in source['source_pins'].items():
    assert name != 'deploy/router/bootstrap.toml' and sha((W / name).read_bytes()) == expected, name
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
assert before == after and before['head'] == H and before['git_metadata_count'] == 2513
for name, expected in source['source_pins'].items():
    assert before['files'][name]['sha256'] == expected, name
artifacts = actual['actual_artifacts']
receipt = artifacts['receipt.json']['sha256']
raw_keys = [key for key in artifacts if key.startswith('pytest-') and key.endswith('.log')]
assert len(raw_keys) == 1, sorted(artifacts)
raw_sha = artifacts[raw_keys[0]]['sha256']
passed = actual['exit'] == 0 and actual['outcomes'] == {'passed': 1 if mode == 'newpipe1' else 2} and actual['skips'] == {} and not actual['failures']
prior = ''
if mode == 'unconfirmed2':
    firstpath = E / 'newpipe1/DIAG-P6-STARTUP-NEWPIPE1-A/ROOT_ACTUAL_RESULT.json'
    first = json.loads(firstpath.read_bytes())
    assert first['head'] == H and first['exit'] == 0 and first['outcomes'] == {'passed': 1}
    assert first['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and first['skips'] == {} and not first['failures']
    prior = f" New pipe sentinel already PASS1/CLEAN on same H18f2, ROOT {sha(firstpath.read_bytes())}; it was not replayed."
scope = 'ACTUAL_SCOPED_DIAGNOSTIC_PASS_ONLY' if passed else 'ACTUAL_SCOPED_DIAGNOSTIC_NONZERO_STOP_OWNER_REQUIRED'
if mode == 'newpipe1' and passed:
    next_text = 'NEXT only the unchanged whole function test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup, native_failure literals open-eof and failed-cleanup (2 cases), through same original845 and same exact PG. This is already Root-authorized; no other scope.'
elif not passed:
    next_text = 'STOP: preserve actual failure and report to Root plus SafeBox source owner; no automatic source, product, timeout or harness edits. Root must dispatch any repair or next scope.'
else:
    next_text = 'STOP at these first3 actual cases (new1 plus old2). Root release is required for any further scope.'
historical = (' Source NativeTest df3aaae2 and only MF FILEhash22e-to-df3/newMF95924278 remain exact; '
              'all321 physical hashes/inverse/deepTOML/kinds/PIN/INVARIANT/order/7locks proof4416ddc2 reused. '
              'Author static1f66/proof57237 and independent source-only reviewcafe84 remain valid; all production and other31 source pins unchanged, Coretest3a11. '
              'Actual repaired Core4 PASS98fd/receipt e498 remains separate, with original4FAIL2PASS9e25 retained; no passed2/healthy6/fixed4 replay. '
              'Original243 remains INTERRUPTED/UNQUALIFIED/INCOMPLETE, INFRA3/attach137, strict summary ABSENT, receipt2a4a, cleanup3854; this diagnostic does not cure or complete it. '
              'New5 literal census250=SB101+Core87+Root62 is not a whole250 runtime result. '
              'No remaining237/235, formal54, native ARM, cohort/default, portal, VERSION, final train, verified merge/deploy or full Phase6 acceptance. '
              'Draft PR193 OPEN/DRAFT/no auto-merge. Sync/status99892 LOCK_HELD, cache mirror UNCONFIRMED; no lock break. '
              'Same delegated Root p6_gate_orchestrator owns exclusive CurrentW Git/index/HF; authors HOLD, Root PortalW separate.')
actual_text = (f"{mode} actual exit={actual['exit']}, outcomes={json.dumps(actual['outcomes'], sort_keys=True)}, "
               f"verdict={actual['verdict']}, CLEAN/all2513 source bytes+metadata before/after exact; "
               f"ROOT {sha(actual_path.read_bytes())}, receipt {receipt}, raw {raw_sha}, seconds={actual['seconds']}. "
               f"Original default preGate GREEN54 SHA {sha(pgpath.read_bytes())}, source H{H}/T{T}/2513. "
               f"Scoped DIAGNOSTIC_NOT_QUALIFYING only.")
if mode == 'newpipe1':
    summary_prefix = '- نجحت الحالات الأربع المصححة علىLinux، وحُفظ إصلاح تنظيف تجهيز الخزنة'
    summary = ('- نجح اختبار الأنبوب الجديد وحده علىLinux، وثبتت هوية المصدر قبل التشغيل وبعده؛ التالي حالتا التنظيف المحددتان لكشف الخطأ الأصلي. محاولة٢٤٣ بقيت غير مكتملة، وباقي القبول الكامل للمرحلة٦ مفتوح.' if passed else
               '- سُجلت النتيجة غير الناجحة لاختبار الأنبوب الجديد علىLinux مع حفظ المصدر والسجلات؛ توقف التنفيذ لإحالتها إلى مالك الخزنة. محاولة٢٤٣ غير مكتملة والمرحلة٦ ما زالت مفتوحة.')
else:
    summary_prefix = '- نجح اختبار الأنبوب الجديد وحده علىLinux، وثبتت هوية المصدر'
    summary = ('- نجح اختبار الأنبوب الجديد وحالتا التنظيف المحددتان في تشغيلين منفصلين علىLinux. هذا تحقق محدود فقط؛ محاولة٢٤٣ بقيت غير مكتملة، وباقي نطاق التنفيذ وقبول المرحلة٦ ينتظر تفويضRoot.' if passed else
               '- نجح اختبار الأنبوب الجديد، ثم سُجل فشل في نطاق حالتي التنظيف علىLinux مع حفظ الخطأ الأصلي والسجلات. توقف التنفيذ لمالك الخزنة؛ محاولة٢٤٣ غير مكتملة والمرحلة٦ ما زالت مفتوحة.')
now = f"ANSWER {datetime.now(timezone.utc).isoformat()} TO ROOT / STARTUP AUTHORS: CURRENTSTARTUP {actual_text}{prior} {next_text}{historical}"
row = ('| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF / win-naji; codex/p6-current-status-startup | '
       + actual_text + prior + ' ' + next_text + historical + ' [Draft PR193](https://github.com/prositesa/crypto/pull/193). |')
hf = (W / 'docs/HANDOFF.md').read_text(encoding='utf-8')
assert sum(line.startswith(summary_prefix) for line in hf.splitlines()) == 1
event = {'expected_head': head, 'evidence_leaf': mode + '-actual-result-commit-v1', 'stage_files': [],
         'source_pins': source['source_pins'], 'now': now, 'row': row, 'summary_prefix': summary_prefix,
         'summary': summary, 'commit_message': 'docs: preserve actual ' + mode + ' diagnostic result and remaining Phase6 debt', 'scope': scope}
path = R / '_wf/codex-01a187fc' / ('startup_safebox_' + mode + '_terminal_event_20261113.json')
assert not path.exists()
path.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(path), 'event_sha256': sha(path.read_bytes()), 'actual_sha256': sha(actual_path.read_bytes()), 'pass_only_scoped': passed, 'expected_head': head}))
