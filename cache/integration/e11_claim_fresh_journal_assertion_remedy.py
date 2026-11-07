import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1/fresh-journal-identity-remedy-v1'
BASE = 'dbccab5a894215c54af8fb9116cf1cea3c89b8cc'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert not git('status', '--porcelain')
assert '  (42)' not in (R / 'AGENTS.md').read_text(encoding='utf-8')
measurement = Q / 'EXACT_ACCESSOR_AST_CAUSAL_MEASUREMENT.json'
data = json.loads(measurement.read_text(encoding='utf-8'))
assert data['bad_new_accessor_journal_identity'] is False
assert data['bad_new_accessor_system_identity'] is False
out = Q / 'REMEDY_PRECLAIM.json'
assert not out.exists()
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('e11_takeover / Root coordinator / win-naji; original SYSTEM causal prep EA4/DBCC is SOURCE_REVIEW_OPEN1/nativeUNRUN, oldstaticGREEN9d743 remains historical ONLY. Rootnonauthor found two setup assertions compare retained journal to Runtime.journal FRESH facade. Exact original accessor AST+declaredstdlibDATA measurement b0e5bc11 proves retainedport is freshaccess FALSE/FALSE, retainednativeport identity TRUE/TRUE (3facades/sameowner); no SQL/native/actualowner proof. BEFORE test/rule edits CLAIM narrow remedy only actual retained owner._native._journal assertions plus original Writer/Clock metadata; original wholecausalcase/2s/20000/state/Task/cleanup assertions readonly. SharedinfraNOTICE/RootRELEASE: AGENTS Rule42 currently free, append fresh-accessor identity lesson in SAME correctioncommit; Root mirrors main. Engine/OMS/allproduct/oldtests remainREADONLY/no guessed blocking fix. Next exactassertion+Rule42 repair/statics/clean defaultpregate/new freeze then Rootprep review. ClaudeTRAIN7 exclusive/native0; actualoriginalcause/allowner/full5-6 OPEN.')
for prefix in ('- **P5 SYSTEM startup recovery CURRENT:**', '| P5 SYSTEM startup recovery |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / win-naji | ' + state + ' |'
prefix = '- P5 SYSTEM startup recovery:'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = prefix + ' مراجعة التحضير وجدت مقارنة هوية غير صحيحة في التجهيز قبل تشغيل الاختبار. السبب ثبت بوصف الخاصية الأصلي وقياس معزول؛ حُجز تصحيح المقارنة على دفتر OMS المحفوظ وتثبيت الدرس٤٢، دون تغيير قياسات الاختبار أو المنتج.'
lines.insert(2, 'ANSWER ' + datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC') + ' TO ROOT: Accepted SOURCE_REVIEW_OPEN1 fresh-journal accessor finding; exact AST DATA cause b0e5bc11 saved before assertion fix. Rule42-only sharedinfra notice/claim; actual retained native journal identities and Writer/Clock checks will replace invalid fresh facade identities, no native/product change.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
out.write_text(json.dumps({'base': BASE, 'lease': ['tests/unit/service/test_system_startup_recovery.py:_native_system_actors actual retained-journal assertions ONLY', 'AGENTS.md:newRule42ONLY', 'docs/HANDOFF.md:owncurrentstatus'], 'parent_release': 'Root explicit reviewed setup finding +Rule42 if canonical42free', 'canonical42_was_free': True, 'measurement_sha256': hashlib.sha256(measurement.read_bytes()).hexdigest(), 'native': 'UNRUN / no product fix'}, indent=2) + '\n', encoding='utf-8')
for argv in (['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: preserve native SYSTEM setup review and claim measured facade identity correction'], ['git', 'push', 'origin', 'codex/p5-system-startup-recovery']):
    subprocess.run(argv, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
(Q / 'REMEDY_PRECLAIM_COMMIT.json').write_text(json.dumps({'head': head, 'claim_sha256': hashlib.sha256(out.read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
print('CLAIM', head)
