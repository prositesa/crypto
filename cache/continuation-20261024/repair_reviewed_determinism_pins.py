from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
cache = root / '.cache/continuation-20261024/integrated-arm-determinism'
review = json.loads((cache / 'semantic-review.json').read_text(encoding='utf-8'))
assert review['status'] == 'SEMANTIC_GOLDEN_UPDATE_JUSTIFIED_BY_H2_COUNT_FIX_READ_ONLY_REVIEW_CLOSED'
assert review['whitelist_complete'] and review['candidate_literal_count'] == 10
path = tree / 'tests/unit/risk/test_determinism.py'
original = path.read_bytes()
backup = cache / 'test_determinism.before-pin-repair.py'
assert not backup.exists()
backup.write_bytes(original)
text = original.decode('utf-8')
for change in review['candidate_hash_literals_only']:
    assert change['field'] in {'answer', 'record', 'verdict_hash', 'approval_hash', 'record_hash'}
    assert len(change['old_literal']) == len(change['candidate_literal']) == 64
    assert text.count(change['old_literal']) == 1
    text = text.replace(change['old_literal'], change['candidate_literal'], 1)
old = 'from trader_domain.risk_codes import RiskCode\n'
assert text.count(old) == 1
text = text.replace(old, 'from trader_domain.risk_book import ScopeKind\n' + old, 1)
old = '    assert answer.verdict.approved_quantity == D(15)\n    assert verify_approval(*case, answer)\n'
new = '''    assert answer.verdict.approved_quantity == D(15)
    # RK-S4b counts the held ETH/XRP instruments plus the new BTC once, not 2 + quantity15.
    # These literal values justify the H2 reporting correction before any pinned hash check.
    (count,) = (
        row
        for row in answer.verdict.utilization
        if row.code is RiskCode.LIMIT_OPEN_POSITIONS and row.binding_scope is ScopeKind.VENUE
    )
    assert count.limit == D(6)
    assert count.used == D(3)
    assert count.headroom_after == D(3)
    assert verify_approval(*case, answer)
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
old = 'assertion that checks it: the record body hash and the verdict hash are also recomputed with the\nstandard library\'s json and hashlib.\n'
new = old + '''
H2 correction (2026-10-24, RK-S4b): the VENUE open-position utilization reports three instruments
(held ETH/XRP plus new BTC), limit six and headroom three. The old row reported quantity15 as
15 positions, giving used17/headroom-11. Only those two numeric leaves and their dependent answer,
approval, verdict and record hashes changed; inputs, policy and derived hashes remain pinned.
An independent old/new JSON leaf comparison and the existing H2 count oracle justified the ten
updated literals. Original literals stay in Git; assertions below check literal3/6/3 before hashes.
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
path.write_text(text, encoding='utf-8', newline='\n')
receipt = {'status': 'JUSTIFIED_PIN_REPAIR_AWAITING_REVIEW_AND_NATIVE_CHECKS', 'test': str(path),
           'before_sha256': hashlib.sha256(original).hexdigest(), 'after_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
           'literal_updates': review['candidate_hash_literals_only'], 'preserved_pin_fields': ['inputs_hash', 'policy_hash', 'derived_hash'],
           'independent_numeric_oracle': {'limit': '6', 'used': '3', 'headroom_after': '3'},
           'authority_receipt_sha256': hashlib.sha256((cache / 'semantic-review.json').read_bytes()).hexdigest(),
           'production_files_edited': 0}
(cache / 'pin-repair.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: value for key, value in receipt.items() if key != 'literal_updates'}))
