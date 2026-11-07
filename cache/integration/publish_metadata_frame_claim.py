from pathlib import Path
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=R)
claim = json.loads((R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/durable-metadata-frame-v1/CLAIM.json').read_text(encoding='utf-8'))
status = ('CLAIMED Root01a187fc / win-naji, task branch codex/p5-durable-metadata-frame, claim ' + claim['claim_head'] + ', exact P6 fee53 handover durable_repository.py sha953a. Own ONLY that financial repository and NEW whole metadata-frame test; P6 Source/reception/physical lease and E11 OMS remain separate. Original _publication covers FULL I/O; metadata capture must use a coherent immutable last-finalized root/digest under a short noIO lock, while original writer CAS/head/current-owner checks stay authoritative. Trace found clock/market controllers also install the original root: EVERY existing root assignment must remain visible, no stale hidden invalidation. Reuse PR87 diagnostic-only try_read evidence without claiming it covers this Source path. Current source/statics work only; new Docker/native explicitly queued until Claude TRAIN6E releases. Required real-clock/production-size/held actual Writer controls, review/current full gates/MAIN/phase acceptance OPEN.')
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
i = lines.index('## Now (current entries only)')
lines.insert(i + 2, '- **ROOT durable metadata-frame CURRENT:** ' + status)
i = next(i for i, x in enumerate(lines) if x.startswith('| Native QUERY order/fill pending producer |'))
lines.insert(i + 1, '| Native durable metadata frame and read liveness | Root01a187fc / win-naji; P6 consumer | ' + status + ' |')
i = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
lines.insert(i + 2, '- Root استلم مسار قراءة الجذر المالي من P6 وحجز ملفاته؛ شغل الربط مستمر دون تشغيل فحوص إضافية أثناء TRAIN6E.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: publish disjoint financial metadata liveness claim'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
