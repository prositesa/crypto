from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
C = B / 'portal-http-runtime-next-v1/author-v1/checkpoint-001-production2/CHECKPOINT.json'
E = B / 'portal-http-runtime-next-v1/production2-wip-preservation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
assert sha(C.read_bytes()) == '5acf47249455fded9c3ac972609e1de0a368570cf15cb5cd07e3ad5c9e6761c8'
q = json.loads(C.read_text(encoding='utf-8'))
assert all(sha((W / name).read_bytes()) == row['sha256'] for name, row in q['sources'].items())
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in p]
assert len(ids) == 1
parts[ids[0]] += ' PRODUCTION2 WIP PRESERVATION checkpoint5acf4724/security882112f7/app26f58e8b: first coherent ASGI/private pairedread composition exists, compileONLY; exact static/style/types/cleanup-function pin refinements/newtests2/doc still PENDING. Deliberate WIP, NOT source-ready/reviewed/gate/HTTP/native/phase acceptance and no auto-merge. Author source2 HOLD for save, independent newtests/doc may continue; RootGitHF/index only. Next release same2 for bounded static/type refinements and complete5 checkpoint, then one independent integrated review/actual healthy-first Linux. Original dependency9/domain/write/bootstrap/old91 held.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / author5 ACTIVE +Root / win-naji; codex/p6-portal-http-runtime | DeliberateWIP checkpoint5acf/security8821/app26f5 compileONLY PRESERVED; static/style/types/cleanup-pin refinement/newtests2/doc PENDING, notready/reviewed/gate/native/full6. NEXT sameauthor complete5 source+static; original frozen9/domain/old91 held; Rootarchitecture2HOLD. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- حُجز ربط القراءة المحمية والاقتران الموجود')]
assert len(ids) == 1
lines[ids[0]] = '- حُفظ أول تنفيذ غير مكتمل لربط المتصفح بالاقتران والقراءة المحمية، وتستمر كتابة اختباراتِه وفحوصِه؛ لا يُعد جاهزًا أو مقبولًا بعد. تبقى HTTPS والتحديثات المباشرة والتشغيل الافتراضي والقبول الكامل.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
names = [*q['sources'], 'docs/HANDOFF.md']
subprocess.run(['git', 'add', '--', *names], cwd=W, check=True)
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(names)
subprocess.run(['git', 'commit', '-m', 'WIP(p6): preserve browser HTTP runtime before static and runtime qualification'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
assert all(sha((W / name).read_bytes()) == row['sha256'] for name, row in q['sources'].items())
E.mkdir()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'checkpoint': sha(C.read_bytes()), 'source2': q['sources'], 'deliberate_WIP_notready': True, 'static_tests_review_pending': True, 'same_author_source2_release_now': True, 'unrelated_in_progress_tests_not_staged': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_HTTP_PROD2_WIP_PRESERVED', head)
