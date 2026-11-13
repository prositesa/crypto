from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
P = B / 'framework2-pregate-v1'
E = B / 'framework2-pregate-record-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
pg_raw = (P / 'RESULT.json').read_bytes()
pg = json.loads(pg_raw)
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['head'] == '5f2b8393a3ebdb3b74294e79c8968a8022a2cb80'
assert pg['tree'] == '67c32a0bf603ab26b0050fbb20d6e3d39ca469ca'
assert pg['physical_included_count'] == pg['git_metadata_count'] == 2542
assert pg['protected_physical'] is None and len(pg['actual_affected_paths']) == 66
assert {'tests/unit/dash/test_app.py', 'tests/unit/dash/test_http_reads.py', 'tests/architecture'} <= set(pg['actual_affected_paths'])
preserve = json.loads((B / 'framework-architecture2-preservation-v1/RESULT.json').read_bytes())
assert all(sha((W / n).read_bytes()) == pin for n, pin in preserve['source7'].items())

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()

assert git('rev-parse', 'HEAD') == pg['head'] and not git('status', '--porcelain')
hp = W / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
parts = text.replace('\r\n', '\n').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME Draft195 source7' in p]
assert len(ids) == 1
old = 'NEXT original default PG on committed H/T/count2542 then actual original architecture controls and first real ASGI healthy1, then remaining HTTP51 without healthy replay.'
assert parts[ids[0]].count(old) == 1
parts[ids[0]] = parts[ids[0]].replace(old, 'Original default preGate3da GREEN66/all2542 public files and Git/index metadata before-after EXACT on5f2b8393/T67c32a0b; RESULT SHA' + sha(pg_raw) + '. No base/delta/scope override or scanner fork. NEXT first actual genuine ASGI healthy1 on this frozen source via original845 diagnostic wrapper, then remaining HTTP51+new architecture22 without healthy replay. No runtime pass claimed from preGate.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(ids) == 1
old_row = 'HTTP52+newarchitecture22 UNRUN; NEXT committed H/T/count2542 originalPG/healthy1 then remaining51+architecture22.'
assert lines[ids[0]].count(old_row) == 1
lines[ids[0]] = lines[ids[0]].replace(old_row, 'Original default PG GREEN66/all2542 exact on5f2b8393/T67c32a0b. HTTP52+newarchitecture22 UNRUN; NEXT first actual healthy1 then remaining51+architecture22.')
end = lines.index('## Now (current entries only)')
ids = [i for i, line in enumerate(lines[:end]) if line.startswith('- اكتمل تأهيل استيرادي إطار المتصفح وضوابطهما المحددة،')]
assert len(ids) == 1
lines[ids[0]] = '- نجح الفحص السابق للتشغيل لربط المتصفح على المصدر المحفوظ كله. حالاتHTTP الـ٥٢ وضوابط المعمارية الـ٢٢ لم تُشغّل بعد؛ التالي المسار السليم أولًا ثم بقية الحالات دون إعادة ما نجح. التشغيل على الراوتر والقبول الكامل باقٍ.'
assert hp.read_bytes() == raw and not git('diff', '--cached', '--name-only')
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
hp.write_bytes((nl.join(lines) + nl).encode('utf-8'))
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record original HTTP preGate green on all frozen inputs'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime').split()[0] == head
assert not git('status', '--porcelain')
(E / 'RESULT.json').write_text(json.dumps({
    'record_head': head, 'executed_source_head': pg['head'], 'executed_source_tree': pg['tree'],
    'pregate_sha256': sha(pg_raw), 'affected': 66, 'all2542_exact': True,
    'source7': preserve['source7'], 'runtime52_and_architecture22_UNRUN': True,
    'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_ORIGINAL_PG66_RECORDED', head, sha(pg_raw))
