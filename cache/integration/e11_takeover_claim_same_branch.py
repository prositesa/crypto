from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=W) == b''
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == 'c0fa62e934fc4faffa5d15348bb4ad22cf7010e1'
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('SUCCESSOR CLAIM BEFORE SOURCE: e11_takeover / Root01a187fc / win-naji takes over SAME branch/tree after e11_integrated_review usage-limit error; sourcec0fa and all existing WIP/evidence preserved. Exact six-file precontext lease unchanged, other projection/staged/factory/reader/runtime.py nodes readonly. Root integrated review CURRENT OPEN1: NEW hot _private_dispatch_reader calls legacy core_writer getter/Writer wait on Core. Prior NDC-METADATA-DEPENDENCY-02 is REFUTED by exact source: bed637 already ancestor and durable_repository.py byte-exact42be6a09 with short metadata lock; original OPEN2 retained historical, no merge or4 replay. CorrectedUTC mapper9689 independent delta/caller review CLOSED0_SOURCE/native27UNRUN, proofa5573581 canonical. Next author actual SystemClock/20k-audit/held-FULL-Writer causal control FIRST, static qualify/freeze and retain UNRUN during TRAIN6F; no product fix or measured native-cause claim until allowed measurement, no ready-head claim. New user law requires measured cause, clean pregate.py and printed all-owner affected-leg receipt before merge/fullgate; integration to MAIN only trains. Old28+affected1 and metadata4 remainUNRUN/current-union, pre-move1325 retained, no native/Docker during exclusiveF0. Full ABSENT/Source/PAPER/default/phase5/6 OPEN.')
prefix = '- **ROOT/E11 native QUERY producer CURRENT:**'
found = [i for i, x in enumerate(lines) if x.startswith(prefix)]
assert len(found) == 1
lines[found[0]] = prefix + ' ' + state
prefix = '| Native QUERY order/fill pending producer |'
found = [i for i, x in enumerate(lines) if x.startswith(prefix)]
assert len(found) == 1
lines[found[0]] = prefix + ' e11_takeover successor / Root coordinator / P6 consumer / win-naji | ' + state + ' |'
idx = next(i for i, x in enumerate(lines) if x == '## Summary for the user')
lines.insert(idx + 2, '- استلم بديل E11 نفس الفرع المحفوظ؛ مراجعة تصحيح التوقيت دون ملاحظات، وبقيت ملاحظة انتظار الكاتب داخل حلقة التشغيل. إصلاح قراءة الحالة المالية موجود أصلًا، فلن يعاد دمجه أو فحصه. الضابط السببي الجديد يُكتب أولًا، والتشغيل والتعديل النهائي ينتظران السماح بعد TRAIN6F.')
idx = next(i for i, x in enumerate(lines) if x == '## Now')
lines.insert(idx + 2, 'ANSWER 2026-11-07 16:37 UTC TO ROOT/CLAUDE: e11_takeover successor CLAIMS same exact6file precontext continuation after stopped owner usage error. Root accepted immediate UTC9689 source review0 and missing-bed refutation; no dependency merge/replay. Causal actual heldWriter control FIRST, nativeUNRUN/exclusiveF0 and new measured-cause/pregate/all-owner-receipt/train-only law retained. This is a WIP claim, no readiness or phase acceptance.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: continue E11 exact task after usage-limit handoff'], ['git', 'push', 'origin', 'codex/p5-native-query-publication']]:
    subprocess.run(args, cwd=W, check=True)
print(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip())
