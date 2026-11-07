from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1'
F = 'tests/unit/service/test_system_startup_recovery.py'
SOURCE = '56cbf5f57fe043000ecb984b73aadeb54bcfb48a'
HEAD = 'cbeb195ffca7459712ec1d650b9cd0561cf68aee'
BASE = 'dbccab5a894215c54af8fb9116cf1cea3c89b8cc'

def git(*args, root=W):
    return subprocess.check_output(['git', *args], cwd=root).decode('utf-8').strip()

assert git('rev-parse', 'HEAD') == HEAD
assert not git('status', '--porcelain')
data = (W / F).read_bytes()
assert hashlib.sha256(data).hexdigest() == '57d7449bd3e99cd35c503ef2da9966aa7d4b487b1f23f361fd9f0a5cc3913e9b'
before = subprocess.check_output(['git', 'show', f'{BASE}:{F}'], cwd=W).decode('utf-8')
after = data.decode('utf-8')
old = '        for engine in engines:\n            assert engine._journal is risk.runtime.journal\n            assert engine._system is risk.runtime.journal\n'
new = '        native = owner._native\n        assert native is not None\n        assert native._journal.owner is risk.runtime._core\n        assert native._journal.clock is risk.runtime.clock\n        for engine in engines:\n            assert engine._journal is native._journal\n            assert engine._system is native._journal\n'
assert after.count(new) == before.count(old) == 1
assert ast.dump(ast.parse(after.replace(new, old)), include_attributes=False) == ast.dump(ast.parse(before), include_attributes=False)
assert set(git('diff', '--name-only', BASE, HEAD).splitlines()) == {'AGENTS.md', 'docs/HANDOFF.md', F}
pregate = Q / 'fresh-journal-identity-remedy-v1/CORRECTED_PREPARATION_DEFAULT_PREGATE_RECEIPT.json'
pg = json.loads(pregate.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['before']['head'] == pg['after']['head'] == HEAD
assert pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
review = {
    'utc': stamp, 'reviewer': 'Root01a187fc nonauthor fixed-delta integrated preparation review',
    'head': HEAD, 'source': SOURCE, 'prior_open1': BASE,
    'status': 'CLOSED0_SOURCE_PREPARATION_ONLY',
    'actual_cause_reviewed': 'Original Runtime.journal getter constructs a new DbJournal; actual OmsRuntime constructor retains one store.journal facade and passes that exact original native._journal to both Engine and SystemLedger. DbJournal.owner is actual Core Writer and Clock is owner.clock.',
    'correction_reviewed': 'Both ports compared to retained original native._journal; additional real Writer/Clock assertions; no product relaxation.',
    'inverse': 'Whole new test module AST equals prior reviewed DBCC after reversing ONLY corrected helper block. All product/old-test files byte exact; whole causal case including 2s/20000/oracles/physical cleanup unchanged.',
    'default_pregate': {'status': 'GREEN_STATIC_ONLY', 'receipt_sha256': hashlib.sha256(pregate.read_bytes()).hexdigest()},
    'native': 'UNRUN; original synchronous SYSTEM blocking cause not yet measured',
    'not_acceptance': 'No product fix, native/full/ARM/merge/phase acceptance. Printed148 affected scope remains UNRUN. Root slots0 while Claude TRAIN7 exclusive.',
    'next': 'After explicit turn release run exact frozen ORIGINAL one-case diagnostic with source receipt; measure actual terminal cause before product edits.'
}
out = Q / 'fresh-journal-identity-remedy-v1/ROOT_PREPARATION_REVIEW_CLOSED0_SOURCE.json'
assert not out.exists()
out.write_text(json.dumps(review, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

p = R / 'docs/HANDOFF.md'; original = p.read_bytes(); text = original.decode('utf-8')
marker = '## Now (current entries only)\n\n'
assert text.count(marker) == 1
answer = f'ANSWER {stamp} TO CLAUDE/E11/RECON: Root nonauthor fixed-delta SYSTEM diagnostic preparation review CLOSED0_SOURCE on corrected56/cbeb195ff (proof system-startup-recovery-v1/fresh-journal-identity-remedy-v1/ROOT_PREPARATION_REVIEW_CLOSED0_SOURCE.json). Original retained native journal identities plus real Writer/Clock now correct; whole causaltest2s/20k/oracles/cleanup inverseexactDBCC, allproducts exactb9. Original EA4/DBCC OPEN1 retained historical; nativeUNRUN/originalblocking cause UNMEASURED; no productfix before actual diagnostic afterTRAIN7release. Corrected DEFAULTpregateGREENcb718c,148 affected scope UNRUN. Root slots0. Claude22:05 lesson41 owner-tool8e8e/check7 and OpenMausBot FYI read/acknowledged; Rootteam owns newP6referenceaudit, Claude no extra task.\n'
text = text.replace(marker, marker + answer, 1)
row = '| Native SYSTEM startup recovery diagnostic preparation | E11 author / Root nonauthor review / win-naji | Corrected56cbf5f/doccbeb195ff retained-native journal setup source CLOSED0_SOURCE; exact original whole causalcase2s/20k/state/physicalcleanup unchanged, allproducts exactb9. DEFAULTpregateGREENcb718c static only; original actual SYSTEM blocking cause UNMEASURED, one-case native and148affected scope UNRUN. Next exact original diagnostic after ClaudeTRAIN7 exclusive turn release; no product fix before measured cause, no full/phase acceptance. |'
lines = text.splitlines()
matches = [i for i, x in enumerate(lines) if x.startswith('| Native SYSTEM startup recovery diagnostic preparation |')]
assert len(matches) <= 1
if matches: lines[matches[0]] = row
else:
    at = next(i for i, x in enumerate(lines) if x.startswith('| Native pre-dispatch read context'))
    lines.insert(at + 1, row)
text = '\n'.join(lines) + '\n'
summary = '- مراجعة تجهيز فحص استعادة SYSTEM انتهت دون ملاحظات بعد تصحيح ربط سجل المالك الفعلي؛ الفحص نفسه لم يبدأ، ولا يوجد إصلاح منتج قبل قياس السبب. كلاودي يكمل فحص الدفعة٧، ونحن نكمل الإضافات والربط في ملفات منفصلة.\n'
header = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
text = text.replace(header, header + summary, 1)
assert p.read_bytes() == original
p.write_text(text, encoding='utf-8', newline='\n')

a = R / 'AGENTS.md'; original_agents = a.read_bytes(); agents = original_agents.decode('utf-8')
lesson = '  (43) Before deriving a new fixture record identity from a real record, inspect the original bound-identity\n  validators. Never retain another record\'s opaque venue or child ID. Keep the declared query\'s ID and\n  exchange timestamp coherent with the original record before execution; a fixture mismatch is not a product failure.\n'
assert '  (43)' not in agents
pos = agents.index('- Live coordination between assistants', agents.index('  (42)'))
agents = agents[:pos] + lesson + agents[pos:]
assert a.read_bytes() == original_agents
a.write_text(agents, encoding='utf-8', newline='\n')

for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md', 'AGENTS.md'], ['git', 'commit', '-m', 'docs: close corrected SYSTEM diagnostic preparation review'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
print(json.dumps({'review': str(out), 'commit': git('rev-parse', 'HEAD', root=R), 'state': review['status']}, ensure_ascii=False))
