from pathlib import Path
import ast
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
path = tree / 'tests/unit/risk/test_engine_boundaries.py'
original = path.read_bytes()
assert hashlib.sha256(original).hexdigest() == '5d12803221f72482121bdf1bdc5e4d1cce72c03483d21639578e50d781f151d4'
addition = '''

@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_economic_depth_age_includes_equality_when_the_gate_also_allows_it(
    offset: int,
) -> None:
    intent, inputs, limits, state, derived, policy = _case()
    assert policy.gate_policy is not None
    maximum = min(
        policy.book_terms.max_price_age_ns, policy.gate_policy.depth_snapshot_max_age_ns
    )
    assert maximum > 0
    # Tighten the economic age to meet the unchanged external gate, so neither masks equality.
    policy = replace(policy, book_terms=replace(policy.book_terms, max_price_age_ns=maximum))
    market = inputs.markets[0]
    assert market.liquidity.depth is not None
    depth = market.liquidity.depth.model_copy(
        update={"ask_notional": D(750), "as_of_utc_ns": NOW_UTC_NS - maximum - offset}
    )
    market = market.model_copy(
        update={"liquidity": market.liquidity.model_copy(update={"depth": depth})}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    if offset > 0:
        assert answer.verdict.reason_codes == (RiskCode.LIQUIDITY_UNKNOWN,)
        assert answer.approval is None
    else:
        assert answer.approval is not None, answer.verdict.reason_codes
        assert answer.approval.quantity == D(".750")
'''
changed = original + addition.encode('utf-8')
before = ast.parse(original)
after = ast.parse(changed)
assert len(after.body) == len(before.body) + 1
assert all(ast.dump(old) == ast.dump(new) for old, new in zip(before.body, after.body[:-1], strict=True))
compile(changed, str(path), 'exec', dont_inherit=True)
path.write_bytes(changed)
out = root / '.cache/continuation-20261024/h4-execution/packs/r9-reviewed'
(out / '041-source-edit.json').write_text(json.dumps({'path': str(path),
    'original_sha256': hashlib.sha256(original).hexdigest(), 'new_sha256': hashlib.sha256(changed).hexdigest(),
    'all_original_bytes_prefix_retained': True, 'all_original_top_level_ASTs_retained': len(before.body),
    'only_new_function': after.body[-1].name, 'new_native_cases_expected': 3,
    'production_and_defaults_untouched': True, 'native_not_yet_run': True}, indent=2) + '\n', encoding='utf-8')
print((out / '041-source-edit.json').read_text(encoding='utf-8'), flush=True)
