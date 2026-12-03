"""P17 FN1: the portal watch-lease book behind market.watch and market.unwatch (pure L0).

Every control is a function of the module under test: it runs once on the real
``trader_domain.portal_watch_leases`` and once on an imported copy of the real source with one
fault, and the faulty copy must turn it RED (lesson 81). Two refusals have two guards each (the
expiry rule and the book's live window; the full refusal and the book's count bound): each guard
holds alone, and only the combined fault admits the bad behaviour (lesson 46). The faulty copies
are written under ``tmp_path`` and imported from there.

The property replays random operation sequences against a small reference model: the live set
never exceeds ``max_symbols``, every released symbol was granted before, a symbol pinned by
another WatchControl owner (held or planned) is never released, and book, outcome and releases
equal the model's after every step. The same replay on fixed steps bites the faults below.
"""

import importlib.util
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import partial
from itertools import count
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from trader_domain import portal_watch_leases
from trader_domain.admin_wire import MarketUnwatchRequest, MarketWatchRequest

SOURCE_PATH = Path(portal_watch_leases.__file__)
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
Check = Callable[[ModuleType], None]
Mutant = Callable[..., ModuleType]
type Op = tuple[str, tuple[str, ...], int]

A: Final = "AAAUSDT"
B: Final = "BBBUSDT"
C: Final = "CCCUSDT"
D: Final = "DDDUSDT"
HELD: Final = "HELDUSDT"
"""Pinned by another WatchControl owner (a held position); the portal never leases it."""
PLANNED: Final = "PLANUSDT"
"""Pinned by another WatchControl owner (an armed plan); the portal never leases it."""
POOL: Final = (A, B, C, D)
OTHER_OWNERS: Final = (HELD, PLANNED)
LEASE_MS: Final = 60_000

WATCH: Final = "watch"
UNWATCH: Final = "unwatch"
RENEW: Final = "renew"
EXPIRE: Final = "expire"
GRANTED: Final = "GRANTED"
RENEWED: Final = "RENEWED"
REFUSED_FULL: Final = "REFUSED_FULL"
RELEASED: Final = "RELEASED"
NOT_LEASED: Final = "NOT_LEASED"

_serial = count()


@pytest.fixture
def mutant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mutant:
    """Import a copy of the real portal_watch_leases text with each (old, new) applied once."""

    def build(*changes: tuple[str, str]) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            source = source.replace(old, new)
        name = f"p17_portal_watch_leases_mutant_{next(_serial)}"
        path = tmp_path / f"{name}.py"
        path.write_text(source, encoding="utf-8")
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        return module

    return build


def _bites(check: Check, module: ModuleType) -> None:
    try:
        check(module)
    except AssertionError:
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


def _refuses_value(call: Callable[[], object]) -> bool:
    try:
        call()
    except ValueError:
        return True
    return False


# --- the reference model of the property ------------------------------------------------------


@dataclass
class Model:
    """The lease rules stated directly: symbol -> expiry, lapsing AT the expiry instant."""

    max_symbols: int
    lease_ms: int
    leases: dict[str, int] = field(default_factory=dict)
    now: int = 0

    def advance(self, step: int) -> tuple[str, ...]:
        self.now += step
        lapsed = tuple(sorted(name for name, end in self.leases.items() if end <= self.now))
        for name in lapsed:
            del self.leases[name]
        return lapsed

    def watch(self, name: str) -> str:
        if name in self.leases:
            self.leases[name] = self.now + self.lease_ms
            return RENEWED
        if len(self.leases) >= self.max_symbols:
            return REFUSED_FULL
        self.leases[name] = self.now + self.lease_ms
        return GRANTED

    def renew(self, names: Sequence[str]) -> tuple[str, ...]:
        renewed = tuple(sorted(set(names) & set(self.leases)))
        for name in renewed:
            self.leases[name] = self.now + self.lease_ms
        return renewed

    def unwatch(self, name: str) -> tuple[str, ...]:
        if name not in self.leases:
            return ()
        del self.leases[name]
        return (name,)


def _apply(m: ModuleType, book: Any, model: Model, op: Op) -> tuple[Any, tuple[str, ...]]:
    """One operation on ``m`` and on the model; the decision and the releases the model expects."""
    kind, names, step = op
    if kind == UNWATCH:
        expected = model.unwatch(names[0])
        decision = m.unwatch(book, names[0])
        assert decision.outcome == (RELEASED if expected else NOT_LEASED)
        return decision, expected
    expected = model.advance(step)
    if kind == WATCH:
        decision = m.watch(book, names[0], model.now)
        assert decision.outcome == model.watch(names[0])
    elif kind == RENEW:
        decision = m.renew(book, names, model.now)
        assert decision.renewed == model.renew(names)
    else:
        decision = m.expire(book, model.now)
        assert decision.renewed == ()
    return decision, expected


def replay(m: ModuleType, max_symbols: int, lease_ms: int, ops: Sequence[Op]) -> None:
    """Run ``ops`` on ``m`` from an empty book and hold it to the model after every step."""
    model = Model(max_symbols, lease_ms)
    book = m.LeaseBook.empty(m.LeasePolicy(max_symbols=max_symbols, lease_ms=lease_ms))
    granted: set[str] = set()
    for op in ops:
        decision, expected = _apply(m, book, model, op)
        released = set(decision.released)
        assert released <= granted, f"released a symbol never granted: {sorted(released)}"
        assert not released & set(OTHER_OWNERS), "released another owner's pin"
        if op[0] == WATCH and decision.outcome == GRANTED:
            granted.add(op[1][0])
        book = decision.book
        assert len(book.leases) <= max_symbols, "more live portal leases than max_symbols"
        assert decision.released == expected
        assert book.leases == tuple(
            m.Lease(name, end) for name, end in sorted(model.leases.items())
        )
        assert book.as_of_ms == model.now


FIXED_OPS: Final[tuple[Op, ...]] = (
    (WATCH, (A,), 0),
    (WATCH, (B,), 10),
    (WATCH, (C,), 10),
    (RENEW, (A, HELD), 10),
    (UNWATCH, (HELD,), 0),
    (EXPIRE, (), 59_980),
    (WATCH, (C,), 0),
    (UNWATCH, (A,), 0),
    (EXPIRE, (), 60_000),
)
"""A at 0, B at 10, C refused at 20, A renewed by its stream at 30 (HELD's stream renews nothing),
HELD not leased, B lapses at 60 010, C granted then, A released, C lapses at 120 010."""


@st.composite
def scenarios(draw: st.DrawFn) -> tuple[int, int, tuple[Op, ...]]:
    max_symbols = draw(st.integers(min_value=1, max_value=3))
    lease_ms = draw(st.sampled_from((1, 2, 1_000, LEASE_MS)))
    boundary = (0, 1, lease_ms - 1, lease_ms, lease_ms + 1)
    steps = st.sampled_from(boundary) | st.integers(min_value=0, max_value=2 * lease_ms)
    portal = st.sampled_from(POOL)
    anyone = st.sampled_from(POOL + OTHER_OWNERS)
    op = st.one_of(
        st.tuples(st.just(WATCH), st.tuples(portal), steps),
        st.tuples(st.just(UNWATCH), st.tuples(anyone), st.just(0)),
        st.tuples(st.just(RENEW), st.lists(anyone, max_size=4).map(tuple), steps),
        st.tuples(st.just(EXPIRE), st.just(()), steps),
    )
    return max_symbols, lease_ms, tuple(draw(st.lists(op, max_size=40)))


@given(scenarios())
def test_random_operations_keep_the_lease_rules(scenario: tuple[int, int, tuple[Op, ...]]) -> None:
    replay(portal_watch_leases, *scenario)


# --- the controls -------------------------------------------------------------------------------


def check_default_policy(m: ModuleType) -> None:
    assert m.LeasePolicy(max_symbols=2, lease_ms=LEASE_MS) == m.DEFAULT_POLICY
    assert m.DEFAULT_POLICY.max_symbols == 2
    assert m.DEFAULT_POLICY.lease_ms == LEASE_MS
    assert m.LeaseBook.empty().policy is m.DEFAULT_POLICY


def check_lease_lapses_at_its_boundary(m: ModuleType) -> None:
    granted = m.watch(m.LeaseBook.empty(), A, 1_000)
    assert granted.outcome is m.WatchOutcome.GRANTED
    assert granted.symbol == A
    assert granted.released == ()
    assert granted.book == m.LeaseBook(m.DEFAULT_POLICY, 1_000, (m.Lease(A, 61_000),))
    last_live = m.expire(granted.book, 60_999)
    assert last_live.released == ()
    assert last_live.renewed == ()
    assert last_live.book.symbols == (A,)
    assert last_live.book.as_of_ms == 60_999
    lapsed = m.expire(last_live.book, 61_000)
    assert lapsed.released == (A,)
    assert lapsed.book == m.LeaseBook(m.DEFAULT_POLICY, 61_000, ())


def check_renewal_extends(m: ModuleType) -> None:
    book = m.watch(m.LeaseBook.empty(), A, 0).book
    again = m.watch(book, A, 30_000)
    assert again.outcome is m.WatchOutcome.RENEWED
    assert again.released == ()
    assert again.book.leases == (m.Lease(A, 90_000),)
    streamed = m.renew(again.book, (A,), 59_000)
    assert streamed.renewed == (A,)
    assert streamed.released == ()
    assert streamed.book.leases == (m.Lease(A, 119_000),)
    assert m.expire(streamed.book, 118_999).book.symbols == (A,)
    assert m.expire(streamed.book, 119_000).released == (A,)


def check_third_symbol_refused(m: ModuleType) -> None:
    first = m.watch(m.LeaseBook.empty(), A, 0)
    second = m.watch(first.book, B, 10)
    assert second.outcome is m.WatchOutcome.GRANTED
    assert second.book.symbols == (A, B)
    third = m.watch(second.book, C, 20)
    assert third.outcome is m.WatchOutcome.REFUSED_FULL
    assert third.symbol == C
    assert third.released == ()
    assert third.book.leases == second.book.leases
    assert third.book.as_of_ms == 20
    renewed = m.watch(third.book, A, 30)
    assert renewed.outcome is m.WatchOutcome.RENEWED
    assert renewed.book.symbols == (A, B)
    freed = m.watch(renewed.book, C, 60_010)
    assert freed.released == (B,)
    assert freed.outcome is m.WatchOutcome.GRANTED
    assert freed.book.leases == (m.Lease(A, 60_030), m.Lease(C, 120_010))


def check_releases_name_only_granted_symbols(m: ModuleType) -> None:
    book = m.watch(m.LeaseBook.empty(), A, 0).book
    streamed = m.renew(book, (A, HELD), 10)
    lapsed = m.expire(streamed.book, 60_010)
    not_ours = m.unwatch(streamed.book, HELD)
    assert lapsed.released == (A,), "expiry releases only what the portal granted"
    assert lapsed.book.leases == ()
    assert streamed.renewed == (A,)
    assert streamed.book.symbols == (A,)
    assert not_ours.outcome is m.UnwatchOutcome.NOT_LEASED
    assert not_ours.symbol == HELD
    assert not_ours.released == ()
    assert not_ours.book == streamed.book
    ours = m.unwatch(m.watch(lapsed.book, B, 60_020).book, B)
    assert ours.outcome is m.UnwatchOutcome.RELEASED
    assert ours.released == (B,)
    assert ours.book == m.LeaseBook(m.DEFAULT_POLICY, 60_020, ())


def check_clock_regression_refused(m: ModuleType) -> None:
    empty = m.LeaseBook.empty(as_of_ms=5_000)
    leased = m.watch(empty, A, 5_000).book
    for book in (empty, leased):
        assert _refuses_value(partial(m.expire, book, 4_999)), book
        assert _refuses_value(partial(m.watch, book, B, 4_999)), book
        assert _refuses_value(partial(m.renew, book, (A,), 4_999)), book
    same = m.expire(leased, 5_000)
    assert same.book == leased
    assert same.released == ()


BAD_SYMBOLS: Final[tuple[object, ...]] = (
    "BTC-USDT",
    "btcusdt",
    "BTC USDT",
    "",
    "X" * 65,
    None,
    5,
    b"BTCUSDT",
)


def check_symbol_grammar(m: ModuleType) -> None:
    book = m.LeaseBook.empty()
    for bad in BAD_SYMBOLS:
        assert _refuses_value(partial(m.watch, book, bad, 0)), bad
        assert _refuses_value(partial(m.unwatch, book, bad)), bad
        assert _refuses_value(partial(m.renew, book, (bad,), 0)), bad
        assert _refuses_value(partial(m.Lease, bad, 1)), bad
    assert _refuses_value(partial(m.renew, book, A, 0)), "a bare string is not a symbol set"
    assert _refuses_value(partial(m.renew, book, None, 0))
    assert m.watch(book, "BTCUSDT", 0).outcome is m.WatchOutcome.GRANTED


BAD_POLICIES: Final[tuple[dict[str, object], ...]] = (
    {"max_symbols": 0},
    {"max_symbols": 101},
    {"max_symbols": True},
    {"lease_ms": 0},
    {"lease_ms": -1},
    {"lease_ms": 1.5},
    {"lease_ms": 2**63},
)


def check_policy_validated(m: ModuleType) -> None:
    for fields in BAD_POLICIES:
        assert _refuses_value(partial(m.LeasePolicy, **fields)), fields
    edge = m.LeasePolicy(max_symbols=m.MAX_POLICY_SYMBOLS, lease_ms=1)
    assert edge.max_symbols == 100
    assert _refuses_value(partial(m.LeaseBook, object(), 0, ()))


def check_book_validated(m: ModuleType) -> None:
    policy = m.DEFAULT_POLICY
    lease = m.Lease(A, 60_000)
    assert m.LeaseBook(policy, 0, (lease,)).symbols == (A,)
    bad_books = (
        partial(m.LeaseBook, policy, 60_000, (lease,)),
        partial(m.LeaseBook, policy, 0, (m.Lease(A, 1), m.Lease(B, 1), m.Lease(C, 1))),
        partial(m.LeaseBook, policy, 0, (m.Lease(B, 1), lease)),
        partial(m.LeaseBook, policy, 0, (lease, lease)),
        partial(m.LeaseBook, policy, 0, (m.Lease(A, 60_001),)),
        partial(m.LeaseBook, policy, 0, [lease]),
        partial(m.LeaseBook, policy, -1, ()),
        partial(m.LeaseBook, policy, m.MAX_MS, ()),
        partial(m.Lease, A, 0),
    )
    for index, build in enumerate(bad_books):
        assert _refuses_value(build), index


def check_fixed_replay(m: ModuleType) -> None:
    replay(m, 2, LEASE_MS, FIXED_OPS)


CHECKS: tuple[Check, ...] = (
    check_default_policy,
    check_lease_lapses_at_its_boundary,
    check_renewal_extends,
    check_third_symbol_refused,
    check_releases_name_only_granted_symbols,
    check_clock_regression_refused,
    check_symbol_grammar,
    check_policy_validated,
    check_book_validated,
    check_fixed_replay,
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.__name__)
def test_the_real_module_passes(check: Check) -> None:
    check(portal_watch_leases)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the mutant rig: an imported copy with no fault is GREEN."""
    copy = mutant()
    assert copy is not portal_watch_leases
    for check in CHECKS:
        check(copy)


# --- the faults ---------------------------------------------------------------------------------

LIVE_RULE = "    return now_ms < lease.expires_ms\n"
NEVER_LAPSES = (LIVE_RULE, "    return True\n")
BOUNDARY_INCLUSIVE = (LIVE_RULE, "    return now_ms <= lease.expires_ms\n")
EARLY_EXPIRY = (LIVE_RULE, "    return now_ms + 1 < lease.expires_ms\n")
NO_WINDOW_FLOOR = (
    "            if not as_of < lease.expires_ms <= as_of + self.policy.lease_ms:\n",
    "            if not lease.expires_ms <= as_of + self.policy.lease_ms:\n",
)
THREE_BY_DEFAULT = ("    max_symbols: int = 2\n", "    max_symbols: int = 3\n")
LONG_DEFAULT = ("    lease_ms: int = 60_000\n", "    lease_ms: int = 61_000\n")
NO_FULL_REFUSAL = (
    "    if not leased and len(current.leases) >= current.policy.max_symbols:\n",
    "    if False:\n",
)
NO_COUNT_BOUND = ("        if len(self.leases) > self.policy.max_symbols:\n", "        if False:\n")
EVICT_LIVE = (
    "        return WatchDecision(WatchOutcome.REFUSED_FULL, name, current, released)\n",
    "        current = LeaseBook(current.policy, current.as_of_ms, current.leases[1:])\n",
)
NO_EXTENSION = (
    "    held.update(dict.fromkeys(names, expiry))\n",
    "    for name in names:\n        held.setdefault(name, expiry)\n",
)
STREAM_NO_EXTENSION = (
    "    return LeaseUpdate(_extended(current, leased), released, tuple(sorted(leased)))\n",
    "    return LeaseUpdate(current, released, tuple(sorted(leased)))\n",
)
STREAM_GRANTS = ("    leased = streams & frozenset(current.symbols)\n", "    leased = streams\n")
UNWATCH_ANY = (
    (
        "    if name not in checked.symbols:\n"
        "        return UnwatchDecision(UnwatchOutcome.NOT_LEASED, name, checked, ())\n"
    ),
    "",
)
NO_REGRESSION_GUARD = ("    if now < checked.as_of_ms:\n", "    if False:\n")
ANY_SYMBOL = (
    "        symbol = _SYMBOL.validate_python(value, strict=True)\n",
    "        symbol = value\n",
)
ZERO_LEASE = (
    '        _natural(self.lease_ms, "lease_ms", minimum=1)\n',
    '        _natural(self.lease_ms, "lease_ms", minimum=0)\n',
)
NO_SYMBOL_CEILING = ("minimum=1, maximum=MAX_POLICY_SYMBOLS)", "minimum=1)")
UNORDERED = ("        if symbols != sorted(set(symbols)):\n", "        if False:\n")

Fault = tuple[str, Check, tuple[tuple[str, str], ...]]

SINGLE_FAULTS: tuple[Fault, ...] = (
    ("the default admits a third symbol", check_default_policy, (THREE_BY_DEFAULT,)),
    (
        "the lease never expires",
        check_lease_lapses_at_its_boundary,
        (NEVER_LAPSES, NO_WINDOW_FLOOR),
    ),
    ("a renewal does not extend the lease", check_renewal_extends, (NO_EXTENSION,)),
    (
        "a third symbol is admitted",
        check_third_symbol_refused,
        (NO_FULL_REFUSAL, NO_COUNT_BOUND),
    ),
    (
        "expiry releases a symbol never granted",
        check_releases_name_only_granted_symbols,
        (STREAM_GRANTS,),
    ),
    ("time running backwards passes", check_clock_regression_refused, (NO_REGRESSION_GUARD,)),
    ("a symbol outside the reference grammar passes", check_symbol_grammar, (ANY_SYMBOL,)),
    ("a zero lease passes", check_policy_validated, (ZERO_LEASE,)),
    ("a lapsed lease forms a book", check_book_validated, (NO_WINDOW_FLOOR,)),
    ("the property oracle sees a live lease evicted", check_fixed_replay, (EVICT_LIVE,)),
)

# Further faults on controls that already have one above, each biting its own guard.
EXTRA_FAULTS: tuple[Fault, ...] = (
    ("the default lease is not 60 s", check_default_policy, (LONG_DEFAULT,)),
    (
        "the expiry instant is still live",
        check_lease_lapses_at_its_boundary,
        (BOUNDARY_INCLUSIVE, NO_WINDOW_FLOOR),
    ),
    ("a lease lapses one ms early", check_lease_lapses_at_its_boundary, (EARLY_EXPIRY,)),
    ("an open stream does not extend the lease", check_renewal_extends, (STREAM_NO_EXTENSION,)),
    ("a third symbol evicts a live lease", check_third_symbol_refused, (EVICT_LIVE,)),
    ("the default book takes a third symbol", check_third_symbol_refused, (THREE_BY_DEFAULT,)),
    (
        "unwatch releases another owner's pin",
        check_releases_name_only_granted_symbols,
        (UNWATCH_ANY,),
    ),
    ("the symbol ceiling is gone", check_policy_validated, (NO_SYMBOL_CEILING,)),
    ("more leases than max_symbols form a book", check_book_validated, (NO_COUNT_BOUND,)),
    ("leases out of symbol order form a book", check_book_validated, (UNORDERED,)),
    (
        "the property oracle sees a lease that never expires",
        check_fixed_replay,
        (NEVER_LAPSES, NO_WINDOW_FLOOR),
    ),
    (
        "the property oracle sees a third symbol admitted",
        check_fixed_replay,
        (NO_FULL_REFUSAL, NO_COUNT_BOUND),
    ),
    ("the property oracle sees a renewal not extend", check_fixed_replay, (NO_EXTENSION,)),
    ("the property oracle sees another owner's pin released", check_fixed_replay, (UNWATCH_ANY,)),
)


def _fault_ids(faults: tuple[Fault, ...]) -> list[str]:
    return [name for name, _check, _changes in faults]


@pytest.mark.parametrize(
    ("check", "changes"),
    [(check, changes) for _name, check, changes in SINGLE_FAULTS + EXTRA_FAULTS],
    ids=_fault_ids(SINGLE_FAULTS + EXTRA_FAULTS),
)
def test_a_fault_turns_its_control_red(
    mutant: Mutant, check: Check, changes: tuple[tuple[str, str], ...]
) -> None:
    check(portal_watch_leases)
    _bites(check, mutant(*changes))


def test_every_check_has_a_fault() -> None:
    assert [check for _name, check, _changes in SINGLE_FAULTS] == list(CHECKS)
    names = _fault_ids(SINGLE_FAULTS + EXTRA_FAULTS)
    assert len(set(names)) == len(names)


@pytest.mark.parametrize("rule_fault", [NEVER_LAPSES, BOUNDARY_INCLUSIVE], ids=["never", "at"])
def test_the_expiry_rule_and_the_live_window_each_hold_alone(
    mutant: Mutant, rule_fault: tuple[str, str]
) -> None:
    """Lesson 46: without the book's live window the expiry rule alone still releases at the
    boundary; without the rule the window alone refuses the lapsed book (fail closed, nothing kept
    live). Only the combined fault keeps a lapsed lease, and the boundary control bites it."""
    check_lease_lapses_at_its_boundary(mutant(NO_WINDOW_FLOOR))
    m = mutant(rule_fault)
    book = m.watch(m.LeaseBook.empty(), A, 1_000).book
    assert m.expire(book, 60_999).book.symbols == (A,)
    with pytest.raises(ValueError, match="live window"):
        m.expire(book, 61_000)
    _bites(check_lease_lapses_at_its_boundary, mutant(rule_fault, NO_WINDOW_FLOOR))


def test_the_full_refusal_and_the_count_bound_each_hold_alone(mutant: Mutant) -> None:
    """Lesson 46: without the count bound the full refusal alone refuses the third symbol;
    without the refusal the count bound alone refuses the over-full book (fail closed, nothing
    evicted). Only the combined fault admits the third symbol, and the control bites it."""
    check_third_symbol_refused(mutant(NO_COUNT_BOUND))
    m = mutant(NO_FULL_REFUSAL)
    book = m.watch(m.watch(m.LeaseBook.empty(), A, 0).book, B, 10).book
    with pytest.raises(ValueError, match="more portal leases than max_symbols"):
        m.watch(book, C, 20)
    _bites(check_third_symbol_refused, mutant(NO_FULL_REFUSAL, NO_COUNT_BOUND))


# --- the wire grammar and the owner statement ---------------------------------------------------

GRAMMAR_SAMPLES: Final = (
    "BTCUSDT",
    "BTCUSDT_260327",
    "1000PEPEUSDT",
    chr(0x5E01) + "USDT",
    "X" * 64,
    "X" * 65,
    "BTC-USDT",
    "btcusdt",
    "BTC USDT",
    "BTC\tUSDT",
    "",
)


def _request_accepts(model: type[BaseModel], verb: str, symbol: str) -> bool:
    payload = {"v": 1, "request_id": "r1", "verb": verb, "symbol": symbol}
    try:
        model.model_validate(payload, strict=True)
    except ValidationError:
        return False
    return True


def _wire_accepts(symbol: str) -> bool:
    """The verdict of both market.watch and market.unwatch requests on ``symbol`` (they agree)."""
    watch = _request_accepts(MarketWatchRequest, "market.watch", symbol)
    unwatch = _request_accepts(MarketUnwatchRequest, "market.unwatch", symbol)
    assert watch is unwatch, symbol
    return watch


@pytest.mark.parametrize("symbol", GRAMMAR_SAMPLES)
def test_the_book_takes_exactly_the_symbols_the_watch_requests_carry(symbol: str) -> None:
    accepted = _wire_accepts(symbol)
    assert _refuses_value(partial(portal_watch_leases.portal_symbol, symbol)) is not accepted
    book = portal_watch_leases.LeaseBook.empty()
    assert _refuses_value(partial(portal_watch_leases.watch, book, symbol, 0)) is not accepted


def test_the_samples_hold_both_verdicts() -> None:
    verdicts = {_wire_accepts(symbol) for symbol in GRAMMAR_SAMPLES}
    assert verdicts == {True, False}


def test_the_module_states_that_held_and_planned_symbols_belong_to_other_owners() -> None:
    text = " ".join((portal_watch_leases.__doc__ or "").split())
    assert (
        "Held (PIN_HELD) and planned (PIN_PLAN) symbols belong to OTHER WatchControl owners" in text
    )
    assert "no decision can ever list them in ``released``" in text
