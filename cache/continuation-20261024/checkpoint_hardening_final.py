from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-p4-hardening'
cache = root / '.cache/continuation-20261024/hardening-recovery'
audit_path = cache / 'union-audit.json'
assert audit_path.exists(), 'Wait for independent raw-XML union audit.'
audit = json.loads(audit_path.read_text(encoding='utf-8'))
assert audit['status'] == 'FOCUSED_WINDOWS_UNION_VERIFIED_LINUX_PENDING'
assert audit['distinct_cases'] == 755 and audit['final_outcomes'] == {'passed': 755}
assert audit['issues'] == []
h1 = json.loads((cache / 'H1/result.json').read_text(encoding='utf-8'))
h2 = json.loads((cache / 'H2/final-verification.json').read_text(encoding='utf-8'))
assert 'engine never calls verifier' not in h2['independence']
pins = dict(h2['hashes'])
pins.update(h1['identity']['owned_file_pins'])
assert len(pins) == 8
for path, pin in pins.items():
    assert hashlib.sha256((tree / path).read_bytes()).hexdigest() == pin, path
review = cache / 'shared/H1-independent-review.json'
assert review.exists(), 'Wait for independent H1 exact-source review.'
for folder in (root, tree):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--quiet', '--', 'docs/HANDOFF.md'], cwd=folder, check=True)
text = (root / 'docs/HANDOFF.md').read_text(encoding='utf-8')
old = '''  استُعيدت رقع H1/H2 غير المدمجة: أُصلحت25 حالة فشل فعلية؛ H1 نجح في64 حالة مركزة.
  كشف التوافق6 حالات لتقريب تكلفة الرصيد في H2؛ إصلاحها قيد العمل، والفرع غير معتمد.'''
new = '''  استُكملت رقع H1/H2 المحفوظة وأُغلقت عيوبها:755 حالة Windows متميزة ناجحة باتحاد
  الفحوص المتأثرة والنتائج السابقة غير المتأثرة، دون احتساب الإعادات. أول فحص Linux
  للفرع الجديد تالٍ؛ البوابات الكاملة وARM واعتماد المرحلة ما زالت مفتوحة.'''
assert text.count(old) == 1
text = text.replace(old, new)
marker = '## Now (latest checkpoint first; assistant/session ownership is on the work board)\n'
block = '''
- 2026-10-24, Codex 01a16a93 / win-naji: H1/H2 recovery SOURCE FROZEN, focused Windows
  GREEN; full Linux/phase acceptance OPEN. Original stopped hard/base/H1/H2 source and tests
  reused selectively after actual frozen baseline25assertion FAIL, no regeneration or lost work.
  Guards now reject other same-InstrumentKey pending/reserved legs for ADD/widening and require
  a sole replacement target with no held/reserved leg; independent verifier enforces the same.
  Prior-UTC-day restored state stays UNRESTORED until native current-day reconstruction.
  Recovered arithmetic covers actual worst MARKET-to-LIMIT price, RK55 quantity, RK54 order,
  lowest leverage/exact cap uses, open-position count, profit-lock stops and FAST whole loss.
  Completed saved partial's exact-unit migration without losing newer PUBLIC provenance.
  Compatibility exposed6real saved pool underfills; a new native COIN-M counterexample also
  failed before repair. PoolCost now rounds WHOLE margin once in its asset then converts,
  adds exact fee, inverts monotone cost on native quantity grid and reports that actual use.
  Both bounded independent source reviews CLOSED; no gate/default/limit/ledger relaxation.
  Windows union755 DISTINCT =64H1 +386H2 +305shared, confirmed from actual raw XML identities
  in hardening-recovery/union-audit.json. H1pool22, cleanup20, H2pool8/fixture1 and shared5
  rechecks add ZERO duplicate credit. Unaffected42H1,361H2 and300shared results reused.
  Scoped Ruff/format/mypy6source+2testfiles PASS. Preserve every original RED/INFRA; fixture
  repair changed only synthetic tick for price3, not spread policy or financial assertions.
  All8key source/test pins in hardening-recovery/{result.json,union-audit.json}; raw evidence
  remains canonical cache mirrored through sync-state. Source only in codex/p4-hardening-recovery;
  original canonical source and6existing gate jobs/archives unchanged. User merges main.
  NEXT commit/push draft PR, archive this source and run first focused Linux B on changed risk
  kernels, guard/state/evaluation/verifier cases and architecture; full authoritative gate/ARM
  remain required. Read actual result files before starting anything; no duplicate campaigns.
'''
assert text.count(marker) == 1
text = text.replace(marker, marker + block)
text = text.replace('hardening recovery UPDATE, not a phase acceptance.', 'initial hardening baseline checkpoint (superseded by the source-frozen entry above).', 1)
old = '| P4 H1/H2 stopped hardening recovery | win-naji; Codex01a16a93 ROOT + handoff_audit/H1 + kr4_review/H2; codex/p4-hardening-recovery | Claim f6424c666 before source edits; disjoint ownership in Now. H1 focused64PASS; H2new11PASS; saved pool rounding defect has6existing compatibility failures, repair/review ACTIVE. No phase acceptance; canonical gate sources unchanged. |'
new = '| P4 H1/H2 stopped hardening recovery | win-naji; Codex01a16a93 ROOT + handoff_audit/H1 + kr4_review/H2; codex/p4-hardening-recovery | Claim f6424c666 before source edits. SOURCE FROZEN; independent reviews CLOSED; Windows755distinct causal union, scoped toolsPASS. First focused Linux next; full gate/ARM/phase acceptance OPEN. Canonical gate sources unchanged; user merges main. |'
assert text.count(old) == 1
text = text.replace(old, new)
for folder in (root, tree):
    (folder / 'docs/HANDOFF.md').write_text(text, encoding='utf-8', newline='\n')
receipt = {'status': 'FOCUSED_WINDOWS_GREEN_LINUX_PENDING', 'branch': 'codex/p4-hardening-recovery',
           'base_claim_commit': 'f6424c666da69ef8b39bfb40fa7799dfc5b1d755',
           'key_pins': pins, 'unique_causal_union': 755,
           'composition': {'H1': 64, 'H2': 386, 'shared': 305},
           'independent_union_audit_sha256': hashlib.sha256(audit_path.read_bytes()).hexdigest(),
           'review_receipts': ['H1/pool-model-review.json', 'shared/H1-independent-review.json'],
           'shared_static_commands_observed_pass': [
               'ruff check src/trader_domain/risk_evaluate.py src/trader_domain/risk_verify.py',
               'ruff format --check src/trader_domain/risk_evaluate.py src/trader_domain/risk_verify.py',
               'mypy --follow-imports=silent src/trader_domain/risk_evaluate.py src/trader_domain/risk_verify.py'],
           'infra_not_passes': ['H1 original sandbox timeout', 'shared five-node filename hashing pre-spawn failure'],
           'authoritative_gate': 'PENDING', 'arm64': 'PENDING', 'main_merge': 'USER_ONLY'}
(cache / 'result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
(cache.parent / 'hardening-source-commit.txt').write_text('fix: recover risk hardening and exact whole-order pool caps\n', encoding='utf-8')
(cache.parent / 'hardening-final-docs-commit.txt').write_text('docs: checkpoint completed focused hardening recovery\n', encoding='utf-8')
(cache.parent / 'hardening-pr-body.txt').write_text('''Depends on #4; the user merges into main.

Saved H1/H2 hardening changes were unfinished and absent from the active source. This recovers them after reproducing25 assertion failures: same-instrument pending-leg guards and independent verification, fail-closed prior-day restore, exact sizing/leverage/cap arithmetic, and the actual MARKET-to-LIMIT execution price.

Compatibility checks exposed an additional whole-order pool-rounding defect. Pool caps now round native margin once, add the exact fee, choose the largest feasible grid quantity and report the actual rounded cash use. Existing limits, defaults, ledger and gate budgets remain unchanged.

Validation:755 distinct focused Windows cases by raw-XML union, with unaffected results reused and no duplicate recheck credit; scoped Ruff/format/mypy pass. Two bounded independent reviews are closed. Original RED/INFRA results and source pins are preserved in the canonical shared cache. The first source-pinned Linux check is next; full Linux/ARM and phase acceptance remain pending. See docs/HANDOFF.md for exact evidence and next step.
''', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'key_pins': pins, 'union': 755}, indent=2))
