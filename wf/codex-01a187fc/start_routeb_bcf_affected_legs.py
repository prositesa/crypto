from pathlib import Path
import concurrent.futures
import datetime
import hashlib
import json
import shutil
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
HEAD = 'bcfdeb5b693ce5e25fe0ed7d8bd30f6b1b6510b3'
F = R / '.claude/worktrees/run-routeb-bcf-current'
label = 'DIAG-SI9B-RETIRE1-BCFDEB5B-ARM-A'
receipt_path = R / '.cache/integration/receipts' / (label + '.json')
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 0
assert receipt['before']['head'] == receipt['after']['head'] == HEAD
run = F / '.cache/linux-gate' / label / 'run-0001'
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
assert summary['complete'] and summary['router']['removed']
assert summary['steps']['pytest-A']['report']['outcomes'] == {'passed': 1}
dest = B / 'native-retire1-bcf'
dest.mkdir(exist_ok=True)
files = {}
sources = {name: run / name for name in ('router-pytest-A.log', 'summary.json', 'router-result.json', 'failures.json', 'observed-results.json')}
sources['receipt.json'] = receipt_path
for name, source in sources.items():
    raw = source.read_bytes()
    target = dest / name
    if target.exists():
        assert target.read_bytes() == raw
    else:
        shutil.copyfile(source, target)
    assert target.read_bytes() == raw
    files[name] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
result = {'head': HEAD, 'label': label, 'actual_cases': 1, 'passed': 1, 'failed': 0, 'complete': True, 'remote_run_removed': True, 'source_clean_unchanged': True, 'qualification': 'DIAGNOSTIC_NOT_QUALIFYING', 'files': files, 'old637': '60PASS1FAIL preserved; no fresh61 pass claimed', 'no_original_guard_or_assertion_change': True}
result_path = B / 'ROOT_ROUTE_B_BCF_ACTUAL_FAILED1_RESULT.json'
assert not result_path.exists()
result_path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
result_sha = hashlib.sha256(result_path.read_bytes()).hexdigest()
pg_text = (B / 'ROOT_ROUTE_B_637_PG.stdout.log').read_text(encoding='utf-8')
lines = [line for line in pg_text.splitlines() if line.startswith('PREGATE-AFFECTED ')]
assert lines
paths = json.loads(lines[-1].split(' ', 1)[1])
assert len(paths) == len(set(paths)) == 61
for path in paths:
    assert (F / path).exists(), path
wrapper = R / '_wf/claude-85437152/run_with_receipt.py'
wrapper_sha = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
pgtool = R / '_wf/claude-85437152/pregate.py'
pg_sha = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
assert hashlib.sha256(pgtool.read_bytes()).hexdigest() == pg_sha
FB = R / '.claude/worktrees/run-routeb-bcf-affected-B'
assert not FB.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(FB), HEAD], cwd=R, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
for work in (F, FB):
    assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=work) == b''
    assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=work).decode().strip() == HEAD
jobs = [('A', F, 'PRE-SI9B-BCFDEB5B-A'), ('B', FB, 'PRE-SI9B-BCFDEB5B-B')]
for _, _, name in jobs:
    assert not (R / '.cache/integration/receipts' / (name + '.json')).exists()
start = {'head': HEAD, 'paths': paths, 'path_count': 61, 'jobs': [{'leg': leg, 'worktree': str(work), 'label': name} for leg, work, name in jobs], 'wrapper_sha256': wrapper_sha, 'pregate_sha256': pg_sha, 'scope': 'Current source helper behavior changed39nodes vsfb91. One required affected qualification each A/B with canonical normal wrapper: each computes CURRENT DEFAULT fullaffected PG and REFUSES missing scope before pytest. No arbitrary delta/base/diagnostic or extra standalone PG.', 'native_queue': '.3 released to Recon FIRST_PRIMARY; these two jobs local native x86_64 Docker only, no arm emulation/Root roles/production/user acts.', 'budget': 'Root two Docker slots; other helpers have no Docker jobs.'}
(B / 'ROOT_ROUTE_B_BCF_AFFECTED_LEGS_START.json').write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: ACTUAL {label} GREEN1/CLEAN/complete/aarch64Py3.14.8/sourcebcfheld/runREMOVED; raw+native+summary+failures+observed+receipt byteverifiedcanonical native-retire1-bcf, result{result_sha}. Original strictunique-names failed1 nowPASS, everyguard/assertion held; old63760P1F preserved/no60replay/nofresh61claim. Root.3 RELEASED toRecon FIRST_PRIMARY actualselector/inputqualification. START currentbcf affected61path localx86 A/B on separateOWN clean detachedworktrees via NORMALcanonical845 wrapper; each CURRENTDEFAULT3da9 PG/scope check beforepytest, no delta/baseoverride/noextraPG, twoRootDocker slots only. Actual sourcehelperschanged vsfb91 justifycurrentrequiredqualification, old2377notcurrentacceptance. E11roleU1-IDKITrepair+UIDindepreview continue; no protectedwindow/usercommands/Rootroles/fullphaseacceptance.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
title = 'P6 SI9 init, binding verifier, sbox health, ADV-12 key owners'
indices = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
assert len(indices) == 1
lines[indices[0]] = f'| {title} | Root01a187fc / UID source+KITreview / E11 kit / win-naji | Exactbcf tinyfix source reviewed; actualnativefailed1 PASS/CLEAN/removed, old63760P1F preserved. Current61affected-path x86 A/B qualification RUNNING NORMALcanonicalPG/scope; no currentfullGREENyet. E11KITroleU1-originalIDs/finalrebind+review, actualU0/U1/modes/log/carrier/Rootinit/restart/retire/release OPEN. ProtectedwindowNOTOPEN/no useract. |\n'
text = ''.join(lines)
old_summary = '- ضوابط مصدر الخزنة على الراوتر: ٦٠ نجاحًا وإخفاق واحد في تكرار أسماء تقرير الرفض، مع بقاء رفض الحذف وثبات المصدر والتنظيف. إصلاح التقرير عند UID، وربط هوية حاويات RouterOS الأصلية قبل الأثر عند E11؛ التشغيل الفعلي للخزنة لم يقبل بعد.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, '- ضوابط مصدر الخزنة: نتيجة ٦٠ نجاحًا وإخفاق واحد محفوظة؛ تصحيح تقرير الرفض نجح في إعادة الحالة الفاشلة وحدها على الراوتر. الحزمة الحالية تحت فحص الأجزاء المتأثرة على جزأي Linux؛ وربط هوية حاويات RouterOS الأصلية قبل الأثر عند E11. التشغيل الفعلي للخزنة والقبول الكامل باقيان.', 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record retirement fix native pass and start current affected Linux legs'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)

def run_one(job: tuple[str, Path, str]) -> dict[str, object]:
    leg, work, name = job
    done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(wrapper), str(work), name, 'pytest', '--leg', leg, '--label', name, '--', *paths], cwd=R, capture_output=True, text=True, encoding='utf-8')
    (B / (name + '.OUTER.stdout.log')).write_text(done.stdout, encoding='utf-8', newline='\n')
    (B / (name + '.OUTER.stderr.log')).write_text(done.stderr, encoding='utf-8', newline='\n')
    one = {'leg': leg, 'head': HEAD, 'label': name, 'exit': done.returncode, 'stdout_sha256': hashlib.sha256(done.stdout.encode('utf-8')).hexdigest(), 'stderr_sha256': hashlib.sha256(done.stderr.encode('utf-8')).hexdigest()}
    (B / (name + '.OUTER.RESULT.json')).write_text(json.dumps(one, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(one), flush=True)
    print(done.stdout[-1500:] + done.stderr[-1000:], flush=True)
    return one

with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(run_one, jobs))
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
assert hashlib.sha256(pgtool.read_bytes()).hexdigest() == pg_sha
(B / 'ROOT_ROUTE_B_BCF_AFFECTED_LEGS_OUTER.RESULT.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8', newline='\n')
raise SystemExit(0 if all(one['exit'] == 0 for one in results) else 1)
