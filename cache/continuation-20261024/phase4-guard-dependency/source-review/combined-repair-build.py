"""Build cache-only repair proposal; AST parse only, no candidate execution/import."""
from pathlib import Path
import ast
import difflib
import hashlib
import json

BASE = Path('C:/Users/NSDAA/CRYPTO')
WORK = BASE / '.claude/worktrees/codex-phase4-integration'
OUT = BASE / '.cache/continuation-20261024/phase4-guard-dependency/source-review/combined-repair'
OUT.mkdir(exist_ok=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def replace_one(text, before, after):
    assert text.count(before) == 1, before[:120]
    return text.replace(before, after, 1)


def function_text(text, name):
    node = next(item for item in ast.parse(text).body if isinstance(item, ast.FunctionDef) and item.name == name)
    return ''.join(text.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])


original = {}
proposed = {}
for name in ('money', 'accounting', 'cover', 'rules'):
    relative = f'src/trader_safebox/guard/{name}.py'
    path = WORK / relative
    original[relative] = path.read_text(encoding='utf-8')
    proposed[relative] = original[relative]

money_path = 'src/trader_safebox/guard/money.py'
money = proposed[money_path]
helper = '''def exact_decimal(value: Fraction) -> Decimal:
    """An exact terminating rational as a Decimal, without the ambient Decimal context.

    This is for input prices, lot quantities and exact intermediate pool PnL, not for a
    rounded monetary answer. Money answers still use up/down at precision 34. Only factors
    two and five may occur in the denominator of a terminating decimal.
    """
    if type(value) is not Fraction:
        raise GuardInputError("exact_decimal needs a Fraction")
    remaining = value.denominator
    twos = 0
    while remaining % 2 == 0:
        remaining //= 2
        twos += 1
    fives = 0
    while remaining % 5 == 0:
        remaining //= 5
        fives += 1
    if remaining != 1:
        raise GuardInputError("the Fraction does not have a terminating decimal")
    places = max(twos, fives)
    coefficient = abs(value.numerator) * 2 ** (places - twos) * 5 ** (places - fives)
    digits = tuple(int(character) for character in str(coefficient))
    return Decimal((int(value.numerator < 0), digits, -places))


'''
money = replace_one(money, 'def up(value: Fraction) -> Decimal:\n', helper + 'def up(value: Fraction) -> Decimal:\n')
proposed[money_path] = money

account_path = 'src/trader_safebox/guard/accounting.py'
account = proposed[account_path]
account = replace_one(account, '    down,\n', '    down,\n    exact_decimal,\n')
old_public = function_text(account, 'guard_leverage_bound')
new_public = '''def guard_leverage_bound(  # noqa: PLR0913 - the G7 inputs of the verb, each named by the plan
    *,
    venue: Venue,
    entry: Decimal,
    stop: Decimal,
    position_qty: Decimal,
    contract_size: Decimal | None,
    leverage: int,
    table: TierTable,
    f_v: Decimal,
    m_min: Decimal,
    buffer_mult: int,
    cap: int,
) -> LeverageBound:
    """G7 at leverage ``leverage``: the tier at Q x P x (1 + 1/L), m_eff and L_max.

    ``position_qty`` is the position AFTER the order (base quantity, or contracts for inverse).
    ``within_buffer`` is False when (B + 1) d >= 1 (G7 refuses).
    """
    if table.basis is not TIER_BASIS[venue]:
        raise GuardInputError("the tier table is not on the venue's tier basis")
    return _guard_leverage_bound_exact(
        venue=venue,
        entry=positive(entry, "entry"),
        stop=positive(stop, "stop"),
        position_qty=positive(position_qty, "position_qty"),
        contract_size=None if contract_size is None else positive(contract_size, "contract_size"),
        leverage=leverage,
        table=table,
        f_v=f_v,
        m_min=m_min,
        buffer_mult=buffer_mult,
        cap=cap,
    )


def _guard_leverage_bound_exact(  # noqa: PLR0913 - exact internal inputs of the same G7 line
    *,
    venue: Venue,
    entry: Fraction,
    stop: Fraction,
    position_qty: Fraction,
    contract_size: Fraction | None,
    leverage: int,
    table: TierTable,
    f_v: Decimal,
    m_min: Decimal,
    buffer_mult: int,
    cap: int,
) -> LeverageBound:
    """G7 on already validated exact terms, including an ADD's rational average entry.

    The public Decimal-only wrapper above validates external inputs. The gate supplies
    Fractions derived from its validated legs and stop; never rounded prices or quantities.
    """
    if table.basis is not TIER_BASIS[venue]:
        raise GuardInputError("the tier table is not on the venue's tier basis")
    if min(entry, stop, position_qty) <= 0 or (contract_size is not None and contract_size <= 0):
        raise GuardInputError("the exact G7 prices and quantity must be positive")
    size = tier_size(
        table,
        qty=position_qty,
        price=entry,
        contract_size=contract_size,
        leverage=leverage,
    )
    c_v = f_v if venue in CLOSE_FEE_VENUES else Decimal(0)
    m_eff = maintenance_eff(mmr=tier_at(table, size).maintenance_rate, c_v=c_v, m_min=m_min)
    d = up(stop_distance(entry, stop))
    l_max = leverage_bound(d, m_eff, buffer_mult=buffer_mult, cap=cap)
    within = (buffer_mult + 1) * Fraction(d) < 1
    return LeverageBound(l_max=l_max, m_eff=m_eff, tier_sha256=table.sha256, within_buffer=within)'''
account = replace_one(account, old_public, new_public)
account = replace_one(account, '    prices: list[Fraction] = []\n    for item in longs:\n        prices.append(positive(item.stop, "inverse long stop"))\n', '    prices: list[Decimal] = []\n    for item in longs:\n        positive(item.stop, "inverse long stop")\n        prices.append(item.stop)\n')
account = replace_one(account, '            prices.append(positive(item.liquidation_price, "liquidation_price"))\n    return None if not prices else up(min(prices))\n', '            positive(item.liquidation_price, "liquidation_price")\n            prices.append(item.liquidation_price)\n    return None if not prices else min(prices)\n')
account = replace_one(account, '        trims.append(Trim(key=item.key, qty=down(chosen), whole=chosen == held))\n', '        trims.append(Trim(key=item.key, qty=exact_decimal(chosen), whole=chosen == held))\n')
proposed[account_path] = account

cover_path = 'src/trader_safebox/guard/cover.py'
cover = proposed[cover_path]
cover = replace_one(cover, '    down,\n', '    down,\n    exact_decimal,\n')
cover = replace_one(cover, '        if tighter and has_whole_cover(position, down(price), stops):\n', '        if tighter and has_whole_cover(position, exact_decimal(price), stops):\n')
cover = replace_one(cover, '    return position.s_star if best == current else down(best)\n', '    return position.s_star if best == current else exact_decimal(best)\n')
cover = replace_one(cover, '        if has_whole_cover(position, down(price), after):\n            return down(price)\n', '        if has_whole_cover(position, exact_decimal(price), after):\n            return exact_decimal(price)\n')
cover = replace_one(cover, '    return down(price)\n', '    return exact_decimal(price)\n')
proposed[cover_path] = cover

rules_path = 'src/trader_safebox/guard/rules.py'
rules = proposed[rules_path]
rules = replace_one(rules, '    adverse_rate_exact,\n', '    _guard_leverage_bound_exact,\n    adverse_rate_exact,\n')
rules = replace_one(rules, '    guard_leverage_bound,\n', '')
rules = replace_one(rules, '    leg_notional,\n', '    leg_notional,\n    tier_at,\n    tier_size,\n')
rules = replace_one(rules, '    down,\n', '    down,\n    exact_decimal,\n')
rules = replace_one(rules, '    if holding is None or not _is_cover_order(holding, request.target):\n        return GateEffect.RISK_REDUCING\n    rest = _stops_without(holding.position, request.target)\n', '    order = request.conditional\n    if not is_cancel_sentinel(order) and not (order.reduce_only or order.whole):\n        return GateEffect.RISK_INCREASING\n    if holding is None or not _is_cover_order(holding, request.target):\n        return GateEffect.RISK_REDUCING\n    rest = _stops_without(holding.position, request.target)\n')
for name in ('_w_position', '_w_order'):
    before = function_text(rules, name)
    after = before.replace('stop = _declared_stop(ctx)', 'stop = None if ctx.envelope is None else ctx.envelope.declared_stop').replace('stop=down(stop)', 'stop=stop')
    rules = replace_one(rules, before, after)
rules = replace_one(rules, '        unrealized = down(Fraction(pool.margin_balance_usd) - Fraction(pool.wallet_usd))\n', '        unrealized = exact_decimal(Fraction(pool.margin_balance_usd) - Fraction(pool.wallet_usd))\n')
rules = replace_one(rules, '    extra = InverseLong(stop=down(stop), pending=True, whole_cover=True, liquidation_price=None)\n', '    extra = InverseLong(\n        stop=exact_decimal(stop), pending=True, whole_cover=True, liquidation_price=None\n    )\n')
rules = replace_one(rules, '        request.action is Action.CONDITIONAL\n        or request.order_type is not OrderType.LIMIT\n', '        request.action is Action.CONDITIONAL\n        or (request.action is Action.AMEND and request.conditional is not None)\n        or request.order_type is not OrderType.LIMIT\n')
rules = replace_one(rules, '    bound = guard_leverage_bound(\n', '    bound = _guard_leverage_bound_exact(\n')
rules = replace_one(rules, '        entry=down(_average_entry(legs)),\n        stop=down(stop),\n        position_qty=down(sum((Fraction(leg.size) for leg in legs), ZERO)),\n        contract_size=legs[0].contract_size,\n', '        entry=_average_entry(legs),\n        stop=stop,\n        position_qty=sum((Fraction(leg.size) for leg in legs), ZERO),\n        contract_size=None if legs[0].contract_size is None else Fraction(legs[0].contract_size),\n')
rules = replace_one(rules, '    initial = instrument.tiers.tiers[0].initial_rate\n', '''    table = instrument.tiers
    applicable = table.tiers[0]
    if ctx.effect is GateEffect.RISK_INCREASING:
        legs = _legs(ctx)
        size = tier_size(
            table,
            qty=sum((Fraction(leg.size) for leg in legs), ZERO),
            price=_average_entry(legs),
            contract_size=(
                None if legs[0].contract_size is None else Fraction(legs[0].contract_size)
            ),
            leverage=leverage,
        )
        applicable = tier_at(table, size)
    initial = applicable.initial_rate
''')
rules = replace_one(rules, '            request.action is Action.AMEND and request.conditional is None\n', '            request.action is Action.AMEND\n            and (\n                request.conditional is None\n                or not (request.conditional.reduce_only or request.conditional.whole)\n            )\n')
proposed[rules_path] = rules

allowed = {
    money_path: {'exact_decimal'},
    account_path: {'guard_leverage_bound', '_guard_leverage_bound_exact', 'coin_pool_low', 'b3_trim'},
    cover_path: {'s_star', 'whole_cover_price', 'b4_stop'},
    rules_path: {'_amend_effect', '_w_position', '_w_order', '_pool_terms', '_delta_k', '_g4_shape', '_g7_line', '_kraken_venue_max', 'check'},
}
patch = ''
changes = {}
for relative, after in proposed.items():
    before = original[relative]
    old_tree, new_tree = ast.parse(before), ast.parse(after)
    old_nodes = {node.name: ast.dump(node, include_attributes=False) for node in old_tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    new_nodes = {node.name: ast.dump(node, include_attributes=False) for node in new_tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    changed = {name for name in old_nodes | new_nodes if old_nodes.get(name) != new_nodes.get(name)}
    assert changed == allowed[relative], (relative, changed, allowed[relative])
    if relative == account_path:
        first = next(node for node in old_tree.body if isinstance(node, ast.FunctionDef) and node.name == 'guard_leverage_bound')
        second = next(node for node in new_tree.body if isinstance(node, ast.FunctionDef) and node.name == 'guard_leverage_bound')
        assert ast.dump(first.args, include_attributes=False) == ast.dump(second.args, include_attributes=False)
    changes[relative] = {'old_sha256': sha((WORK / relative).read_bytes()), 'proposed_LF_sha256': sha(after.encode()), 'changed_top_names': sorted(changed)}
    patch += ''.join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile='a/' + relative, tofile='b/' + relative))
    target = OUT / Path(relative).name
    assert not target.exists()
    target.write_text(after, encoding='utf-8', newline='\n')

path = OUT / 'combined-minimal-repair.patch'
assert not path.exists()
path.write_text(patch, encoding='utf-8', newline='\n')
helper_tests = '''# Add AFTER original-source RED only: new helper does not exist on original kernel.
# Additional imports: from decimal import Inexact, localcontext
# Additional import: from trader_safebox.guard.money import exact_decimal

@pytest.mark.parametrize("value", [F(0), F(1), F(-3, 20), F(7, 8), F(1, 5**40), F(12345, 10**39)])
def test_exact_terminating_values_ignore_the_ambient_context(value: F) -> None:
    with localcontext() as context:
        context.prec = 3
        context.traps[Inexact] = True
        assert F(exact_decimal(value)) == value


@pytest.mark.parametrize("value", [F(1, 3), F(2, 7)])
def test_exact_decimal_refuses_nonterminating_denominators(value: F) -> None:
    with pytest.raises(GuardInputError, match="terminating"):
        exact_decimal(value)


@pytest.mark.parametrize("value", [D("0.1"), 1, True, 0.1])
def test_exact_decimal_requires_an_exact_fraction(value: object) -> None:
    with pytest.raises(GuardInputError, match="Fraction"):
        exact_decimal(value)  # type: ignore[arg-type]  # exact runtime type boundary
'''
ast.parse(helper_tests)
tests = OUT / 'helper-tests-after-red.py'
tests.write_text(helper_tests, encoding='utf-8', newline='\n')
receipt = {
    'status': 'CACHE_ONLY_MINIMAL_REPAIR_SOURCE_PROPOSAL_AST_REVIEWED_NOT_EXECUTED',
    'patch_sha256': sha(path.read_bytes()),
    'helper_tests_after_red_sha256': sha(tests.read_bytes()),
    'changes': changes,
    'existing_public_guard_leverage_bound_signature_AST_exact': True,
    'all_unlisted_top_function_class_ASTs_exact': True,
    'monetary_up_down_functions_AST_exact': True,
    'new_helpers': ['money.exact_decimal: exact tuple construction, nativeFraction type, finite denominator2/5, no ambient decimal arithmetic', 'accounting._guard_leverage_bound_exact: private validated exact-Fraction terms; public Decimal-only wrapper retains validation'],
    'ordinary_tests': 'Root-owned32 pre-existing-API regressioncases for ONE originalsource RED. Helper12case fragment is explicitly afterRED only, never import missing helper during original baseline.',
    'untouched': ['frozen property75f67054', 'all defaults and monetary risk limits', 'wire40digit/exponent30 bounds', 'nav/latches/staleness/steps/__init__ original files', 'all original121 ordinary test/class ASTs', 'dependencies/gate/ledger/drivers/resource/timeouts'],
    'not_applied': True, 'project_imports': 0, 'tests_mutants_Docker_execution': 0, 'acceptance_credit': 0,
    'root_next': 'Independently review entire patch. Run root originalkernel32RED once before tracked fixes; root applies fixes only after causal receipt, formats/checks changed files and updates manifest pins, then affected nativeGREEN and required acceptance. Do not donate proposal AST parsing as runtime proof.',
}
path = OUT / 'review.json'
path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'review_sha256': sha(path.read_bytes()), 'patch_sha256': receipt['patch_sha256'], 'helper_tests_after_red_sha256': receipt['helper_tests_after_red_sha256'], 'source_files': len(changes)}))
