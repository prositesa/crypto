from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/affected-old-inputs-v1'
READY = BASE / 'author-ready-v2/READY.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


assert sha(READY) == '97ee1199b54268e9e60759aa6654605db59a479ecd9bd73ccf4b789a59f2ac62'
ready = json.loads(READY.read_text(encoding='utf-8'))
assert ready['functions'] == 18 and ready['literal_cases'] == 26
assert ready['changed_functions'] == 10 and ready['changed_cases'] == 18
for name, pin in {**ready['source_pins'], **ready['readonly_pins']}.items():
    assert sha(WORK / name) == pin, name
for name, pin in ready['artifacts'].items():
    assert sha(READY.parent / name) == pin, name
assert git('rev-parse', '--short=9', 'HEAD') == 'd31d936f7'
assert not git('diff', '--cached', '--name-only')
actual = {line[3:] for line in subprocess.check_output(['git', 'status', '--porcelain'], cwd=WORK, encoding='utf-8').splitlines()}
assert actual == {
    'tests/unit/brain/test_admin_accounts.py', 'tests/unit/brain/test_runtime.py',
    'tests/unit/service/test_brain_account_status.py', 'tests/unit/service/brain_status_fixture.py'
}, actual
adoption = BASE / 'ROOT-source-adoption-v2.json'
assert not adoption.exists()
adoption.write_text(json.dumps({
    'state': 'ROOT_ADOPTS_ACTUAL_OLD_INPUT18_SOURCE_STATIC_ONLY_NATIVE26_UNRUN',
    'base': git('rev-parse', 'HEAD'), 'READY_sha256': sha(READY),
    'claim': ready['claim_sha256'], 'amendment': ready['amendment_sha256'],
    'source_pins': ready['source_pins'], 'readonly_pins': ready['readonly_pins'],
    'all_artifact_sha256_held': True, 'literal_functions': 18, 'literal_cases': 26,
    'source': 'Genuine current protected STATUS pipeline; old default helpers AST held, only ten concrete test function inputs changed. Eight selected old functions AST held but production inputs changed so first native qualification still required.',
    'assertions': 'All original assertions except exactly two approved stronger closed5 bound count/correlation predicates; no reduced params/budgets/skips/fake completion. Added target gen0 preserved, actual activation only originally active scenarios.',
    'retained': 'Partial source-edit/static/Ruff/proof-getter stops and author-ready-v1 remain unqualified; sourcev2 is immutable. Newtransport36RED/fresh10PASS+prior26bridge andcodec133 remain on their exact original sources, not replayed or re-counted as this26.',
    'next': 'Root committed Git freeze and first affected18selector26 nativeB, then same integrated source/input/result review; old cycle/pool transitive files not qualified merely by unchanged AST. SIZE actual split/classifier/SI925/coupledFactory/Runner/SBox/Root/Core1001/target/P0/gates/phase/merge/release/deployOPEN.'
}, indent=2) + '\n', encoding='utf-8')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
at = [i for i, line in enumerate(lines) if line.startswith('- **P6 R12 Core STATUS CURRENT')]
assert len(at) == 1
old = 'CURRENT regression author p6_helper_runtime ACTIVE under affected-old-inputs-v1 claim7933c5b0 and AMENDMENT1 0b4f822f:'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'CURRENT regression source now adopted in THIS commit under affected-old-inputs-v1 claim7933c5b0 and AMENDMENT1 0b4f822f, immutable READY97ee1199/ROOT-source-adoption-v2; statics Ruff/format/strictmypy GREEN/all pins and artifact hashes held:')
old = 'NEXT immutable READY, Root frozen affected native scope and same integrated review.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Source admin6fcd6804/runtime-testc62aca52/status-test1a87a584/NEWhelperf6585469; refreshf6f655ac unchanged. Ten functions/18cases changed, other8functions/8cases AST held; all other definitions/assertions/default helpers exact. Original edit/Ruff/overbroad fixed-budget getter-proof stops preserved, v1 never READY. NEXT first frozen18selector26-case nativeB and same integrated review (p7 ACTIVE), no acceptance before actual result.')
at = [i for i, line in enumerate(lines) if line.startswith('| P6 R12 protected Core STATUS intent |')]
assert len(at) == 1
old = 'Effective18 old-input selectors now authorACTIVE claim7933/AMENDMENT0b4f, genuine opt-in setup only; NEXT frozen READY -> Root native affected scope -> integrated review.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Effective18 old-input selectors/26cases source adopted READY97ee under claim7933/AMENDMENT0b4f; source pins6fcd/c62a/1a87/f658, prod/defaults/oldasserts held except two stronger checks. NEXT frozen firstnative26 -> same integrated review p7ACTIVE; no old26/newtransport or codec replay.')
prefix = '- 2026-10-30 (ROOT الحالي'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = '- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): SI5 مندمجة ومستوردة. اعتماد الخامسة المتبقي للسادسة هو استكمال وربط الميثاق والأذونات SI7 والتصدير المؤكد وتسلسل قاعدة البيانات SI9. نجحت الحالات العشر الجديدة المتأثرة بالإصلاح؛ وأصبح إعداد18 اختبارًا قديمًا متأثرًا جاهزًا بالمراجعات الثابتة، لكنه يحتاج تشغيل26 حالة فعلية. لم تُغلق السادسة؛ ربط التشغيل والبوابات والمراجعة وتقسيم SIZE والإصدار والنشر وقبول الراوتر متبقية.'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', *sorted(actual), 'docs/HANDOFF.md'], ['commit', '-m', 'test(p6): use genuine current STATUS prerequisites in regression cases'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'head': git('rev-parse', 'HEAD'), 'adoption_sha256': sha(adoption)}))
