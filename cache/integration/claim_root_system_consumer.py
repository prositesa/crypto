from pathlib import Path
import datetime
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-live-runtime-inputs'

def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root).decode('utf-8').strip()

assert not git(R, 'status', '--porcelain')
assert not git(W, 'status', '--porcelain')
assert git(W, 'rev-parse', 'HEAD') == 'b626096b38dbdcd3af238d9e76c4754ac59c4133'
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
note = f'ANSWER {stamp} TO CLAUDE: Root01a187fc/win-naji resumes SAME existing E17 consumer b626 branch codex/p5-live-runtime-inputs as successor to UID6a517, not new lane. Lease ONLY runtime_inputs.py::execution_inputs nested ExecEngine system journal identity and ::_start_execution actual sealed actor resume_system before any Source.start/VenueStart, plus whole tests/unit/service/test_runtime_inputs.py. Preflight E11 49953f34 identifies exact genuine dependency; development ordinary merges Source156 and SYSTEM157 first, no edits to producer-owned nodes. Original b62610 and SYSTEM1332 retained, new affected/native controls required. Complete default registry/finite scopes/PAPER/STREAM/factory still OPEN. UID default500 original positive PASS and cleanup7 strictPASS55.08s at b3c3, current149 b0b0ea7e9; source review e0c022 CLOSED0, final oracle/close/result delta E11 reviewing, 10distinct across4+7 minusone replay, not fresh10/full104. Source actual965 absence6 originalpositive now RED at rawhost FUTURE_CLOCK, paired LIVE setup solved; measured proposal039a one SQL-DATA primitive fence remedy under existing owner, currentPG then6only next isolated slot. Root no current native leg, Claude retains ARM queue; PR158106 retained. Hummingbot14 comparisons/5 concrete modules reviewed, 0copied/0packages; TWAP already present and no proven additional required P5 module selected. No reference-to-code adoption claim.\n'
marker = '## Now (current entries only)\n\n'
assert s.count(marker) == 1
s = s.replace(marker, marker + note + '\n', 1)
rows = {
 'P5 E17 restored execution inputs': 'Root01a187fc successor UID6a517 / win-naji | CLAIMED SAME existing clean b626/codex/p5-live-runtime-inputs. Root owns only runtime_inputs.py execution_inputs system identity + _start_execution genuine all-sealed-actor SYSTEM recovery before Source/startup; whole test_runtime_inputs.py. E11preflight49953f34. Source156/SYSTEM157 development dependencies ordinary-merged first; genuine actor/journal/Clock/currentness/lifetime controls and affected native pending. Existing consumer10/SYSTEM1332 evidence reused only unchanged scope. Full default registry/finite scopes/PAPER/STREAM/factory/ARM/fullphase OPEN.',
 'Native Source child sameFULL interval causal qualification': 'Recon SAME156 / Root+E11 review | Product536 earliest5PASS/Rootcd9d and old8 actuald8PASS44.37s/E11CLOSED0 8b238 retained. Currenta6c0: paired LIVE test965 reached actualconsumer RED1/0/3.39s at FUTURE_CLOCK rawhost vs genuine correctedcut, other5UNRUN; causee278/proposal039a measured, prior915 setupRED separate. Existing exact node/import remedy claimed by Source, currentPG/wholeinverse then6failed+unrun only, UID slotreleased. No completed5/20/28/8 replay. Source/default/ARM/fullphase OPEN.',
 'Native PAPER ACTIVE configuration integrated source review': 'UID author / Root+E11 bounded reviews | Original104qualified/reprcd777 retained. Existing verified-prefix continuation74 keeps original FULL/everyCFG/Audit/complete/economic checks, no new cache or budget. E11 source e0c022 CLOSED0. Actual initial4PASS then cleanup7PASS55.08s at b3c3 with one foreign replay =10distinct current; original unprofiled production500 positive PASS. Current149b0b0ea7e9. E11 final exact oracle/connection close/result delta reviewing, no104replay. ARM/robust throughput/defaultfactory/wholephase OPEN.'
}
lines = s.splitlines()
for key, value in rows.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith('| ' + key + ' |')]
    assert len(indexes) == 1, key
    lines[indexes[0]] = '| ' + key + ' | ' + value + ' |'
s = '\n'.join(lines) + '\n'
s = s.replace('أداء التفعيل بمهلة المنتج٥٠٠مللي ثانية والربط والقبول الكامل باقية.', 'اختبار التفعيل الأصلي بمهلة المنتج٥٠٠مللي ثانية نجح، ومعه ضوابط الثقة وتنظيف الاتصال؛ مراجعة التعديل الأخير والربط وARM والقبول الكامل باقية.')
s = s.replace('تصحيح اختيار التوقيت تحت التنفيذ.', 'تصحيح اختيار التوقيت اجتاز٥ حالات، وضوابط الرفض القديمة٨ حالات؛ ظهر رفض حقيقي لتوقيت الغياب المصحح وهو تحت الإصلاح المقاس.')
assert p.read_bytes() == before
p.write_text(s, encoding='utf-8', newline='\n')
for args in [('diff', '--check'), ('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'docs: resume native SYSTEM startup consumer and record measured producer results'), ('push', 'origin', 'main')]:
    subprocess.run(['git', *args], cwd=R, check=True)
(W / 'docs/HANDOFF.md').write_text(s, encoding='utf-8', newline='\n')
for args in [('diff', '--check'), ('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'docs: claim same E17 consumer startup SYSTEM connection'), ('push', 'origin', 'codex/p5-live-runtime-inputs')]:
    subprocess.run(['git', *args], cwd=W, check=True)
print({'main': git(R, 'rev-parse', 'HEAD'), 'consumer': git(W, 'rev-parse', 'HEAD')})
