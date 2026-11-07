from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-durable-metadata-frame'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/durable-metadata-frame-v1'
before = Q / 'SOURCE_CHECKPOINT.json'
retained = Q / 'SOURCE_CHECKPOINT.before-fixture-preflight.json'
assert not retained.exists()
retained.write_bytes(before.read_bytes())
proof = json.loads(before.read_text(encoding='utf-8'))
proof['prior_source_checkpoint_sha256'] = hashlib.sha256(retained.read_bytes()).hexdigest()
proof['source_sha256']['tests/unit/risk/test_durable_metadata_frame.py'] = hashlib.sha256((W / 'tests/unit/risk/test_durable_metadata_frame.py').read_bytes()).hexdigest()
proof['preflight_data_clone'] = 'Read original ClockSourceView.__post_init__, which validates/copies the snapshot. Corrected new UNRUN control to equality plus distinctness, retaining actual root/Writer/Task identity elsewhere. Existing shared lesson24 applies; no native failure or replay.'
(Q / 'SOURCE_CHECKPOINT.v2.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
for i, line in enumerate(lines):
    if line.startswith('- **ROOT durable metadata-frame CURRENT:**') or line.startswith('| Native durable metadata frame and read liveness |'):
        lines[i] = line.replace('SOURCE_CHECKPOINT.json', 'SOURCE_CHECKPOINT.v2.json (original retained; exact ClockSourceView copy preflight corrected UNRUN DATA equality/distinctness under existing lesson24)')
summary = next(i for i, x in enumerate(lines) if x.startswith('## Summary for the user') or x.startswith('## ملخص للمستخدم'))
lines.insert(summary + 2, '- التحقق من مُنشئ عرض الساعة أكّد أنه يعيد نسخة بيانات منفصلة؛ صُحّح ضابط الاختبار قبل تشغيله، والمصدر المالي لم يتغيّر. الاختبارات الأربعة ما زالت مؤجلة لبوابة كلاودي.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'tests/unit/risk/test_durable_metadata_frame.py', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'test: honor detached clock snapshot DATA in metadata control'], ['git', 'push', 'origin', 'codex/p5-durable-metadata-frame']]:
    subprocess.run(args, cwd=W, check=True)
print(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip())
