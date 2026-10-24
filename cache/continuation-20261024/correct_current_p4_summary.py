from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/continuation-20261024/p4-current-summary-correction'
assert not out.exists()
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, text=True, encoding='utf-8').strip()
assert git('rev-parse', 'HEAD') == '96c5b085d1f8887f0b761e36dbd457550969d386'
assert not git('diff', '--cached', '--name-only')
assert not git('diff', '--name-only')
p = root / 'docs/HANDOFF.md'
before = p.read_bytes()
text = before.decode('utf-8')
start = text.index('- 2026-10-24: المتبقي لإغلاق المرحلة4:')
end = text.index('ملخصات المتابعة الأقدم أدناه تاريخية؛', start)
removed = text[start:end]
replacement = ('دليل الإغلاق: [تقرير المرحلة الرابعة](evidence/phase-4/report.md)، '
               '[PR9 المدموج](https://github.com/prositesa/crypto/pull/9). '
               'KR12:84اختبار Linux و14طفرة؛ بوابتا الإغلاق GREEN؛ '
               'نتيجة phase-exit الفعلية passed=true. نتيجة CHECK الحية REJECTED '
               'بسبب البيانات/الزمن محفوظة في التقرير، ولا تمنح تشغيلًا حيًا.\n\n')
after = text[:start] + replacement + text[end:]
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
note = '''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: corrected superseded Arabic summary.
  User quoted the old KR12/risk/final-gates list. GitHub readback confirms PR9 merged=true,
  closed2026-10-24T19:14:34Z, merge bcdf167c247d69bc2fe3efba9015a9eb42b021dc.
  Removed six obsolete current-looking P4 bullets (original bytes retained in Git/cache),
  retained the final CLOSED report and honest REJECTED actual CHECK qualification.
  No production/test/gate edits or repeated verification. Current work remains P5/P6/PR10;
  original PR10/14 gates continue, all4 Docker containers observed active CPU75-100percent.
'''
assert marker in after
after = after.replace(marker, marker + note, 1)
out.mkdir()
(out/'HANDOFF.before.md').write_bytes(before)
(out/'superseded-summary.txt').write_text(removed, encoding='utf-8', newline='\n')
assert p.read_bytes() == before
p.write_text(after, encoding='utf-8', newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'], cwd=root, check=True)
assert git('diff','--cached','--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: replace obsolete phase 4 remaining summary with closure evidence'], cwd=root, check=True)
head = git('rev-parse','HEAD')
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'], cwd=root, check=True)
receipt={'head':head,'before_sha256':hashlib.sha256(before).hexdigest(),'after_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'production_or_test_changes':0,'repeated_tests':0,'PR9_verified_merged':True}
(out/'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(receipt), flush=True)
