from pathlib import Path
import hashlib
import json
import subprocess

C = Path(__file__).parent
O = C / 'b-legs-preparation-v1/actual-b-full7-b-v1'
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
result_path = O / 'x86B/RESULT.json'
result = json.loads(result_path.read_text(encoding='utf-8'))
assert result['exit'] == 0 and result['primary_error'] is None and result['qualified'] is False
assert len(result['finalization_errors']) == 1 and 'archive' in result['finalization_errors'][0]
assert 'WinError 206' in result['finalization_errors'][0]['archive']['message']
failure_pin = hashlib.sha256(result_path.read_bytes()).hexdigest()
(C / 'B_ARCHIVE_FAILURE_POINTER.json').write_text(json.dumps({'path': str(result_path), 'sha256': failure_pin,
    'raw_exit': 0, 'scope_and_source_checks_passed': True, 'repair_scope': 'Copy and authenticate preserved original artifacts into a new short owned cache destination after all jobs drain; retain original failure and do not rerun tests.'}, indent=2)+'\n', encoding='utf-8')
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-b-archive-failure.md').write_bytes(raw)
text = raw.decode('utf-8')
old = 'PR206 CURRENT B DISPATCH RUNNING / ROOT A-REUSE QUALIFIED.'
assert text.count(old) == 1
text = text.replace(old, 'PR206 CURRENT X86 B RAW GREEN / ARCHIVE PATH FAILURE; NATIVE B RUNNING.', 1)
lines = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT X86 B RAW GREEN / ARCHIVE PATH FAILURE;' in line]
assert len(lines) == 1
addition = (' x86B is now rawGREEN1982PASS+exact approvedskip/exit0/receipt33e4f9e0; source, '
            'current26e ref and scope checks passed. Its original f4 RESULT ' + failure_pin + ' remains '
            'UNQUALIFIED solely because the nested archive destination exceeded Windows MAX_PATH '
            '(WinError206 at original/run-0001). Original artifacts remain in the short frozen worktree. '
            'This is an owned orchestration path failure, not product RED. NativeB PID411588 continues '
            'and drains under the unchanged controller. NEXT preserve both terminal states, review '
            'and run a strict new short-path archive repair without rewriting old results or rerunning '
            'passed tests; source/cleanup/final acceptance remains pending.')
text = text.replace(lines[0], lines[0] + addition, 1)
rows = [line for line in text.splitlines() if line.startswith('| P56 standalone router target selector |')]
assert len(rows) == 1
text = text.replace(rows[0], rows[0].replace('Actualx86B389024+test3B411588 RUNNING, max1each; terminalspending.',
    'x86B rawGREEN1982+approvedskip but f4archive Win206 UNQUALIFIED; native test3B411588 RUNNING. Preserve/drain then reviewed short-path archive repair; no testreplay.'), 1)
old_summary = '- يعمل اختبارا B فعلياً على Docker وtest3 بعد تأهيل الفحص الافتراضي ومدخلاته واعتماد نتائج A للنسخة الحالية. بقيت نتائج B والتحقق النهائي والدمج المحقق؛ إخفاق سير العمل القديم محفوظ والمرحلتان٥ و٦ مفتوحتان.'
new_summary = '- نجح Docker B خاماً، لكن مسار أرشيفه تجاوز حد Windows؛ النتيجة والإخفاق محفوظان ويُجهز إصلاح حفظ الأدلة بمسار أقصر دون إعادة الاختبار. راوتر B يعمل؛ بقي التنظيف والتحقق النهائي والدمج، والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Preserve successful PR206 x86 B test and archive path failure')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())
