from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = B / 'author-v1/integrated-four-repair-v1/checkpoint-001-repair-production2'
E = B / 'repair-production2-wip-preservation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
raw = (C / 'CHECKPOINT.json').read_bytes()
assert sha(raw) == '90de98a8a37e196c17be215ff4f94261af07d657c8c5bfc9a51ff52553567a3c'
q = json.loads(raw)
sources = {n: (C / 'SOURCE' / n).read_bytes() for n in q['sources']}
assert len(sources) == 2 and all(sha(data) == q['sources'][n]['sha256'] for n, data in sources.items())
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, x in enumerate(parts) if x.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in x]
assert len(ids) == 1
parts[ids[0]] += ' REPAIRPRODUCTION2 coherentWIP checkpoint90de98a8/securitybd5097f8/appf7b5268e INDEXONLY preserved: implementation foradmittedTask/originaljoins/declaringpairorigins/ownRuntimeHOLD boundary exists compileONLY, static/causalcontrols/finalsource5/delta integratedreview PENDING. DoesNOTcloseOPEN4faad or cureoldlint/runtime; original31UNRUN/CP4a174 remainshistoricalbaseline. Liveauthor5continueswithin926claim, noRootwritinglivecode; RootGitHF/index. PR195body updated tocurrentfrozen5OPEN4/31UNRUN/claimedrepairs andseparatelaunchererrorlogredaction/fullB11 debt. Next exact5static/proofs/census/freeze+delta review ->ordinaryPortaljoin/PG/healthy1; no normal64/phase/native/defaultdeployment claim.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = lines[ids[0]].rstrip(' |') + ' Repairproduct2WIP90de compileONLY savedindex-only; static5/causalcontrols/finaldelta remainPENDING/OPEN4, live5continues. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- اكتملت مراجعة ربط المتصفح بأربع ملاحظات محددة')]
assert len(ids) == 1
lines[ids[0]] = '- حُفظ أول تنفيذ لإصلاح ملاحظات ربط المتصفح الأربع، وتستمر ضوابطه وفحوصه؛ المراجعة لم تغلق بعد، ولا قبول تشغيلي. واجهة المرحلة٦ وبقية ربطها وتأهيلها الأصلي ما زالت مطلوبة.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for name, data in sources.items():
    oid = subprocess.check_output(['git', 'hash-object', '-w', '--stdin'], cwd=W, input=data).decode().strip()
    subprocess.run(['git', 'update-index', '--add', '--cacheinfo', '100644', oid, name], cwd=W, check=True)
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set([*sources, 'docs/HANDOFF.md'])
subprocess.run(['git', 'commit', '-m', 'WIP(p6): preserve HTTP owner and lifetime repairs before controls qualify'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert all(subprocess.check_output(['git', 'show', head + ':' + n], cwd=W) == data for n, data in sources.items())
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
E.mkdir()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'checkpoint': sha(raw), 'source2': q['sources'], 'index_only_snapshot_livebytes_not_written': True, 'deliberate_WIP_notready': True, 'OPEN4_not_closed': True, 'runtime_not_run': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_REPAIR_PRODUCT2_WIP_PRESERVED', head)
