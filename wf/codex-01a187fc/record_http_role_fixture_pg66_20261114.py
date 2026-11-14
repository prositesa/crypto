from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
P = B / 'role-data-fixture-pregate-v1'
E = B / 'role-data-fixture-pregate-record-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
pr = json.loads((B / 'role-data-fixture-preservation-v1/RESULT.json').read_bytes())
pg_raw = (P / 'RESULT.json').read_bytes()
pg = json.loads(pg_raw)
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert (pg['head'], pg['tree']) == (pr['head'], pr['tree'])
assert pg['physical_included_count'] == pg['git_metadata_count'] == 2542
assert len(pg['actual_affected_paths']) == 66 and pg['protected_physical'] is None
assert all(sha((W / n).read_bytes()) == pin for n, pin in pr['source7'].items())

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()

assert git('rev-parse', 'HEAD') == pr['head'] and not git('status', '--porcelain')
hp = W / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
lines = text.replace('\r\n', '\n').splitlines()
ids = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'PORTALHTTPRUNTIME Draft195 fixture1 FROZEN/PRESERVED' in line]
assert len(ids) == 1
old = 'NEXT current original default PG on new committed source/count2542 ->ONLY failed healthy1, then previously uncollected HTTP51+architecture22; all currently UNRUN/HOLD.'
assert lines[ids[0]].count(old) == 1
lines[ids[0]] = lines[ids[0]].replace(old, 'Current original default preGate3da GREEN66 on0e5f8f011fe9b928d407eece3c63c8229194c742/T162ea0da5a208a85695d59c3875e4d3de800d389; all2542 RAW+Git/index metadata before/after EXACT. RESULTsha' + sha(pg_raw) + '. NEXT ONLY failedhealthy1 via original845, then uncollected51+architecture22 if it passes; no runtime cure from preGate.')
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(ids) == 1
old = 'NEXT currentPG/onlyfailedhealthy1 then uncollected51+architecture22.'
assert lines[ids[0]].count(old) == 1
lines[ids[0]] = lines[ids[0]].replace(old, 'Current original PG GREEN66/all2542 exact on0e5f/162ea; NEXT onlyfailedhealthy1 then uncollected51+architecture22 ifPASS.')
end = lines.index('## Now (current entries only)')
ids = [i for i, line in enumerate(lines[:end]) if line.startswith('- حُفظ تصحيح تجهيز المتصفح واجتاز الفحص الثابت والمراجعة المصدرية،')]
assert len(ids) == 1
lines[ids[0]] = '- نجح الفحص السابق للتشغيل على مصدر تصحيح تجهيز المتصفح كاملًا، مع بقاء حراس المنتج ثابتة. النتيجة الفعلية السابقة فاشلة ومحفوظة؛ التالي إعادة الحالة الفاشلة وحدها. بقية٥١ حالة و٢٢ ضابطًا لم تُشغّل، وإثبات الأدوار الحقيقية باقٍ.'
assert hp.read_bytes() == raw and not git('diff', '--cached', '--name-only')
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
hp.write_bytes((nl.join(lines) + nl).encode('utf-8'))
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record original preGate after bounded role DATA fixture repair'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime').split()[0] == head
assert not git('status', '--porcelain')
(E / 'RESULT.json').write_text(json.dumps({'record_head': head, 'source_head': pg['head'], 'source_tree': pg['tree'], 'pregate_sha256': sha(pg_raw), 'affected': 66, 'all2542_exact': True, 'runtime_cure_UNRUN': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_ROLE_FIXTURE_PG66_RECORDED', head, sha(pg_raw))
