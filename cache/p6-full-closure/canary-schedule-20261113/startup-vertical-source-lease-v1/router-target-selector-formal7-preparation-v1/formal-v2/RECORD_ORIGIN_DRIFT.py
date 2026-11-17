from pathlib import Path
import datetime
import json
import re
import subprocess

P = Path(__file__).parent
D = P / 'source-cut-v1'
R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/c85-targets-standalone'
def git(*args):
    return subprocess.check_output(['git', '-C', str(R), *args]).decode().strip()
current = git('rev-parse', 'HEAD', 'refs/remotes/origin/main').splitlines()
base = git('merge-base', current[1], 'ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3')
assert current == ['c1870cc3b6a8b1e290a5520550bd27fa74c1ea03', '4da83b1f7c861010c6b55ee8cb8e6ee65d3d9ec4']
assert base == current[0]
evidence = D / 'ORIGIN_DRIFT_OBSERVED.json'
assert not evidence.exists()
evidence.write_text(json.dumps({'at': datetime.datetime.now(datetime.UTC).isoformat(),
    'status': 'ORIGIN_DRIFT_DURING_STARTED_FORMAL_LEGS', 'canonical_head': current[0],
    'expected_origin': current[0], 'actual_origin': current[1], 'actual_merge_base': base,
    'source_head': 'ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3',
    'started': {'x86A': 139396, 'armA': 410756}, 'action': 'Preserve and drain original started jobs; strict unchanged controller refuses later admission on failed ref qualification.',
    'no_ref_restore_or_gate_mutation': True}, indent=2)+'\n', encoding='utf-8')
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(D / 'HANDOFF.before-origin-drift.md').write_bytes(raw)
text = raw.decode('utf-8')
old = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT FORMAL LEGS STARTED.' in line]
assert len(old) == 1
entry = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT FORMAL LEGS RUNNING WITH ORIGIN DRIFT. '
    'Original x86A PID139396 and native test2A PID410756 started on frozen ba89/1b1bd8c7/2487 '
    'under reviewed controller3e1f/release0abc. While both ran, origin/main changed from held '
    'c187 to4da83b1f7c861010c6b55ee8cb8e6ee65d3d9ec4; canonical HEAD and actual merge-base '
    'remain c187. Observation saved in formal-v2/source-cut-v1/ORIGIN_DRIFT_OBSERVED.json; '
    'Root was notified immediately. No refs were restored or gate code changed. Let started '
    'jobs finish and archive/clean up; original strict final refs check may leave them '
    'unqualified and stop unstarted B legs. This is coordination/fence debt, not a product '
    'test failure or whole-phase verdict. Original DEFAULTFULL2ae901fe/raw eec5, AFTER6cf4 '
    '/RootIR99ed154b and reader300563 remain bounded to their recorded c187 inputs. NEXT '
    'preserve actual terminals, identify the origin delta and qualify the exact remaining '
    'work without hiding drift or replaying valid evidence blindly. Source3 unchanged; '
    'owner RootCodex01a1d35d-6f16/p6_formal206_executor/win-naji, .3 reserved P5, global-sync '
    'unsafe, full5/6 OPEN.')
text = text.replace(old[0], entry, 1)
row = ('| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | '
       'Actual x86A/native test2A RUNNING onba89/2487; origin changed c187-to-4da83b during run, '
       'HEAD/base stillc187. Preserve terminals/cleanup; strictref check may refuse qualification '
       'and stopB. No refrestore/testmutation. DefaultPG/AFTER remain recordedc187 bounded. '
       'NEXT identifydrift/qualifyremainingwork, integratedIR/Root-P5 merge. Full5/6 OPEN. |')
text, count = re.subn(r'^\| P56 standalone router target selector \|[^\r\n]*', row, text, flags=re.M)
assert count == 1
old_summary = '- بدأت اختبارات النطاق المتأثر لنسخة٢٠٦ على Linux والراوتر بالمصدر المثبت؛ النتائج النهائية والمراجعة والدمج المحقق ما زالت باقية. الفحص الافتراضي ومدخلاته مؤهلان، والمرحلتان٥ و٦ مفتوحتان.'
new_summary = '- يعمل اختبارا A لنسخة٢٠٦، لكن مرجع GitHub تغيّر أثناء التشغيل. نحفظ النتائج والتنظيف ونتحقق من التعارض قبل احتسابها أو استكمال B؛ الفحص الافتراضي محفوظ بمدخلاته الأصلية، والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Preserve PR206 origin drift observed during active formal legs')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())
