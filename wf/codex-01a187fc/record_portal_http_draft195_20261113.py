from pathlib import Path
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
gh = 'C:/Program Files/GitHub CLI/gh.exe'
pr = json.loads(subprocess.check_output([gh, 'pr', 'view', '195', '--repo', 'prositesa/crypto', '--json', 'number,url,isDraft,state,headRefName,headRefOid,autoMergeRequest'], cwd=R).decode('utf-8'))
assert pr['state'] == 'OPEN' and pr['isDraft'] and pr['autoMergeRequest'] is None
assert pr['headRefName'] == 'codex/p6-portal-http-runtime'
assert pr['headRefOid'] == subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
hp = W / 'docs/HANDOFF.md'
raw = hp.read_bytes()
parts = raw.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in p]
assert len(ids) == 1
parts[ids[0]] += ' VERIFIED GitHub Draft[PR195](https://github.com/prositesa/crypto/pull/195) OPEN/DRAFT/noautoMerge/sourceheadf82bd2c4. Concrete onegoal browserpairing+privateHTTPread on PR194dependencies; source2 deliberateWIP compileONLY and remainingstatic/types/cleanuprefinement/tests2/doc/review/gates/native/defaultHTTPS/SSE/full6 explicitlyPENDING. PRbody savedportal-http-runtime-next-v1/DRAFT_PR_BODY.md. Sourceauthor5 active/disjoint; parentHF-only record, no acceptance claim.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = lines[ids[0]].replace('codex/p6-portal-http-runtime |', '[DraftPR195](https://github.com/prositesa/crypto/pull/195) / codex/p6-portal-http-runtime |')
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- حُفظ أول تنفيذ غير مكتمل لربط المتصفح')]
assert len(ids) == 1
lines[ids[0]] = '- حُفظ أول تنفيذ غير مكتمل لربط المتصفح بالاقتران والقراءة المحمية في مسودة١٩٥، وتستمر كتابة اختباراته وفحوصه؛ لا يُعد جاهزًا أو مقبولًا بعد. تبقى HTTPS والتحديثات المباشرة والتشغيل الافتراضي والقبول الكامل.'
assert hp.read_bytes() == raw
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip() == b'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): link verified draft HTTP runtime PR and explicit remaining work'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
(B / 'DRAFT_PR_RESULT.json').write_text(json.dumps({'observed_pr': pr, 'HF_commit': head, 'source_WIP': True, 'autoMerge': False, 'source_owner_changes_preserved_unstaged': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_HTTP_DRAFT195_RECORDED', head)
