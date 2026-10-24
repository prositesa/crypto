"""Prepare a cache-only additive telemetry draft; no source imports or test execution."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
HERE = Path(__file__).parent
BUDGET = 'src/trader/adapters/binance/budget.py'
TEST = 'tests/unit/binance_read/test_budget.py'


def replace_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new, 1)


old = (WT / BUDGET).read_text(encoding='utf-8')
source = replace_once(old, 'from dataclasses import dataclass\n', 'from dataclasses import dataclass, field\n')
source = replace_once(source, '@dataclass(frozen=True, slots=True)\nclass Ticket:', '''@dataclass(slots=True)
class _RefundMark:
    refunded: bool = False


@dataclass(frozen=True, slots=True)
class _RefundReceipt:
    owner: object
    number: int
    weight: int
    mark: _RefundMark = field(default_factory=_RefundMark, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class Ticket:''')
source = replace_once(source, '    admitted_mono_ns: int\n\n\n@dataclass(frozen=True, slots=True)\nclass BudgetSnapshot:', '''    admitted_mono_ns: int
    _refund: _RefundReceipt | None = field(default=None, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class BudgetSnapshot:''')
source = replace_once(source, '        self._next_number = 1\n', '''        self._next_number = 1
        self._lifetime_owner = object()
        self._lifetime_charged_weight = 0
''')
source = replace_once(source, '        ticket = Ticket(self._next_number, lane, weight, now)\n', '''        ticket = Ticket(
            self._next_number, lane, weight, now,
            _refund=_RefundReceipt(self._lifetime_owner, self._next_number, weight),
        )
''')
source = replace_once(source, '        self._charges.append(_Charge(ticket.number, weight, now))\n', '''        self._charges.append(_Charge(ticket.number, weight, now))
        self._lifetime_charged_weight += weight
''')
source = replace_once(source, '        self._charges = deque(c for c in self._charges if c.number != ticket.number)\n', '''        receipt = ticket._refund
        if (
            receipt is not None
            and receipt.owner is self._lifetime_owner
            and (receipt.number, receipt.weight) == (ticket.number, ticket.weight)
            and not receipt.mark.refunded
        ):
            receipt.mark.refunded = True
            self._lifetime_charged_weight -= receipt.weight
        self._charges = deque(c for c in self._charges if c.number != ticket.number)
''')
source = replace_once(source, '    def snapshot(self) -> BudgetSnapshot:\n', '''    @property
    def lifetime_charged_weight(self) -> int:
        """Own admitted weight minus once-only never-sent refunds, over this instance's life.

        Uncertain sends stay charged. Window expiry and exchange/IP counters do not affect this
        observation; reading it neither reads the clock nor changes admission or quota state.
        """
        return self._lifetime_charged_weight

    def snapshot(self) -> BudgetSnapshot:
''')

old_test = (WT / TEST).read_text(encoding='utf-8')
test = replace_once(old_test, 'import pytest\n', 'import asyncio\nfrom dataclasses import replace\n\nimport pytest\n')
test = replace_once(test, 'from hypothesis import strategies as st\n', '''from hypothesis import strategies as st

from tests.unit.binance_market.rest_support import raw_body, scripted_market
from tests.unit.binance_read.scripted import fault, response
''')
test = replace_once(test, '    HttpResponse,\n', '    FaultPhase,\n    HttpResponse,\n')
test = replace_once(test, '    RefusalReason,\n', '    RefusalReason,\n    Ticket,\n')
test = replace_once(test, 'from trader_domain.clock import NS_PER_S, ManualClock\n', '''from trader.adapters.binance.endpoints import HostKind
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import ExchangeReadError
''')
test += '''


# Lifetime telemetry observes the existing native admissions/refunds; it never sets a quota.
def test_lifetime_weight_survives_window_expiry_and_refunds_expired_tickets_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    budget, clock = new_budget()
    kept = budget.admit(Lane.DATA, 10)
    never_sent = budget.admit(Lane.DATA, 30)
    clock.advance_ns(120 * NS_PER_S)
    assert budget.snapshot().own_in_window == 0
    assert budget.lifetime_charged_weight == 40
    budget.refund(never_sent)
    budget.refund(never_sent)
    assert budget.lifetime_charged_weight == 10
    budget.refund(kept)
    assert budget.lifetime_charged_weight == 0

    def forbid_clock(_clock: ManualClock) -> int:
        pytest.fail("lifetime telemetry must not read the source clock")

    monkeypatch.setattr(ManualClock, "monotonic_ns", forbid_clock)
    assert budget.lifetime_charged_weight == 0


def test_lifetime_weight_does_not_count_refusals_or_adopt_the_ip_header() -> None:
    budget, _ = new_budget()
    admitted = budget.admit(Lane.DATA, CAP)
    with pytest.raises(BudgetRefusal):
        budget.admit(Lane.DATA, 1)
    with pytest.raises(ValueError, match="weighs"):
        budget.admit(Lane.DATA, 0)
    budget.record_response(admitted, headers(x_mbx_used_weight_1m=9000))
    budget.adopt_limit(20_000)
    assert budget.snapshot().used_estimate == 9000
    assert budget.lifetime_charged_weight == 1200


def test_lifetime_refunds_ignore_foreign_rebuilt_and_altered_receipts() -> None:
    own, _ = new_budget()
    foreign, _ = new_budget()
    original = own.admit(Lane.DATA, 10)
    other = foreign.admit(Lane.DATA, 30)
    own.refund(other)
    own.refund(Ticket(original.number, original.lane, original.weight, original.admitted_mono_ns))
    own.refund(replace(original, number=original.number + 1))
    own.refund(replace(original, weight=original.weight + 1))
    assert own.lifetime_charged_weight == 10
    assert foreign.lifetime_charged_weight == 30
    own.refund(original)
    own.refund(original)
    assert own.lifetime_charged_weight == 0


def test_native_ticket_keeps_its_four_argument_repr_equality_and_hash() -> None:
    budget, _ = new_budget()
    ticket = budget.admit(Lane.DATA, 5)
    old_shape = Ticket(ticket.number, ticket.lane, ticket.weight, ticket.admitted_mono_ns)
    assert ticket == old_shape
    assert repr(ticket) == repr(old_shape)
    assert hash(ticket) == hash(old_shape)


@pytest.mark.parametrize(
    ("phase", "charged"),
    [(FaultPhase.CONNECT, 0), (FaultPhase.WRITE, 1), (FaultPhase.READ, 1)],
)
def test_native_client_lifetime_weight_refunds_only_a_proved_never_sent_request(
    phase: FaultPhase, charged: int,
) -> None:
    rig = scripted_market()
    pool = rig.budgets[HostKind.FUTURES]
    rig.scripted.on("/fapi/v1/time", fault(phase))
    with pytest.raises(ExchangeReadError):
        asyncio.run(rig.adapter.server_time_ms())
    assert pool.lifetime_charged_weight == charged
    rig.clock.advance_ns(120 * NS_PER_S)
    assert pool.snapshot().own_in_window == 0
    assert pool.lifetime_charged_weight == charged


def test_the_shared_futures_pool_lifetime_counts_both_native_read_owners() -> None:
    rig = scripted_market()
    pool = rig.budgets[HostKind.FUTURES]
    assert rig.budgets[HostKind.COIN_M] is pool
    rig.scripted.on("/fapi/v1/ticker/bookTicker", response(raw_body("book_tickers_fapi.json")))
    asyncio.run(rig.adapter.book_tickers())
    rig.clock.advance_ns(120 * NS_PER_S)
    rig.scripted.on("/dapi/v1/ticker/bookTicker", response(raw_body("book_tickers_dapi.json")))
    asyncio.run(rig.client.fetch_book_tickers(ContractVenue.COIN_M))
    assert pool.snapshot().own_in_window == 5
    assert pool.lifetime_charged_weight == 10
'''

for text in (source, test):
    ast.parse(text)
changes = []
for path, before, after in ((BUDGET, old, source), (TEST, old_test, test)):
    out = HERE / 'candidate' / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(after, encoding='utf-8', newline='\n')
    backup = HERE / 'before' / path
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_bytes((WT / path).read_bytes())
    changes.extend(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                      fromfile='a/' + path, tofile='b/' + path))
(HERE / 'proposal.patch').write_text(''.join(changes), encoding='utf-8')
receipt = {
    'status': 'CACHE_ONLY_PROPOSAL_NOT_EXECUTED',
    'owned_paths': [BUDGET, TEST],
    'base_sha256': {p: hashlib.sha256((WT / p).read_bytes()).hexdigest() for p in (BUDGET, TEST)},
    'candidate_sha256': {p: hashlib.sha256((HERE / 'candidate' / p).read_bytes()).hexdigest() for p in (BUDGET, TEST)},
    'runtime_controls_planned': 8,
    'source_policy': 'Native successful admissions add; only authentic same-owner, same-number/weight, unrefunded receipt subtracts. Lifetime state observes but never controls quota. Frozen _Charge and BudgetSnapshot definitions untouched. No per-request retained map in the budget; a receipt lives only as long as its native Ticket.',
    'remaining': ['Root claim/sync release before tracked edits.', 'Formatting/type/lint verification and exact focused runtime controls after release.', 'Independent source review before next actual public request.'],
}
(HERE / 'proposal.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt))
