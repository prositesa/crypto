from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-read-data'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-read-v1/read-data-contract-v1'
proof = Q / 'SOURCE_PROOF_E11.json'
body = json.loads(proof.read_text(encoding='utf-8'))
proof_sha = hashlib.sha256(proof.read_bytes()).hexdigest()
for name, record in body['source'].items():
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == record['after_sha256']
test = body['new_whole_test']
assert hashlib.sha256((W / test['path']).read_bytes()).hexdigest() == test['sha256']
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == body['pre_code_claim_head']
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
old_now = next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT NATIVE_READ_DATA '))
new_now = (
    'E11 / e11_takeover / win-naji CURRENT NATIVE_READ_DATA SOURCE_FROZEN_STATIC3_GREEN_NATIVE7_UNRUN. '
    f'Source proof {proof_sha} qualifies exact two leased nodes from base a07aa3a90591dfba68bc38134966cf13c9d7076c / pre-code claim3ea2c932. '
    'Work.check keeps one original Root capture after all original owner/config/Clock checks, READ-only five-finance-part comparison and forbids accounted READ; every nonREAD remains full-Root strict. '
    'observe_native_read authenticates original returned proof/Task/epoch/record/deadline then leaves volatile-stale observation ABSENT; no rebase/current CFG or ENTRY grant. '
    'New whole test has seven genuine native cases: original GR1/S9/ACTIVE + held actual Writer and genuine Clock.invalidate/native market bind; stable CFG ACTIVE versus volatile Source2 DATA/no observation, finance/pubcut/copied return/Task/owner/backend/epoch/deadline/accounted READ refusals and genuine STATE full-Root refusal. '
    'Ruff/format/strict mypy3 GREEN; whole two-module and clause inverse exact, all2533 other original files byte-exact including original tests/Runtime/Store/Engine/Plans/finance/clock. '
    'Initial test lint/type/proof-selector preparation failures corrected before native and preserved in evidence. Normal sync20164 LOCK_HELD, no override/mirror claim. '
    'Existing AGENTS lesson29 extended in same fix. Next current default PG on clean frozen head + Root ONE integrated review/native seven. '
    'Native7 UNRUN, original23d RED and final genuine ACTIVE oracle remain OPEN; no old7/44/104 replay, native/deploy/phase clearance or author native. '
    'Temporary codex/p5-paper-read-data feeds SAME149/164; UID JOURNAL separate-node branch and Root Operating risk.inputs remain disjoint.'
)
assert text.count(old_now) == 1
text = text.replace(old_now, new_now, 1)
old_row = next(line for line in text.splitlines() if line.startswith('| P5 native PAPER committed READ DATA boundary |'))
new_row = (
    '| P5 native PAPER committed READ DATA boundary | E11 source / Root contract+review+native / win-naji | '
    f'SOURCE_FROZEN proof{proof_sha[:8]}; exact2nodes + new7 genuine cases UNRUN; Ruff/format/strict mypy3 GREEN, whole module/clause inverse EXACT, other2533 files byte-exact. '
    'Committed DATA separated from current CFG grant; original finance/pubcut/return/Task/deadline/nonREAD custody strict. '
    'Current PG and ONE Root review/native next; original final ACTIVE/ENTRY/default/full gates OPEN. |'
)
assert text.count(old_row) == 1
text = text.replace(old_row, new_row, 1)
old_summary = next(line for line in text.splitlines() if line.startswith('- E11 يبدأ إصلاح حدود قراءة PAPER'))
text = text.replace(old_summary,
    '- اكتمل تعديل مصدر قراءة PAPER في موضعين، ونجحت فحوص التنسيق والأنواع. سبعة ضوابط فعلية جاهزة للفحص المنسّق: بيانات السجل تبقى قابلة للقراءة عند تغيّر السوق أو الساعة وحدهما، دون منح إثبات إعداد قديم أو صلاحية أمر. مراجعة الدفعة والفحص الفعلي والقبول الكامل باقية.', 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
checks = {
    'grade': 'SOURCE_STATIC_ONLY_NATIVE_ALL7_UNRUN',
    'commands': [
        {'command': 'python -m ruff check src/trader/risk/native_paper.py src/trader/risk/paper_config.py tests/unit/service/test_native_paper_read_data.py', 'exit': 0, 'observed_output': 'All checks passed!'},
        {'command': 'python -m ruff format --check [same three files]', 'exit': 0, 'observed_output': '3 files already formatted'},
        {'command': 'MYPYPATH=<actual W>/src python -m mypy --strict [same three files]', 'exit': 0, 'observed_output': 'Success: no issues found in 3 source files'},
        {'command': 'python -I -X utf8 prove_read_data_source_e11.py', 'exit': 0, 'proof_sha256': proof_sha},
    ],
    'source_hashes': {name: record['after_sha256'] for name, record in body['source'].items()},
    'test_sha256': test['sha256'],
    'no_product_or_test_import_or_execution': True,
}
(Q / 'SOURCE_STATIC_CHECKS_E11.json').write_text(json.dumps(checks, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'proof_sha256': proof_sha, 'test_sha256': test['sha256'], 'native': 'ALL7_UNRUN'}))
