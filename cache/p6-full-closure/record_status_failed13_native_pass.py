from pathlib import Path
import subprocess

WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
assert not subprocess.check_output(['git', 'status', '--porcelain', 'docs/HANDOFF.md'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 R12 Core STATUS CURRENT'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT first frozenfailed13 ONLY -> fullmanifest/prior13 bridge -> sameintegratedreview. First26 remainsRED/notfresh26 or39.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'FIRSTfailed13-only actualnative PASS on d435e165/2029/ZIP60980ad1 result471a5aae/raw2c67e99f, noother/skip/deselect/sourceZIPimageheld. ROOTfullmanifest/inputbridgeb0569c9c: onlytest_runtime+HANDOFF delta, completed authorASTproof0b4ae reused against actual c62a->27a source bytes/allother2027 held; original13PASS inotherfiles retained byheldimports/defaults/top-level behavior, zerooverlap/fresh13 only. Root redundant walker index-assumption stop preserved, then reused completedproof/no native replay. NEXT sameintegrated exactpath/input/native13+prior13 review p7ACTIVE; first26 remainsRED/notfresh26 or39. Nonselected cycle/pool transitive scope stillunqualified.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT frozen failed13 ONLY + prior13 actualbridge/integratedreview. SourceAST48366 bounded, actuallayout16b76 OPEN untilnativeproof.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Freshfailed13 actualPASS471a/2c67 on d435/2029/ZIP6098, exactprior13inputbridgeb056 (zerooverlap/notfresh26 or39). SourceAST48366 bounded, actuallayout16b76 awaiting sameintegrated closure afterthisnativeproof; transitiveotherchecks/phaseOPEN.')
prefix = '- 2026-10-30 (ROOT الحالي'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = '- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): SI5 مندمجة؛ المتبقي من الخامسة للسادسة استكمال وربط الميثاق والأذونات SI7 والتصدير المؤكد وتسلسل قاعدة البيانات SI9. نجحت الحالات13بعد فصل مجلد سجل الاختبار، مع حفظ الجولة الأصلية13نجاحًا/13فشلًا ودليل ثبات مدخلات13الناجحة السابقة؛ ليست جولة26جديدة. المراجعة المتكاملة للإصلاح ومدخلاته جارية. السادسة مفتوحة؛ ربط التشغيل والبوابات وتقسيم SIZE والإصدار والنشر وقبول الراوتر متبقية.'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): record native journal fixture repair and retained inputs'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
