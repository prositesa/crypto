"""Cache-only semantic remapping proposals, not an executable mutation pack."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED/source'
partial = json.loads((HERE / 'catalogue.partial.json').read_text(encoding='utf8'))
rows = {row['id']: row for row in partial['mutations']}
proposals = []
def add(key, path, old, new, reason, scope=None, kind='REFACTORED_SAME_OBLIGATION'):
    original = rows[key]
    text = (SOURCE / path).read_text(encoding='utf8')
    proposals.append({'id': key, 'original_path': original['path'], 'original_anchor_matches': original['preparation']['original_anchor_matches'],
                      'path': path, 'base_sha256': hashlib.sha256((SOURCE / path).read_bytes()).hexdigest(),
                      'application': {'kind': 'scoped_replace', 'scope': scope, 'old': old, 'new': new, 'expected_matches': 1},
                      'whole_file_current_matches': text.count(old), 'semantic_mapping': reason,
                      'mapping_kind': kind, 'status': 'PROPOSAL_REQUIRES_ROOT_REVIEW_NO_EXECUTION'})

p = 'tests/architecture/rules/scope.py'
old = 'PHASE_4_GRANTS: tuple[Grant, ...] = (\n'
add('R0.M5', p, old, old + '    Grant(\n        "src/trader/risk/__init__.py", "SCOPE-TRADE", "defines place_order",\n        "ARCHITECTURE AR-P-04", "mutation",\n    ),\n',
    'R11 completed the two permitted SCOPE-LATER grants. Append the forbidden trade grant without removing either approved grant; the original no-trade-grant obligation still applies.', kind='AMENDMENT_AWARE_MAPPING')
add('R0.M14', p, old, old + '    PHASE_2_GRANTS[0],\n',
    'Retain the native two-grant table and append the Phase2 network grant; the no-restricted-grant identity fence remains the original oracle.', kind='AMENDMENT_AWARE_MAPPING')
p = 'src/trader/config/consistency.py'
add('R1.R1-M3', p, '        *ordering_contradictions(values, (VERDICT_AGE_ORDERING,)),\n', '',
    'Rule10 now has a named constant plus its own evaluation call. Remove that call rather than deleting a declaration and causing NameError.', '_hard_limits')
p = 'src/trader_domain/risk_limits.py'
add('R1.R1-M3b', p, '    if gross is None or leverage is None or margin is None or gross <= leverage * margin:\n', '    if True:\n',
    'The margin product rule moved to the shared L0 definition; returning existing ordering findings unconditionally drops only rule8.', 'limit_contradictions')
add('R1.R1-M3c', p, 'if smaller is not None and larger is not None and smaller > larger:', 'if smaller is not None and larger is not None and smaller >= larger:',
    'The exact shared ordering comparison moved from configuration to L0. Equality is still admissible.', 'ordering_contradictions')
add('R1.R1-M3d', p, '    *(LimitOrdering(4, _PER_TRADE, family_key(f, "max_risk_fraction")) for f in LIMIT_FAMILIES),\n', '    *(LimitOrdering(4, _PER_TRADE, family_key(f, "max_risk_fraction")) for f in LIMIT_FAMILIES[:4]),\n',
    'Family rule4 is now declared once in L0 using family_key; restrict the same iteration to the first four families.')
p = 'src/trader/config/settings.py'
add('R1.R1-M4', p, 'elif rule is not None and rule.human_rows_only and row.actor.kind is not ActorKind.HUMAN:', 'elif rule is not None and rule.human_rows_only and row.actor.kind is ActorKind.AI:',
    'Namespace metadata replaced the duplicated HUMAN_ONLY_PREFIXES guard. AI already fails the preceding branch, so accepting SYSTEM is the identical fault.', '_check_row')
p = 'src/trader/config/registry.py'
text = (SOURCE / p).read_text(encoding='utf8')
start = text.index('    NamespaceRule(\n        "risk.limits.",')
end = text.index('    ),', start) + len('    ),')
old = text[start:end]
add('R1.R1-M4b', p, old, old.replace('human_rows_only=True', 'human_rows_only=False'),
    'A misspelled HUMAN-only prefix formerly bypassed only the special actor rule. Native metadata now holds that rule on the risk.limits namespace. Disable its flag while keeping the namespace spelled correctly, so this remains an actor assertion rather than a registry/import fault.')
p = 'src/trader_domain/canonical_json.py'
for key in ['R2.R2-M4', 'R2.R2-M4b']:
    add(key, p, '        sort_keys=True,\n', '        sort_keys=False,\n',
        'Both risk record encoding and trade_intent_id now delegate to the one canonical encoder. Disabling sorting in canonical_bytes is the same original operation; each row retains its distinct record-text or golden-intent-id primary oracle. The two rows share one current kernel mutation and are not two new H4-own designs.', 'canonical_bytes', 'SHARED_KERNEL_TWO_DISTINCT_CALLER_ORACLES')
p = 'src/trader_domain/risk_verdict.py'
old = '        if self.approval_hash == UNSEALED or self.approval_hash != self.computed_hash():\n'
add('R2.R2-M8', p, old, '        if self.approval_hash == UNSEALED:\n',
    'A later protection approval added a second identical hash check. Scope this original row to ApprovedOrderIntent.verify; do not mutate the protection class.', 'ApprovedOrderIntent.verify', 'EXACT_ORIGINAL_SCOPED')
p = 'src/trader_domain/risk_limits.py'
add('R2.R2-M11', p, '        return limit_values_hash(LIMIT_SET_VERSION, self.to_values())\n', '        return limit_values_hash(LIMIT_SET_VERSION, {**self.to_values(), "status": self.status})\n',
    'The property now delegates to limit_values_hash and no longer imports content_hash. Include status in its already-canonicalized payload without adding a foreign import; both original fixed-number hash and status-independence assertions detect the same forbidden status coupling.', 'RiskLimitSet.content_hash')
p = 'src/trader_domain/risk_inputs.py'
add('R3.R3-M10', p, '        return _ARITHMETIC.multiply(quantity, contract_size)\n', '        return _ARITHMETIC.multiply(quantity, price)\n',
    'The inverse branch moved into _level_notional. Replace contract size with price only inside that branch, leaving linear None handling intact. This implements price*contracts on COIN-M with a real numeric oracle rather than an incidental None TypeError.', '_level_notional')
add('R3.R3-M15', p, '            elif not required and value is not None:\n', '            elif not required and value is not None and name != "contract size":\n',
    'Segment rules now validate contract size/value/minimum-notional together. Skip only the prohibition on unrequired contract size; retain all required-size and other-field checks.', 'InstrumentRiskSpec._segment_problems')
p = 'src/trader_domain/risk_money.py'
add('R4.R4-O7', p, '    entry_fee = max(_ZERO, Fraction(costs.entry_fee_rate))\n', '    entry_fee = Fraction(costs.entry_fee_rate)\n',
    'The loss formula extracted a carry variable, but entry-fee rebates must still be clamped to zero before use.', 'loss_per_unit')
old = '    return _up(cs * abs(entry - exit_price) / entry + cs * (carry + exit_fee))\n'
add('R4.R4-O9', p, old, '    return _snap(cs * abs(entry - exit_price) / entry + cs * (carry + exit_fee), MONEY_QUANTUM, ROUND_FLOOR)\n',
    'H2 moved the inverse per-contract expression to the exact adverse formula. Keep that repaired expression and mutate only its upward quantization into floor.', 'loss_per_unit')
p = 'src/trader_domain/venue_liquidation.py'
for key, old, new, reason in [
    ('R4.R4-A4', '    return collateral, Fraction(tier.maint_margin_ratio) + Fraction(terms.taker_fee_rate)\n', '    return collateral, Fraction(tier.maint_margin_ratio)\n', 'Drop OKX taker fee from its maintenance rate.'),
    ('R4.R4-A5', '    if tier.cum != 0:\n        return None\n', '    if False:\n        return None\n', 'Accept an unsupported OKX maintenance deduction.'),
    ('R4.R4-A6', '    collateral = margin + Fraction(terms.extra_margin)\n', '    collateral = margin\n', 'Drop OKX extra collateral.')]:
    add(key, p, old, new, reason + ' Kraken now has a similar but separate native line; scope only okx_isolated_line, preserving the original row target.', 'okx_isolated_line', 'EXACT_ORIGINAL_SCOPED')
p = 'src/trader_domain/risk_money.py'
add('R4.R4-A16', p, '    if margin_model in VENUE_ROWS:\n', '    if False:\n',
    'H2 extracted the exact pre-rounding cost kernel (now named opening_cost in the combined native API). Disable venue-row refusal in opening_cost, through which native cost_to_open delegates; never replace the current numeric formula.', 'opening_cost')
p = 'src/trader_domain/venue_liquidation.py'
old = '        MarginModel.BYBIT_LINEAR: bybit_isolated_line,\n        MarginModel.OKX_SWAP: okx_isolated_line,\n'
new = '        MarginModel.BYBIT_LINEAR: okx_isolated_line,\n        MarginModel.OKX_SWAP: bybit_isolated_line,\n'
add('R4.R4-A18', p, old, new,
    'The old Bybit/OKX conditional dispatch became a native frozen _LINES mapping. Swap only those two function values; preserve the Kraken line and all held native numeric bodies.')
p = 'src/trader_domain/risk_stats.py'
add('R5.A2', p, '    steps = math.floor(low / step)\n', '    steps = math.floor(high / step)\n',
    'The bisection output now names its step count and checks the next step for maximality. Select the infeasible high end instead of the feasible low end, preserving the native maximality check.')
p = 'src/trader_domain/risk_sizing.py'
old = '    return sign * (mark - combined) < 0 or sign * (mark - held) < 0 or sign * (add_price - held) < 0\n'
new = '    return sign * (mark - combined) > 0 or sign * (mark - held) < 0 or sign * (add_price - held) < 0\n'
add('R6.R6-O2', p, old, new,
    'The original weighted-entry variable is now combined and RK55 gained two additional independent adverse checks. Flip only the original combined-entry sign; preserve the two later safeguards. Existing healthy-side assertions remain a decisive oracle.', 'add_on_loss_side')
p = 'src/trader_domain/risk_book.py'
old = '    available = _ZERO if candidate.pool_available is None else Fraction(candidate.pool_available)\n'
add('R7.R7-O2', p, old, '    available = Fraction(10**9) if candidate.pool_available is None else Fraction(candidate.pool_available)\n',
    'H2 exact native whole-order pool inversion extracted _pool_room. Change only missing-pool zero to fictitious availability; preserve PoolCost one-rounding and native step bisection.', '_pool_room')

expected = {row['id'] for row in partial['mutations'] if row['preparation']['needs_anchor_mapping']}
assert {row['id'] for row in proposals} == expected
assert len(proposals) == 24
assert all(row['whole_file_current_matches'] >= 1 for row in proposals)
renamed = [
    {'ids': ['R5.A7', 'R5.A8'], 'old': 'tests/unit/risk/test_stats.py::test_fhs_scenario_uses_the_sigma_known_the_day_before_and_the_floor',
     'new': 'tests/unit/risk/test_stats.py::test_fhs_scenario_uses_the_sigma_known_the_day_before',
     'reason': 'The renamed function still asserts the lagged-variance oracle and the explicit -0.99 floor; no oracle was dropped.'},
    {'ids': ['R6.R6-O3'], 'old': 'tests/unit/risk/test_sizing.py::test_the_stop_is_too_tight_below_half_an_atr_or_four_round_trips',
     'new': 'tests/unit/risk/test_sizing.py::test_the_stop_is_too_tight_below_one_and_a_half_atr_or_four_round_trips',
     'reason': 'Plan amendment6 superseded 0.5ATR by 1.5ATR. The mutation remains strict-inequality versus equality, now using the amended literal boundary oracle.'},
]
result = {'status': 'SEMANTIC_MAPPING_PROPOSALS_ONLY_EXECUTION_HOLD', 'source_head': partial['source_head'],
          'source_manifest_sha256': partial['source_manifest_sha256'], 'source_archive_sha256': partial['source_archive_sha256'],
          'mapping_count': len(proposals), 'proposals': proposals, 'renamed_primary_selectors': renamed,
          'compile_import_sensitive_review_required': ['R0.M2', 'R0.M2b', 'R0.M3', 'R0.M4', 'R0.M4b', 'R1.R1-M1', 'R2.R2-M1', 'R2.R2-M5'],
          'classification_rule': 'No compile/import/collection error is a kill. A READY row still requires a GREEN exact selector baseline, a fresh child, designated assertion phase/type, current source origins and byte-exact restoration. Original artifacts are historical only.',
          'fresh_mutant_executions': 0, 'new_pytest_runs': 0}
(HERE / 'semantic-mappings.proposed.json').write_text(json.dumps(result, indent=2, ensure_ascii=True) + '\n', encoding='utf8')
print(json.dumps({'status': result['status'], 'mapped_original_rows': len(proposals), 'renamed_selector_rows': 3,
                  'nonunique_scoped': [x['id'] for x in proposals if x['whole_file_current_matches'] != 1]}))
