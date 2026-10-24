"""Prepare a reviewed literal-golden proposal in cache only; no tracked edits."""
from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED/source'
OUT = Path(__file__).resolve().parent
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
relative = 'tests/unit/risk/test_r10_record_golden.py'
fixture_relative = 'tests/fixtures/risk/r10-approved-check-v1.json'
old_path = SOURCE / fixture_relative
old_bytes = old_path.read_bytes()
old = json.loads(old_bytes)
actual_bytes = (OUT / 'actual-current.json').read_bytes()
actual = json.loads(actual_bytes)
candidate = copy.deepcopy(old)
row = candidate['verdict']['utilization'][12]
assert row == {'binding_scope': 'VENUE', 'code': 'RISK.LIMIT_OPEN_POSITIONS',
               'headroom_after': '5.999', 'limit': '6', 'used': '0.001'}
row['used'], row['headroom_after'] = '1', '5'
candidate.pop('record_hash')
body = json.dumps(candidate, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')
candidate['record_hash'] = hashlib.sha256(body).hexdigest()
candidate_bytes = json.dumps(candidate, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')
assert candidate_bytes == actual_bytes
assert len(candidate_bytes) == 4007
(OUT / 'r10-approved-check-v2.proposed.json').write_bytes(candidate_bytes)
original = (SOURCE / relative).read_text(encoding='utf8')
proposed = original.replace(
    'The fixture edition is v1, engine p4-r10, at the literal times below. It uses\n',
    'The fixture editions are v1 and v2, engine p4-r10, at the literal times below.\n'
    'The legacy v1 bytes remain pinned and readable. Edition v2 changes only the\n'
    'open-position utilization report to RK-S4b instrument counts (H2): one new\n'
    'symbol uses one of six slots, regardless of its 0.001 order quantity. It uses\n')
proposed = proposed.replace('import json\n', 'import json\nfrom decimal import Decimal\n')
proposed = proposed.replace('from tests.unit.risk.engine_support', 'import pytest\n\nfrom tests.unit.risk.engine_support', 1)
proposed = proposed.replace('from trader_domain.risk_intent import TradeIntent', 'from trader_domain.risk_codes import RiskCode\nfrom trader_domain.risk_intent import TradeIntent')
proposed = proposed.replace('from trader_domain.risk_records import RiskCheckRecord', 'from trader_domain.risk_records import RiskCheckRecord\nfrom trader_domain.risk_book import ScopeKind')
proposed = proposed.replace('FIXTURE: Final = Path(__file__).resolve().parents[2] / "fixtures/risk/r10-approved-check-v1.json"',
    'LEGACY_FIXTURE: Final = Path(__file__).resolve().parents[2] / "fixtures/risk/r10-approved-check-v1.json"\n'
    'FIXTURE: Final = Path(__file__).resolve().parents[2] / "fixtures/risk/r10-approved-check-v2.json"')
old_file = hashlib.sha256(old_bytes).hexdigest()
new_file = hashlib.sha256(candidate_bytes).hexdigest()
old_body, new_body = old['record_hash'], candidate['record_hash']
proposed = proposed.replace(f'FILE_SHA256: Final = "{old_file}"', f'LEGACY_FILE_SHA256: Final = "{old_file}"\nFILE_SHA256: Final = "{new_file}"')
proposed = proposed.replace(f'BODY_SHA256: Final = "{old_body}"', f'LEGACY_BODY_SHA256: Final = "{old_body}"\nBODY_SHA256: Final = "{new_body}"')
proposed = proposed.replace(
    'def test_literal_golden_has_independently_pinned_file_and_record_body_hashes() -> None:\n    raw = FIXTURE.read_bytes()\n',
    '@pytest.mark.parametrize(\n'
    '    ("fixture", "file_hash", "body_hash", "file_size"),\n'
    '    [(LEGACY_FIXTURE, LEGACY_FILE_SHA256, LEGACY_BODY_SHA256, 4015),\n'
    '     (FIXTURE, FILE_SHA256, BODY_SHA256, 4007)],\n'
    '    ids=("v1-legacy-quantity-report", "v2-distinct-instrument-count"),\n'
    ')\n'
    'def test_literal_golden_has_independently_pinned_file_and_record_body_hashes(\n'
    '    fixture: Path, file_hash: str, body_hash: str, file_size: int\n'
    ') -> None:\n    raw = fixture.read_bytes()\n')
proposed = proposed.replace('assert len(raw) == 4015', 'assert len(raw) == file_size', 1)
proposed = proposed.replace('assert hashlib.sha256(raw).hexdigest() == FILE_SHA256', 'assert hashlib.sha256(raw).hexdigest() == file_hash', 1)
proposed = proposed.replace('assert body.pop("record_hash") == BODY_SHA256', 'assert body.pop("record_hash") == body_hash', 1)
proposed = proposed.replace('assert hashlib.sha256(encoded).hexdigest() == BODY_SHA256', 'assert hashlib.sha256(encoded).hexdigest() == body_hash', 1)
proposed = proposed.replace('    assert answer.verdict.policy_hash == POLICY_HASH\n',
    '    (count_use,) = (\n'
    '        row for row in answer.verdict.utilization\n'
    '        if row.code is RiskCode.LIMIT_OPEN_POSITIONS\n'
    '        and row.binding_scope is ScopeKind.VENUE\n'
    '    )\n'
    '    assert count_use.limit == Decimal(6)\n'
    '    assert count_use.used == Decimal(1)\n'
    '    assert count_use.headroom_after == Decimal(5)\n'
    '    assert answer.verdict.policy_hash == POLICY_HASH\n', 1)
proposed = proposed.replace(
    'def test_standalone_golden_reads_back_as_a_full_typed_intent_and_verdict() -> None:\n    raw = FIXTURE.read_bytes()\n',
    '@pytest.mark.parametrize(\n'
    '    ("fixture", "body_hash"),\n'
    '    [(LEGACY_FIXTURE, LEGACY_BODY_SHA256), (FIXTURE, BODY_SHA256)],\n'
    '    ids=("v1-legacy-quantity-report", "v2-distinct-instrument-count"),\n'
    ')\n'
    'def test_standalone_golden_reads_back_as_a_full_typed_intent_and_verdict(\n'
    '    fixture: Path, body_hash: str\n'
    ') -> None:\n    raw = fixture.read_bytes()\n')
last_start = proposed.index('def test_standalone_golden_reads_back')
proposed = proposed[:last_start] + proposed[last_start:].replace('== BODY_SHA256', '== body_hash')
ast.parse(proposed)
(OUT / 'test_r10_record_golden.proposed.py').write_text(proposed, encoding='utf8')
(OUT / 'proposal.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True), proposed.splitlines(True), fromfile='a/' + relative, tofile='b/' + relative)), encoding='utf8')
failures_path = ROOT / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED-COUNT/source/.cache/linux-gate/P4-INTEGRATED-COUNT/run-0001/failures.json'
failures = json.loads(failures_path.read_text(encoding='utf8'))
named = [row for row in failures['failures'] if row['id'] == relative + '::test_current_complete_approved_check_record_matches_every_literal_golden_byte']
receipt = {'status': 'CAUSAL_DIAGNOSIS_CLOSED_LITERAL_V2_PROPOSAL_ONLY_NO_TRACKED_EDITS',
           'source_head': 'b9096e80e6332ed7c37cd08ca5c6979001ea9a80',
           'finding': 'Stale complete-record golden reports quantity 0.001 as a count; H2 repaired RK-S4b instrument reporting to one. No financial approval value changed.',
           'spec': [{'path': 'docs/RISK_PORTFOLIO.md', 'line': 130, 'sha256': sha(SOURCE / 'docs/RISK_PORTFOLIO.md'), 'rule': 'RK-S4b: ENTER adds one symbol; ADD adds none'},
                    {'path': '.cache/p4-design/PLAN.md', 'line': 864, 'sha256': sha(ROOT / '.cache/p4-design/PLAN.md'), 'rule': 'position_count distinct symbols including positions/entries/reservations'}],
           'source_lineage': {'path': '.cache/continuation-20261024/hardening-recovery/shared/H2-shared.patch',
                              'sha256': sha(ROOT / '.cache/continuation-20261024/hardening-recovery/shared/H2-shared.patch'),
                              'change': 'Adds _cap_use count-special-case and replaces cap.unit_use*quantity in used/headroom reports.'},
           'baseline_failure_evidence': {'path': str(failures_path.relative_to(ROOT)), 'sha256': sha(failures_path), 'rows': named, 'new_pytest_runs': 0},
           'proof': {'native_probe': 'probe-receipt.json', 'full_leaf_diff': 'leaf-diff.json',
                     'only_nonhash_leaf_changes': ['$.verdict.utilization[12].used:0.001->1', '$.verdict.utilization[12].headroom_after:5.999->5'],
                     'stdlib_replacing_only_two_leaves_yields_exact_full_native_bytes': True,
                     'input_policy_derived_hashes_preserved': True, 'all_other_json_leaves_preserved': True,
                     'explicit_oracle': {'code': 'RISK.LIMIT_OPEN_POSITIONS', 'binding_scope': 'VENUE', 'limit': 6, 'used': 1, 'headroom_after': 5},
                     'approval': {'decision': actual['verdict']['decision'], 'quantity': actual['verdict']['approved_quantity'], 'notional_usd': actual['verdict']['approved_notional_usd']}},
           'proposed_paths': [relative, 'tests/fixtures/risk/r10-approved-check-v2.json'],
           'preserved_fixture': {'path': fixture_relative, 'bytes': len(old_bytes), 'sha256': old_file, 'record_hash': old_body},
           'new_literal_fixture': {'path': 'tests/fixtures/risk/r10-approved-check-v2.json', 'bytes': len(candidate_bytes), 'sha256': new_file, 'record_hash': new_body, 'newline': False},
           'test_plan': {'existing_file_node_count_before': 3, 'proposed_node_count': 5,
                         'preserve_legacy_literal_hash_and_typed_readback': True, 'current_compare_uses_literal_v2': True,
                         'explicit_count_oracle_before_hashes': True, 'expected_values_generated_at_test_runtime': False},
           'proposal_patch_sha256': sha(OUT / 'proposal.patch'), 'pending': ['Root claim extension and sync before edits', 'Root review of exact two-path proposal', 'Focused static and native Linux five nodes after source freeze'],
           'fresh_mutants': 0, 'source_edits': 0, 'git_mutations': 0}
(OUT / 'diagnosis.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + '\n', encoding='utf8')
print(json.dumps({'status': receipt['status'], 'baseline_failure_rows': len(named), 'fixture_v2': receipt['new_literal_fixture'], 'proposal_patch_sha256': receipt['proposal_patch_sha256']}))
