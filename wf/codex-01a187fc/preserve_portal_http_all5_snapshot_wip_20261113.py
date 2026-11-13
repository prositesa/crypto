from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = B / 'author-v1/checkpoint-002-all5-compile'
E = B / 'all5-wip-preservation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
raw = (C / 'CHECKPOINT.json').read_bytes()
assert sha(raw) == 'ae37a2fe7a941789ea0c81956fc13e93d4ee5bfc4f121a129902c36aa2687e2b'
q = json.loads(raw)
sources = {n: (C / 'SOURCE' / n).read_bytes() for n in q['sources']}
assert len(sources) == 5 and all(sha(v) == q['sources'][n]['sha256'] for n, v in sources.items())
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in p]
assert len(ids) == 1
parts[ids[0]] += ' CURRENT ALL5 deliberateWIP checkpoint002ae37 compileONLY: productionsecurity2cd286/app58ff/init2cf569 +newtests7b768/0eb6 materialized, actualruntimeUNRUN. Earlier production2 checkpoint5acf/sourcef82bd is HISTORICALWIP, not currentfinal. Originalproductionstatic001 Ruff17/Mypy2/format2 refusal retained, current all5 static/refinement/proofs stillACTIVE/PENDING/no source-readiness or acceptance. Root preserves immutable checkpoint SOURCE blobs through index-only hash-object/cacheinfo; live author bytes never replaced, author same5 continues. Final5static/freeze/inverse/oneintegratedreview/actualLinuxhealthy+affected/Rootarchitecture2/native/defaultTLS/SSE/full6 remainOPEN. GitHubDraft195/noautoMerge; not ready.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / author5 ACTIVE +Root / win-naji; [DraftPR195](https://github.com/prositesa/crypto/pull/195) | CURRENT WIP5 checkpointae37 compileONLY, index-only immutable snapshot saved; earlierstaticRuff17/Mypy2/format2RED retained. Finalstatic/types/proofs/refinement/review/actualtests/Rootarchitecture2/native/defaultTLS/SSE/full6 PENDING/notready/noautoMerge. Live author bytes preserved. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- حُفظ أول تنفيذ غير مكتمل لربط المتصفح')]
assert len(ids) == 1
lines[ids[0]] = '- حُفظ التنفيذ غير المكتمل لربط المتصفح واختباراته في خمسة ملفات بمسودة١٩٥، مع بقاء الفحوص الثابتة والتشغيل والمراجعة قيد العمل. النسخ السابقة وإخفاقاتها محفوظة؛ HTTPS والتحديثات المباشرة والقبول الكامل باقية.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
oids = {}
for name, data in sources.items():
    oid = subprocess.check_output(['git', 'hash-object', '-w', '--stdin'], cwd=W, input=data).decode().strip()
    subprocess.run(['git', 'update-index', '--add', '--cacheinfo', '100644', oid, name], cwd=W, check=True)
    oids[name] = oid
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set([*sources, 'docs/HANDOFF.md'])
subprocess.run(['git', 'commit', '-m', 'WIP(p6): preserve complete HTTP source and controls before qualification'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
for name, data in sources.items():
    assert subprocess.check_output(['git', 'show', head + ':' + name], cwd=W) == data
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
E.mkdir()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'checkpoint': sha(raw), 'source5': q['sources'], 'index_OIDs': oids, 'index_only_immutable_source_snapshot': True, 'working_source_files_not_written_by_Root': True, 'deliberate_WIP': True, 'static_and_runtime_and_review_not_accepted': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_HTTP_ALL5_WIP_PRESERVED', head)
