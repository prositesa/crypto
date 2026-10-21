"""Cache-only SIM siblings and independent financial preconditions; preserve v3."""
from pathlib import Path
import ast
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
old = HERE / 'test-candidates-v3'
out = HERE / 'test-candidates-v4'
assert not out.exists()
names = ('tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_policy_binding.py')
assert sha(old / names[0]) == '8bdf54ecfddcdc0ef88ef2ac1ef6e7858ab5b6176398d104d487f17adb2635d9'
assert sha(old / names[1]) == 'd770637b6e82c5cdf782dcecbdafccf0a8fe27a0953d143b078692266487c0f3'
for name in names:
    p = out / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((old / name).read_bytes())
target = out / names[1]
source = target.read_text()
def change(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)

change('from trader_domain.risk_intent import RiskBook', 'from trader_domain.risk_intent import RiskBook, TradeIntent')
change('    account = runtime.account.account(RiskBook.PAPER, VenueId.BINANCE)\n    snapshot = repository.read(RiskBook.PAPER)', '''    book = runtime.genesis.book
    account = runtime.account.account(book, VenueId.BINANCE)
    snapshot = repository.read(book)''')
change('    now = -(-max(account.as_of_utc_ns, original_t) // NS_PER_MS) * NS_PER_MS', '''    guard_activation = None
    if book is RiskBook.SIMULATION:
        guard_owner = runtime.guard
        assert guard_owner is not None
        guard_activation = guard_owner.capture().activation
        assert guard_activation is not None
        assert guard_activation.payload.origin.book is book
    guard_t = 0 if guard_activation is None else guard_activation.payload.facts.as_of_ns
    now = -(-max(account.as_of_utc_ns, original_t, guard_t) // NS_PER_MS) * NS_PER_MS''')
change('    inputs = case[1].model_copy(update={"accounts": (account,), "fees": fees})', '''    # A new declared synthetic request uses the actual factory's book. No persisted
    # PAPER state, account, guard hash or timestamp is relabelled as SIMULATION.
    intent = TradeIntent.model_validate({**case[0].model_dump(), "book": book})
    inputs = case[1].model_copy(update={"book": book, "accounts": (account,), "fees": fees})''')
change('    original: FamilyCase = case[0], inputs, selected.configured_limits, state, case[4], policy', '''    if guard_activation is not None:
        payload = guard_activation.payload
        policy = replace(
            policy,
            ceiling=payload.profile.ceilings,
            guard=payload.facts,
            guard_origin=payload.origin,
        )
    original: FamilyCase = intent, inputs, selected.configured_limits, state, case[4], policy''')
anchor = '\n\ndef _changed(case: FamilyCase, field: str) -> FamilyCase:'
siblings = '''

def test_native_simulation_selected_operands_publish_with_own_book_sources() -> None:
    runtime = native_risk._runtime(book=RiskBook.SIMULATION)
    repository = runtime.clock_bundle.repository
    case = _bound_case(runtime)
    assert case[0].book is RiskBook.SIMULATION
    assert case[1].book is RiskBook.SIMULATION
    assert case[3].book is RiskBook.SIMULATION
    assert case[5].guard_origin is not None
    assert case[5].guard_origin.book is RiskBook.SIMULATION
    unit = _unit(repository, case)
    assert verify_approval(*case, unit.answer)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D(1)
    assert unit.answer.approval.entry_price == D(100)
    paper_before = repository.read(RiskBook.PAPER)
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == D("100.05")
    assert result.receipt.cash.held_native == 0
    assert result.receipt.ledger_after.book is RiskBook.SIMULATION
    assert len(result.receipt.ledger_after.items) == 1
    assert repository.read(RiskBook.PAPER) == paper_before


def test_native_simulation_valid_math_cannot_replace_selected_configured_limit() -> None:
    runtime = native_risk._runtime(book=RiskBook.SIMULATION)
    repository = runtime.clock_bundle.repository
    changed = _changed(_bound_case(runtime), "limits")
    unit = _unit(repository, changed)
    assert unit.answer.approval is not None
    assert verify_approval(*changed, unit.answer)
    before = repository._capture_root()
    simulation_before = repository.read(RiskBook.SIMULATION)
    paper_before = repository.read(RiskBook.PAPER)
    with prior._no_new_loader_or_clock_reads(), pytest.raises(InvalidCommit):
        repository.commit(unit)
    assert repository._capture_root() is before
    assert repository.read(RiskBook.SIMULATION) == simulation_before
    assert repository.read(RiskBook.PAPER) == paper_before
    assert repository.lookup(unit.request) is None
'''
change(anchor, siblings + anchor)
before = '    unit = _unit(repository, _bound_case(runtime))'
assert source.count(before) == 3
source = source.replace(before, '''    case = _bound_case(runtime)
    unit = _unit(repository, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)''')
ast.parse(source)
target.write_text(source, newline='\n')
print(json.dumps({'paths': {n: sha(out / n) for n in names}, 'new_cases': 27, 'source_edits': False, 'runtime': False}))
