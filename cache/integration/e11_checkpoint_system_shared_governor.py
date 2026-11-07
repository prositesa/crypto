import ast
import copy
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1'
BASE = '52280ff7c381b8649329a39197f75eed63a43e81'
TEST = 'tests/unit/service/test_system_startup_recovery.py'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert git('diff', '--name-only').decode().splitlines() == [TEST]
proof = Q / 'SHARED_GOVERNOR_SOURCE_PROOF.json'
assert not proof.exists()
old = ast.parse(git('show', BASE + ':' + TEST).decode('utf-8'))
new = ast.parse((W / TEST).read_text(encoding='utf-8'))
inverse = copy.deepcopy(new)
owner = next(n for n in inverse.body if isinstance(n, ast.AsyncFunctionDef) and n.name == '_native_system_actors')
opener = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == 'open_inputs')
assignment = opener.body[2]
assert isinstance(assignment, ast.Assign)
assert isinstance(assignment.targets[0], ast.Name) and assignment.targets[0].id == 'governor'
assert isinstance(assignment.value, ast.Call)
assert isinstance(assignment.value.func, ast.Name) and assignment.value.func.id == 'RateGovernor'
expression = copy.deepcopy(assignment.value)
opener.body.pop(2)
calls = [n for n in ast.walk(opener) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'compose_trade_face']
assert len(calls) == 1
keyword = next(k for k in calls[0].keywords if k.arg == 'governor')
assert isinstance(keyword.value, ast.Name) and keyword.value.id == 'governor'
keyword.value = expression
assert ast.dump(inverse, include_attributes=False) == ast.dump(old, include_attributes=False)
name = 'test_original_system_resume_keeps_core_loop_live_while_full_writer_is_held'
assert ast.dump(next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == name)) == ast.dump(next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == name))
receipt = Q / 'ORIGINAL_CAUSAL_DEFAULT_PREGATE_RECEIPT.json'
static = json.loads(receipt.read_text(encoding='utf-8'))
assert static['exit'] == 0 and static['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert static['before']['head'] == static['after']['head'] == BASE
record = {'utc': datetime.now(timezone.utc).isoformat(), 'base': BASE, 'test_sha256': sha((W / TEST).read_bytes()), 'measured_source_contract': 'Actual PLANa370 E11:1487 one RateGovernor per account across fapi/dapi; original exec_wiring/trade_face describes shared Core governor. Initial522 helper instantiated one inside two-face comprehension. Current helper constructs ONE original account governor before comprehension and passes same object to both actual faces. No rate/write behavior is exercised or accepted by this control.', 'whole_inverse': 'Exact entire module AST522 after reversing only extraction of original Governor constructor into shared one-object local. The whole actual test body/2s/20000/all assertions/cleanup remains AST exact522, not reduced.', 'original_engine_oms_product': 'ALL product/old tests/packages inputs byteexactb9; no blocking remedy. Source/root actor/native journal/task identity controls unchanged.', 'actual_statics': 'toolbd8f2c Ruff check/format/strictmypy1 GREEN after exact fixture change; no tests/import/native', 'historical_pregate': {'head': BASE, 'state': 'GREEN_STATIC_PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS', 'receipt_sha256': sha(receipt.read_bytes()), 'affected': 'printed148 scope remains UNRUN; this static receipt belongs to522, not current modified test'}, 'next': 'Clean fixtureWIP commit then fresh defaultpregate of current exact source; Root preparation review and actual ORIGINAL native causal after exclusiveTRAIN7 only.', 'native': 'UNRUN', 'known_rule': 'Existing execution contract preflight and original P5 per-account governor contract; no product fault correction or authority claimed.'}
proof.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
raw = p.read_bytes()
lines = raw.decode('utf-8').splitlines()
state = ('e11_takeover / Root coordinator / win-naji; TEST-ONLY original SYSTEM causal sourceWIP, no productfix/native. Original522 wholecaseAST/2s/20000/assertions/cleanup EXACT; fixture now passes ONE original account Governor to BOTH actual faces per PLANa370E11/sharedCorecontract (initial two constructor instances sourcefound before native). RealSystemClock/originalretainedfactory/TWOactualscopeactors/nativeSystemLedger BEFOREbind/seal; no Task/_users injection. Engine6b9085/OMSd37/journal/runtime_inputs/oldtests/products ALLbyteexactb9. Statics3GREENbd8f2c; historical clean522 defaultpregateGREEN20955/printed148UNRUN preserved, not current-test acceptance. Evidence Q/system-startup-recovery-v1/SHARED_GOVERNOR_SOURCE_PROOF.json +original4aa. Next fresh clean currentdefaultpregate/Rootnonauthorpreparationreview; actual ORIGINAL diagnostic only after exclusiveTRAIN7 release. Later explicitnativeport proposal preserveslegacySettlement, no implementation beforemeasuredcause+lease. Allnative/allowner/whole/H1-H5currentqualification/train/merge/phaseOPEN.')
for prefix in ('- **P5 SYSTEM startup recovery CURRENT:**', '| P5 SYSTEM startup recovery |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / win-naji | ' + state + ' |'
prefix = '- P5 SYSTEM startup recovery:'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = prefix + ' الاختبار الحقيقي محفوظ، وربط النطاقين صار يستخدم منظّم المعدّل الأصلي نفسه وفق المواصفة. فحوصه المصدرية ناجحة، والقياسات والمهلة وحجم البيانات ثابتة. النسخة السابقة نجحت بفحص التجهيز؛ النسخة الحالية تنتظر فحصها ثم قياس السبب الأصلي بعد تحرير تشغيل كلاودي.'
assert p.read_bytes() == raw
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for argv in (['git', 'diff', '--check'], ['git', 'add', '--', TEST, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'test: bind native SYSTEM causal actors to one original account governor'], ['git', 'push', 'origin', 'codex/p5-system-startup-recovery']):
    subprocess.run(argv, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
record = {'head': head, 'test_sha256': record['test_sha256'], 'proof_sha256': sha(proof.read_bytes()), 'native': 'UNRUN', 'source_fix': False}
(Q / 'SHARED_GOVERNOR_SOURCE_COMMIT.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print('SOURCE', head)
print('PROOF', record['proof_sha256'])
print('TEST', record['test_sha256'])
