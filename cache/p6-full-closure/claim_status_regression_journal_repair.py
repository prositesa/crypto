from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/affected-old-inputs-v1'
TARGET = BASE / 'failed13-journal-directory-v1'
NAME = 'tests/unit/brain/test_runtime.py'
RESULT = ROOT / '.cache/p6-coreold1/P6-R12-OLD18-REGRESSION26-4f24-result.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


assert git('rev-parse', 'HEAD') == '4f24ef2218914830da669f65460270d1326a52e3'
assert not git('status', '--porcelain')
assert sha(RESULT) == '91fbe9cffbe4cd8b5723b7b700b1fb378417c5e10bb804eaa5c8f5b6b0f27cba'
result = json.loads(RESULT.read_text(encoding='utf-8'))
report = result['summary']['steps']['pytest-B']['report']
assert report['outcomes'] == {'failed': 13, 'passed': 13}
assert result['qualified'] is False and result['before'] == result['after'] == []
assert result['log_sha256'] == 'e11ee29cbb3e236acd7d6cce19e8953512eda277f90c13d984f984552945de52'
selectors = list(dict.fromkeys(row['id'].split('[')[0] for row in report['failures']))
assert len(selectors) == 6 and all(value.startswith(NAME + '::') for value in selectors)
TARGET.mkdir()
(TARGET / 'before-test-runtime.py').write_bytes((WORK / NAME).read_bytes())
definitions = {n.name: n for n in ast.parse((WORK / NAME).read_text(encoding='utf-8')).body if isinstance(n, ast.FunctionDef)}
proof = []
for selector in selectors:
    function = definitions[selector.split('::')[1]]
    proof.append({'selector': selector, 'AST_sha256': hashlib.sha256(ast.dump(function, include_attributes=False).encode('utf-8')).hexdigest()})
value = {
    'state': 'ROOT_FAILED13_JOURNAL_FIXTURE_REPAIR_CLAIM_BEFORE_EDIT',
    'owner': 'ROOT01a187fc / p6_helper_runtime same author / win-naji',
    'base': git('rev-parse', 'HEAD'), 'PR': 70, 'write_scope': {NAME: proof},
    'actual_first_native': {'source': '4f24ef2218914830da669f65460270d1326a52e3', 'tracked': 2029,
        'zip': '539835e02fb995ed70bd771bf0ca0e5909d884aecff292432dd4cb6b58db8dae',
        'result_sha256': sha(RESULT), 'raw_sha256': result['log_sha256'], 'outcomes': report['outcomes'],
        'source_ZIP_image_before_after_held': True, 'zero_other_skip_deselect': True},
    'cause': 'All13 fail in BrainJournal.open(tmp_path), BEFORE owner/runtime/activation or new owned_runtime body. New owned_status_files fixture already created tmp_path/owned-status-context-DATA. Journal._restore enumerates every child and _name_day rejects non-journal names. No production defect or poisoned activation was demonstrated; earlier activation hypothesis explicitly disproved.',
    'repair': 'ONLY six failed function bodies: create a new empty owned tmp_path/journal child with mode0700, pass that child to existing BrainJournal.open. Context/settings remain siblings under tmp_path. No helper/fixture/shared-default/production/grant/threshold/import/parameter/oldassert/Clock/canary/activation changes. Preserve unknown filesystem paths by refusal; no delete/rename/migration or Journal relaxation.',
    'checks': 'Allother old definitions and entire original six function AST held after normalizing ONLY new path creation statements and Journal.open first argument; all old assertions/decorators/params unchanged. Ruff no-cache/format/lockedstrictmypy +immutable READY/sourcecopy. No native/Git/HANDOFF/newagent by author.',
    'native_next': 'Root freeze exact source and run six whole functions/13 previously failed cases ONLY. Prior13PASS in other files retained only after full input/AST/unchanged imported helper bridge and same integrated review, never fresh26/39. Keep first91fb RED. Manualclassification/SI925/SIZE actual split/coupledproducers/Core1001/target/P0/fullgates/phase/merge/release/deployOPEN.',
    'effective_scope': 'Existing claim7933/AMENDMENT0b4f approved R12/currentSTATUS; this is a concrete test-isolation repair, not new capability or production mutation.'
}
(TARGET / 'CLAIM.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
pin = sha(TARGET / 'CLAIM.json')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 R12 Core STATUS CURRENT'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT first frozen18selector26-case nativeB and same integrated review (p7 ACTIVE), no acceptance before actual result.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'FIRST18selector26 native on4f24/2029/ZIP539835e0 is RED13PASS13FAIL result91fbe9cf/rawe11ee29c, noother/skip/deselect/sourceZIPimageheld. All13 runtime cases fail in Journal.open BEFORE body because new status fixture created a foreign context dirname inside its journal root; earlier activation hypothesis disproved. NEWnarrowfailed13 claim' + pin[:12] + ' BEFOREedit authorACTIVE onlysixfunctions: fresh empty0700 journal child, context/settings siblings; alloldasserts/defaults/params/production held. NEXT immutable repairREADY -> Root frozenfailed13 ONLY -> exact prior13 input bridge + same integrated review. First26 remainsRED/notfresh26 or39.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT frozen firstnative26 -> same integrated review p7ACTIVE; no old26/newtransport or codec replay.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Firstnative26 RED13P13F91fb/rawe11e: fixturecontext dircollideswith Journal.open, beforebody. Failed13 narrowclaim' + pin[:12] + ' authorACTIVE/sixfunctions/new0700journalchildonly; NEXT failed13 native + prior13 actualbridge/integratedreview. No newtransport/codec/priorpassing replay.')
prefix = '- 2026-10-30 (ROOT الحالي'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = '- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): SI5 مندمجة؛ المتبقي من الخامسة للسادسة ربط الميثاق والأذونات SI7 والتصدير المؤكد وتسلسل قاعدة البيانات SI9. تشغيل الاختبارات القديمة26 انتهى13نجاحًا و13فشلًا: إعداد الاختبار وضع مجلد بيانات داخل مجلد السجل فرفضه السجل قبل إنشاء المحرك. الإصلاح محدد بعزل سجل الاختبار في مجلد0700 مستقل وإعادة الحالات الفاشلة فقط، مع حفظ الفشل الأصلي. السادسة مفتوحة؛ ربط التشغيل والبوابات والمراجعة وتقسيم SIZE والإصدار والنشر وقبول الراوتر متبقية.'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): preserve regression RED and claim isolated journal fixtures'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'claim_sha256': pin, 'head': git('rev-parse', 'HEAD'), 'selectors': selectors}))
