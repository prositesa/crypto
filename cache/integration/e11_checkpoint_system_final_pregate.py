import ast
import hashlib
import json
import shlex
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1'
SOURCE = 'ea4feb3d7d7236cca68a3b7677833b1e5c3ca362'
TEST = 'tests/unit/service/test_system_startup_recovery.py'
SELECTOR = TEST + '::test_original_system_resume_keeps_core_loop_live_while_full_writer_is_held'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

out = Q / 'FINAL_PREPARATION_CHECKPOINT.json'
assert not out.exists()
assert git('rev-parse', 'HEAD').decode().strip() == SOURCE
assert not git('status', '--porcelain')
receipt_path = Q / 'SHARED_GOVERNOR_DEFAULT_PREGATE_RECEIPT.json'
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['exit'] == 0 and receipt['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert receipt['before']['head'] == receipt['after']['head'] == SOURCE
scope_path = Q / 'PRINTED_ALL_OWNER_AFFECTED_LEG_SHARED_GOVERNOR.txt'
args = shlex.split(scope_path.read_text(encoding='utf-8'))
cover = [a for a in args if a == 'tests' or (a.startswith('tests/') and (TEST == a or TEST.startswith(a.rstrip('/') + '/')))]
assert 'tests/unit/service' in cover
test_sha = sha((W / TEST).read_bytes())
assert test_sha == '7468d94480427b41e986647c36d12eef18a44019ef6511696e804b04427b4256'
tree = ast.parse((W / TEST).read_text(encoding='utf-8'))
assert any(isinstance(n, ast.FunctionDef) and n.name == SELECTOR.split('::')[1] for n in tree.body)
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('e11_takeover / Root coordinator / win-naji; TEST-ONLY original SYSTEM causal sourceEA4 CLEAN/PUSHED, NO productfix/native. Final actual DEFAULT current-main pregateGREEN9d743ac4 on cleanEA4/treebc1a/2499/index073b/tool8e8e held beforeAFTER/base9b2e/originmain802f; printedallowner148 scope saved and covers NEW test via tests/unit/service, affectedlegUNRUN. Newtest7468 wholecaseAST522 exact2s/20000/assertions/cleanup; ONE original account Governor shared by TWO actual native scope actors/SystemLedger nativejournal BEFOREbind/seal. RealSystemClock/originalretainedfactory/actualTask users, no fake actors or postbindmutation. Engine6b9085/OMSd37/products/oldtests/packages byteexactb9. Initialstaticrefusals/historical522green20955/sharedfixtureproof46b7 all preserved. Evidence Q/system-startup-recovery-v1/FINAL_PREPARATION_CHECKPOINT.json +SHARED_GOVERNOR_DEFAULT_PREGATE_RECEIPT.json. Rootnonauthor preparation review pending; next actual ORIGINAL diagnostic only AFTERexclusiveTRAIN7release and explicit Rootdispatch. Laterexplicitnativeport proposal preserveslegacySettlement; implementation requires actualcausalresult+lease. No fullH5/methodmove waiver. Allnative/allowner/whole/train/MAIN/router/full5-6 OPEN.')
for prefix in ('- **P5 SYSTEM startup recovery CURRENT:**', '| P5 SYSTEM startup recovery |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / win-naji | ' + state + ' |'
prefix = '- P5 SYSTEM startup recovery:'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = prefix + ' اختبار السبب بالساعة الحقيقية و٢٠ألف سجل وربط المنفذين الأصلي محفوظ، وفحص التجهيز الحالي ناجح على مصدر نظيف وثابت. باقي مراجعة التحضير والقياس الفعلي بعد تحرير تشغيل كلاودي؛ المحرك الأصلي دون تعديل وإغلاق ٥ و٦ ما زال مفتوحًا.'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for argv in (['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: record clean original SYSTEM causal preparation pregate'], ['git', 'push', 'origin', 'codex/p5-system-startup-recovery']):
    subprocess.run(argv, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
assert git('diff', '--name-only', SOURCE, head).decode().splitlines() == ['docs/HANDOFF.md']
record = {'utc': datetime.now(timezone.utc).isoformat(), 'head': head, 'static_source_head': SOURCE, 'delta_from_static_source': ['docs/HANDOFF.md'], 'source_tests_config_packages_grants': 'ALL BYTE EXACT EA4', 'test_sha256': test_sha, 'selector': SELECTOR, 'pregate_receipt_sha256': sha(receipt_path.read_bytes()), 'printed_affected_scope': str(scope_path), 'new_test_covered_by': cover, 'nonauthor_review': 'PENDING_ROOT', 'native': 'UNRUN / no native permitted while TRAIN7 exclusive', 'original_cause': 'UNMEASURED / this is preparation only', 'source_fix': False, 'phase5_6': 'OPEN'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
runner = R / '_wf/claude-85437152/run_with_receipt.py'
label = 'E11-SYSTEM-ORIGINAL-' + head[:8].upper()
command = ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(runner), str(W), label, 'pytest', '--leg', 'A', '--label', label, '--', SELECTOR]
dispatch = {'status': 'PROPOSAL_ONLY_NOT_DISPATCHED_REQUIRES_ROOT_REVIEW_AND_NATIVE_RELEASE', 'expected_clean_head': head, 'static_source_head': SOURCE, 'command': command, 'caller_sha256': sha(runner.read_bytes()), 'gate_script_sha256': sha((W / 'scripts/linux_gate.py').read_bytes()), 'test_sha256': test_sha, 'literal_selector_ast_checked': True, 'reserved_parametrize_request': 'NONE; no parametrize decorators in new module', 'expected_subject_failure_if_reached': 'Core SYSTEM recovery waited on held Writer', 'limits': 'Setup/binding/type/seed/collection/timeout failure before the subject is not proof. Preserve original expected failure/result/source receipts; no change until actual cause. Diagnostic not whole/all-owner/merge acceptance. Linked .git metadata snapshot caveat from previous original823 retained; no new exactpack launch manifest fabricated.'}
(Q / 'PREPARED_ORIGINAL_DIAGNOSTIC_COMMAND.json').write_text(json.dumps(dispatch, indent=2) + '\n', encoding='utf-8')
print('FINAL_CHECKPOINT', head)
print('PROOF', sha(out.read_bytes()))
print('DIAGNOSTIC_PROPOSAL', label)
