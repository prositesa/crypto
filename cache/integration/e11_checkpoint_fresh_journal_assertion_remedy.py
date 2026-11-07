import ast
import copy
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1/fresh-journal-identity-remedy-v1'
CLAIM = '6592e2e349274be70bd54de81d85d5e41efcff66'
BASE = 'dbccab5a894215c54af8fb9116cf1cea3c89b8cc'
TEST = 'tests/unit/service/test_system_startup_recovery.py'
RULE = ('  (42) A Runtime property may construct a fresh repository facade on each access. Read its getter before\n'
        '  asserting identity: compare Engine/System ports to the original retained native composition\'s instance,\n'
        '  and compare distinct legitimate facades by their actual Writer/Clock metadata. A setup identity failure\n'
        '  is not a product failure; matching facade metadata does not replace native origin or custody proof.\n')

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

assert git('rev-parse', 'HEAD').decode().strip() == CLAIM
assert git('diff', '--name-only').decode().splitlines() == ['AGENTS.md', TEST]
out = Q / 'SOURCE_REMEDY_PROOF.json'
assert not out.exists()
old_tree = ast.parse(git('show', BASE + ':' + TEST).decode('utf-8'))
new_tree = ast.parse((W / TEST).read_text(encoding='utf-8'))
inverse = copy.deepcopy(new_tree)
helper = next(n for n in inverse.body if isinstance(n, ast.AsyncFunctionDef) and n.name == '_native_system_actors')
block = next(n for n in helper.body if isinstance(n, ast.Try))
index = next(i for i, n in enumerate(block.body) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == 'native')
added = block.body[index:index + 4]
assert ast.unparse(added[0]) == 'native = owner._native'
assert ast.unparse(added[1]) == 'assert native is not None'
assert ast.unparse(added[2]) == 'assert native._journal.owner is risk.runtime._core'
assert ast.unparse(added[3]) == 'assert native._journal.clock is risk.runtime.clock'
del block.body[index:index + 4]
loop = block.body[index]
assert isinstance(loop, ast.For)
for item in loop.body[:2]:
    assert isinstance(item, ast.Assert) and isinstance(item.test, ast.Compare)
    assert ast.unparse(item.test.comparators[0]) == 'native._journal'
    item.test.comparators[0] = ast.parse('risk.runtime.journal', mode='eval').body
assert ast.dump(inverse, include_attributes=False) == ast.dump(old_tree, include_attributes=False)
test_name = 'test_original_system_resume_keeps_core_loop_live_while_full_writer_is_held'
assert ast.dump(next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == test_name)) == ast.dump(next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == test_name))
agents = (W / 'AGENTS.md').read_text(encoding='utf-8')
assert agents.count(RULE) == 1
assert agents.replace(RULE, '', 1) == git('show', CLAIM + ':AGENTS.md').decode('utf-8')
assert '  (42)' not in (R / 'AGENTS.md').read_text(encoding='utf-8')
assert not git('diff', '--name-only', BASE, '--', 'src', 'tests/support', 'pyproject.toml')
cause_path = Q / 'EXACT_ACCESSOR_AST_CAUSAL_MEASUREMENT.json'
cause = json.loads(cause_path.read_text(encoding='utf-8'))
assert cause['bad_new_accessor_journal_identity'] is False and cause['bad_new_accessor_system_identity'] is False
record = {'utc': datetime.now(timezone.utc).isoformat(), 'claim': CLAIM, 'base_reviewed': BASE, 'state': 'MEASURED_TEST_SETUP_FACADE_IDENTITY_REMEDY_SOURCE_STATICS_GREEN_NATIVE_UNRUN', 'test_sha256': sha((W / TEST).read_bytes()), 'measured_cause_sha256': sha(cause_path.read_bytes()), 'cause': 'Actual Runtime.journal389-392 constructs a fresh DbJournal each access; exact original property AST with declared stdlib DATA constructed3 distinct facades/sameowner, original two comparisons FALSE/FALSE. No native/project import/SQL was used or claimed.', 'remedy': 'Capture actual owner._native original OmsRuntime from real retained constructor; compare BOTH actual Engine.journal/SystemLedger to that ORIGINAL native._journal, not new accessor result. Require its original Writer identity equals runtime._core and original journal.Clock equals runtime.Clock. Same concrete native owner is preserved, no weakened facade/name/shape rule.', 'inverse': 'Whole module AST exactDBCC after reversing ONLY these two corrected helper assertions and added retainednative/Writer/Clock checks. Whole actual causal test AST exact:2s/20000/all state/Task/foreign/financial/physicalcleanup/functional budgets unchanged. All product/oldtests byteexactb9, no blocking remedy.', 'statics': 'Actual3072e7 Ruff check/format/strictmypy1 GREEN on corrected file.', 'rule42': {'exact_paragraph': RULE, 'feature_agreement': 'ONLY paragraph42 added, all other AGENTS bytes inverseexact original feature. Canonical currently41,42free. Root released/mirrors ONLY this paragraph; feature AGENTS predates canonical lessons15-41 and must never replace whole canonical file.'}, 'preserved': 'EA4/DBCC SOURCE_REVIEW_OPEN1 nativeUNRUN +prior static9d and old522/static20955 retained historical, not valid native fixture/acceptance. Preclaim6592 before code/rule.', 'next': 'Clean correction WIPcommit with Now/board/summary then fresh defaultpregate and Root same-batch fixed-delta prep review. Actual original SYSTEM native cause stillUNRUN; no product edit before measured result/release. ClaudeTRAIN7 native0.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
(Q / 'RULE42_EXACT_PARAGRAPH.txt').write_text(RULE, encoding='utf-8')
p = W / 'docs/HANDOFF.md'
raw = p.read_bytes()
lines = raw.decode('utf-8').splitlines()
state = ('e11_takeover / Root coordinator / win-naji; testsetup measured freshfacade mismatch REMEDIED in source, Rootfixed-delta review/defaultpregate PENDING, nativeUNRUN. Preserve EA4/DBCC SOURCE_REVIEW_OPEN1/static9d as historical not validnativeprep. Exact propertyAST DATAcauseb0e5bc11: Runtime.journal createsNEWDbJournal eachaccess; originalassertsFALSE/FALSE. New helper compares BOTH actual Engine/System ports to same ORIGINAL retained owner._native._journal; actualWriter=runtime._core/Clock identity required. WholecausalcaseAST EXACTDBCC/2s/20000/state/Task/foreign/financial/cleanup unchanged; allproduct/oldtests byteexactb9/no blockingfix. Actualstatics3GREEN3072e7. Sharedinfra Rule42 ONLY added samecorrection, allotherAGENTSinverseexact; Rootmirrors exactparagraph into currentcanonical41, never whole oldfeatureAGENTS. Claim6592 beforefix; Q/system-startup-recovery-v1/fresh-journal-identity-remedy-v1/SOURCE_REMEDY_PROOF.json. Next cleanWIP/freshdefaultpregate/Rootsamebatchdelta review then actual ORIGINAL diagnostic afterTRAIN7release only. Allnative/allowner/whole/train/phase5-6 OPEN.')
for prefix in ('- **P5 SYSTEM startup recovery CURRENT:**', '| P5 SYSTEM startup recovery |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / win-naji | ' + state + ' |'
prefix = '- P5 SYSTEM startup recovery:'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = prefix + ' تصححت مقارنة التجهيز على دفتر OMS الأصلي المحفوظ بعد إثبات أن الخاصية تنشئ واجهة جديدة، وثُبّت الدرس٤٢ في نفس التعديل. فحوص المصدر ناجحة وقياسات الاختبار لم تتغير؛ باقي فحص التجهيز الجديد ومراجعة التصحيح ثم القياس الأصلي الفعلي بعد تحرير تشغيل كلاودي.'
assert p.read_bytes() == raw
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
message = 'test: retain OMS journal identity because runtime accessor constructs fresh facades'
body = 'Measured cause: exact Runtime.journal property AST with declared stdlib DATA produced 3 distinct facades for the same owner; the original two setup comparisons were false before any native oracle. Preserve EA4/DBCC review OPEN1 and probe b0e5bc11. Compare only the original retained native journal, with real Writer/Clock checks; keep whole causal test AST exact and add Rule42 in this correction. Native/product blocking cause remains UNRUN.'
for argv in (['git', 'diff', '--check'], ['git', 'add', '--', TEST, 'AGENTS.md', 'docs/HANDOFF.md'], ['git', 'commit', '-m', message, '-m', body], ['git', 'push', 'origin', 'codex/p5-system-startup-recovery']):
    subprocess.run(argv, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
(Q / 'SOURCE_REMEDY_COMMIT.json').write_text(json.dumps({'head': head, 'test_sha256': record['test_sha256'], 'proof_sha256': sha(out.read_bytes()), 'rule42_sha256': sha((Q / 'RULE42_EXACT_PARAGRAPH.txt').read_bytes()), 'native': 'UNRUN'}, indent=2) + '\n', encoding='utf-8')
print('SOURCE', head)
print('PROOF', sha(out.read_bytes()))
print('TEST', record['test_sha256'])
print('RULE42', sha((Q / 'RULE42_EXACT_PARAGRAPH.txt').read_bytes()))
