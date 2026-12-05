"""R10 quality and protective bypass properties, and the R11 brain-authority properties of
AMENDMENT 3 with AMD8 M2 (Phase4 property file three).

The AI-origin generators live here: a flaw is one way the authority of an AI entry fails, drawn
from literal ids, scopes and deadlines. Every flawed entry is judged beside its control, the same
entry under a valid registered authority, so a rejection can only come from the flaw.

Multi-venue task MV14c appends the AGGREGATE layer's rule and scope properties across venues
(.cache/mv-design/PLAN.md task MV14; P4 AMENDMENT 7): MVP-3 (one bet per coin, with the
aggregate keys at their registered defaults) and MVP-5 (a stop refuses exactly the venues its
scope covers, and its inverse: a reduction always passes), on books built by construction across
one to three venues (``strategies.mv_draws``, ``strategies.mv_world``).
"""

import re
from dataclasses import dataclass, replace
from decimal import Decimal
from functools import cache
from typing import Any, Final

from hypothesis import event, example, given, settings
from hypothesis import strategies as st

from tests.unit.risk.engine_support import entry_case, on_book, registered_for
from tests.unit.risk.family_support import LONG, SHORT, FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import (
    projected_quality,
    with_candidate_quality,
)
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_modes,
    make_operating,
    make_position,
    make_venue_operating,
    make_working_entry,
)
from tests.unit.risk.strategies import (
    MvDraw,
    MvRow,
    MvVenue,
    MvWorld,
    mv_draws,
    mv_examples,
    mv_policy,
    mv_world,
    mv_world_of,
)
from tests.unit.risk.support import (
    ARMING_ID,
    CLIENT_ORDER_ID,
    DECISION_ID,
    TRADE_ID,
    make_intent,
)
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import AuthorityKind as GuardAuthorityKind
from trader_domain.guard_wire import AuthoritySide
from trader_domain.market_quality import DataState, GlobalState, InputKind
from trader_domain.risk_book import ExposureKind, RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import decide, evaluate, evaluate_gates
from trader_domain.risk_inputs import FastBookUse, ReconciliationStatus, RiskInputs
from trader_domain.risk_intent import (
    AuthorityKind,
    IntentEffect,
    IntentOrigin,
    RiskBook,
    TradeIntent,
)
from trader_domain.risk_limits import FastLimits
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_state import (
    RiskObservation,
    RiskPolicy,
    RiskState,
    Trip,
    TripKind,
    TripSource,
    evaluate_trips,
)
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId

D = Decimal
GOOD_STATES = frozenset({DataState.FRESH, DataState.QUIET, DataState.LAGGING})
GOOD_GLOBALS = frozenset({GlobalState.OK, GlobalState.DEGRADED})
APPROVALS = frozenset({VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED})

# --- AI-origin generators (AMENDMENT 3, AMD8 M2) ------------------------------------------------

CROCKFORD: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PRINTABLE: Final = "".join(chr(code) for code in range(0x21, 0x7F))
# GLOSSARY 2.13 ids written out here; the engine's own pattern and prefix table are not used.
WELL_FORMED: Final = re.compile(r"(?:dec|arm)_[0-9A-HJKMNP-TV-Z]{26}")
PREFIX: Final = {AuthorityKind.PLAN: "dec_", AuthorityKind.ARMING: "arm_"}
OTHER_KIND: Final = {
    AuthorityKind.PLAN: AuthorityKind.ARMING,
    AuthorityKind.ARMING: AuthorityKind.PLAN,
}
CONTROL_REF: Final = {AuthorityKind.PLAN: DECISION_ID, AuthorityKind.ARMING: ARMING_ID}
REGISTRY_KIND: Final = {
    AuthorityKind.PLAN: GuardAuthorityKind.PLAN,
    AuthorityKind.ARMING: GuardAuthorityKind.ARMING,
}
AUTHORITY_FIELDS: Final = (
    "authority_ref",
    "authority_kind",
    "authority_valid_until_utc_ns",
    "authority_scope",
)
# ENTER is ENTER_LONG or ENTER_SHORT by side; MOVE_PROTECTION is always a widening stop here.
ENTRY_ACTIONS: Final = ("ENTER", "ADD", "REPLACE_ENTRY", "MOVE_PROTECTION")
CONDITIONS: Final = (
    "missing",
    "malformed",
    "unregistered",
    "expired",
    "out of scope",
    "lab assumed",
)
SPEC: Final = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
OTHER_SYMBOLS: Final = ("ETHUSDT", "SOLUSDT", "XAUUSDT")
OTHER_FAMILIES: Final = tuple(
    family
    for family in ContractFamily
    if family not in {ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}
)
ULIDS: Final = st.text(alphabet=CROCKFORD, min_size=26, max_size=26)
VALID_UNTIL: Final = NOW_UTC_NS + 3600 * NS_PER_S
"""The control's deadline, an hour ahead of the evaluation time."""
MAX_GUARD_AGE_NS: Final = 3 * NS_PER_S
"""risk.guard.facts_max_age_ms of the fixture policy (3,000 ms): guard facts this old are fresh."""


@dataclass(frozen=True, slots=True)
class Flaw:
    """One way the authority of an AI entry fails amendment 3 (AMD8 M2).

    ``intent`` replaces authority fields of the intent (JSON values), ``row`` replaces fields of
    the registry row that matches the control, ``keys`` are the ids that row is registered under
    (None: the flawed intent's own id, or the control's when the intent has none),
    ``margin_ns`` replaces risk.guard.authority_margin_ms of the policy and the guard facts are
    ``guard_age_ns`` older than the evaluation time (still fresh).
    """

    condition: str
    intent: tuple[tuple[str, Any], ...] = ()
    row: tuple[tuple[str, Any], ...] = ()
    keys: tuple[str, ...] | None = None
    margin_ns: int | None = None
    guard_age_ns: int = 0


@dataclass(frozen=True, slots=True)
class FlawedEntry:
    action: str
    side: PositionDirection
    book: RiskBook
    kind: AuthorityKind
    flaw: Flaw


def subsets[T](
    items: tuple[T, ...], *, nonempty: bool = False, proper: bool = False
) -> st.SearchStrategy[tuple[T, ...]]:
    """A subset of ``items`` in their order (a strict one when ``proper``), drawn as a bit mask:
    no draw is ever rejected."""
    return st.integers(1 if nonempty else 0, 2 ** len(items) - (2 if proper else 1)).map(
        lambda mask: tuple(item for index, item in enumerate(items) if mask >> index & 1)
    )


def missing() -> st.SearchStrategy[Flaw]:
    """One or more of the four authority fields absent."""
    return subsets(AUTHORITY_FIELDS, nonempty=True).map(
        lambda names: Flaw("missing", intent=tuple((name, None) for name in names))
    )


def malformed(kind: AuthorityKind) -> st.SearchStrategy[Flaw]:
    """A reference that is not a ``kind`` id, registered under that very text."""
    own, other = PREFIX[kind], PREFIX[OTHER_KIND[kind]]
    prefixes = ("", "dec", "arm", "dec-", "arm-", "DEC_", "ARM_", "plan_", "opp_", "trd_", "lva_")
    refs = st.one_of(
        ULIDS.map(lambda ulid: other + ulid),
        st.tuples(st.sampled_from(prefixes), ULIDS).map("".join),
        st.text(alphabet=CROCKFORD, max_size=40)
        .filter(lambda ulid: len(ulid) != 26)
        .map(lambda ulid: own + ulid),
        st.tuples(ULIDS, st.integers(0, 25), st.sampled_from("ILOUilou-_.")).map(
            lambda item: own + item[0][: item[1]] + item[2] + item[0][item[1] + 1 :]
        ),
        st.text(alphabet=PRINTABLE, min_size=1, max_size=64).filter(
            lambda text: WELL_FORMED.fullmatch(text) is None
        ),
    )
    return refs.map(lambda ref: Flaw("malformed", intent=(("authority_ref", ref),)))


def one_part(parts: dict[str, st.SearchStrategy[Flaw]]) -> st.SearchStrategy[Flaw]:
    """One of ``parts``, the part drawn first so that each is about as frequent as the others."""
    return st.sampled_from(tuple(parts)).flatmap(lambda name: parts[name])


def unregistered(kind: AuthorityKind) -> st.SearchStrategy[Flaw]:
    """A well-formed id that registered_authorities does not hold, or holds as another kind."""
    own, other = PREFIX[kind], PREFIX[OTHER_KIND[kind]]
    ref = CONTROL_REF[kind]
    ulid = ref.removeprefix(own)
    near = (other + ulid, ref.lower(), ref[:-1], ref + "0", " " + ref)
    elsewhere = st.tuples(subsets(near), st.lists(ULIDS, max_size=2)).map(
        lambda parts: tuple(sorted({*parts[0], *(own + value for value in parts[1])} - {ref}))
    )
    kinds = tuple(item for item in GuardAuthorityKind if item is not REGISTRY_KIND[kind])
    return one_part(
        {
            "other ids only": elsewhere.map(
                lambda keys: Flaw("unregistered: other ids only", keys=keys)
            ),
            "another id": ULIDS.filter(lambda value: value != ulid).map(
                lambda value: Flaw(
                    "unregistered: another id",
                    intent=(("authority_ref", own + value),),
                    keys=(ref,),
                )
            ),
            "another kind": st.sampled_from(kinds).map(
                lambda item: Flaw("unregistered: another kind", row=(("kind", item),))
            ),
        }
    )


@st.composite
def expired(draw: st.DrawFn) -> Flaw:
    """Now at or after valid_until minus the margin: on both sides, or on the intent's own or the
    registered deadline while the other stays far ahead. The guard facts are fresh but may be
    older than now, so a deadline that is still ahead of their time is expired all the same."""
    margin = draw(st.integers(0, 10 * NS_PER_S))
    lag = draw(st.one_of(st.integers(0, margin), st.integers(margin, 10**12)))
    deadline = NOW_UTC_NS + margin - lag
    where = draw(st.sampled_from(("both", "intent", "registry")))
    return Flaw(
        f"expired: {where}",
        intent=() if where == "registry" else (("authority_valid_until_utc_ns", deadline),),
        row=() if where == "intent" else (("valid_until_utc_ns", deadline),),
        margin_ns=margin,
        guard_age_ns=draw(st.integers(0, MAX_GUARD_AGE_NS)),
    )


def scoped(
    part: str,
    *,
    symbols: tuple[str, ...] = (),
    clusters: tuple[tuple[str, ...], ...] = (),
    families: tuple[ContractFamily, ...] = (),
    excluded: tuple[str, ...] = (),
    sides: tuple[PositionDirection, ...],
    row: tuple[tuple[str, Any], ...] = (),
) -> Flaw:
    """An intent scope and the registry row that matches it exactly, then ``row`` on that row."""
    scope = {
        "symbols": list(symbols),
        "clusters": [
            {"name": f"group{index}", "symbols": list(members)}
            for index, members in enumerate(clusters)
        ],
        "families": [family.value for family in families],
        "excluded_symbols": list(excluded),
        "sides": [side.value for side in sides],
    }
    members = (*symbols, *(symbol for group in clusters for symbol in group))
    return Flaw(
        f"out of scope: {part}",
        intent=(("authority_scope", scope),),
        row=(
            ("symbols", tuple(dict.fromkeys(members))),
            ("families", families),
            ("excluded_symbols", excluded),
            ("sides", tuple(AuthoritySide(side.value) for side in sides)),
            *row,
        ),
    )


def out_of_scope(side: PositionDirection) -> st.SearchStrategy[Flaw]:
    """The symbol, side, family or venue outside the scope, or a registered part that differs
    from the intent's scope (which itself covers the entry): wider than it, or a strict subset of
    it (``intent ... wider``, ``intent excludes more``)."""
    symbol = SPEC.symbol  # its own reference symbol (family_case)
    opposite = SHORT if side is LONG else LONG
    others = subsets(OTHER_SYMBOLS, nonempty=True)
    known = tuple(family for family in ContractFamily if family.is_known)
    both = (AuthoritySide.LONG, AuthoritySide.SHORT)

    def registered(
        part: str, field: str, values: st.SearchStrategy[Any]
    ) -> st.SearchStrategy[Flaw]:
        return values.map(lambda value: Flaw(f"out of scope: {part}", row=((field, value),)))

    return one_part(
        {
            "side": st.just(scoped("side", symbols=(symbol,), sides=(opposite,))),
            "symbol": others.map(lambda names: scoped("symbol", symbols=names, sides=(side,))),
            "cluster": others.map(
                lambda names: scoped("cluster", clusters=(names,), sides=(side,))
            ),
            "excluded": st.tuples(st.booleans(), subsets(OTHER_FAMILIES)).map(
                lambda item: scoped(
                    "excluded",
                    symbols=(symbol,) if item[0] else (),
                    families=(ContractFamily.CRYPTO_PERPETUAL, *item[1]),
                    excluded=(symbol,),
                    sides=(side,),
                )
            ),
            "family": subsets(OTHER_FAMILIES, nonempty=True).map(
                lambda names: scoped("family", families=names, sides=(side,))
            ),
            "venue": registered(
                "venue",
                "exclude_venues",
                subsets(tuple(VenueId)).map(
                    lambda venues: tuple(sorted({VenueId.BINANCE, *venues}))
                ),
            ),
            "registered symbols": registered(
                "registered symbols",
                "symbols",
                st.tuples(st.booleans(), others).map(
                    lambda item: ((symbol,) if item[0] else ()) + item[1]
                ),
            ),
            "registered families": registered(
                "registered families", "families", subsets(known, nonempty=True)
            ),
            "registered excluded": registered(
                "registered excluded",
                "excluded_symbols",
                subsets((symbol, *OTHER_SYMBOLS), nonempty=True),
            ),
            "registered sides": registered(
                "registered sides",
                "sides",
                st.sampled_from(
                    (
                        (AuthoritySide(opposite.value),),
                        (AuthoritySide.LONG, AuthoritySide.SHORT),
                    )
                ),
            ),
            "intent symbols wider": others.flatmap(
                lambda names: subsets((symbol, *names), proper=True).map(
                    lambda kept: scoped(
                        "intent symbols wider",
                        symbols=(symbol, *names),
                        sides=(side,),
                        row=(("symbols", kept),),
                    )
                )
            ),
            "intent cluster wider": others.flatmap(
                lambda names: subsets((symbol, *names), proper=True).map(
                    lambda kept: scoped(
                        "intent cluster wider",
                        clusters=((symbol, *names),),
                        sides=(side,),
                        row=(("symbols", kept),),
                    )
                )
            ),
            "intent families wider": subsets(OTHER_FAMILIES).flatmap(
                lambda more: subsets((ContractFamily.CRYPTO_PERPETUAL, *more), proper=True).map(
                    lambda kept: scoped(
                        "intent families wider",
                        families=(ContractFamily.CRYPTO_PERPETUAL, *more),
                        sides=(side,),
                        row=(("families", kept),),
                    )
                )
            ),
            "intent excludes more": others.flatmap(
                lambda names: subsets(names, proper=True).map(
                    lambda kept: scoped(
                        "intent excludes more",
                        symbols=(symbol,),
                        excluded=names,
                        sides=(side,),
                        row=(("excluded_symbols", kept),),
                    )
                )
            ),
            "intent sides wider": subsets(both, proper=True).map(
                lambda kept: scoped(
                    "intent sides wider",
                    symbols=(symbol,),
                    sides=(LONG, SHORT),
                    row=(("sides", kept),),
                )
            ),
        }
    )


def lab_assumed() -> st.SearchStrategy[Flaw]:
    """The lab's assumed arming (hand-off H-5) registered as an ARMING, for PAPER and LIVE."""
    return ULIDS.map(
        lambda ulid: Flaw(
            "lab assumed",
            intent=(("authority_kind", "LAB_ASSUMED_ARMED"), ("authority_ref", "arm_" + ulid)),
            row=(("kind", GuardAuthorityKind.ARMING),),
        )
    )


def flaws(kind: AuthorityKind, side: PositionDirection, condition: str) -> st.SearchStrategy[Flaw]:
    """The flaws of ``condition`` for a ``kind`` control in ``side``."""
    match condition:
        case "missing":
            return missing()
        case "malformed":
            return malformed(kind)
        case "unregistered":
            return unregistered(kind)
        case "expired":
            return expired()
        case "out of scope":
            return out_of_scope(side)
        case "lab assumed":
            return lab_assumed()
        case _:
            raise AssertionError(condition)


@st.composite
def flawed_entries(draw: st.DrawFn) -> FlawedEntry:
    """An AI entry of any action, side, book and kind with one flaw; the lab's assumption is
    drawn for PAPER and LIVE only (the lab's own books admit it, hand-off H-5)."""
    # The condition is drawn first so that each is about as frequent as the others.
    condition = draw(st.sampled_from(CONDITIONS))
    books = (RiskBook.PAPER, RiskBook.LIVE) if condition == "lab assumed" else tuple(RiskBook)
    book = draw(st.sampled_from(books))
    side = draw(st.sampled_from((LONG, SHORT)))
    kind = draw(st.sampled_from(tuple(PREFIX)))
    flaw = draw(flaws(kind, side, condition))
    action = draw(st.sampled_from(ENTRY_ACTIONS))
    return FlawedEntry(action=action, side=side, book=book, kind=kind, flaw=flaw)


@cache
def ai_entry(
    action: str, side: PositionDirection, book: RiskBook, kind: AuthorityKind
) -> FamilyCase:
    """The control: an AI ``action`` in ``side`` on ``book`` at 100 USD under a valid ``kind``
    authority that the guard registry holds. A held .01 position (ADD, MOVE_PROTECTION) or a
    working entry (REPLACE_ENTRY) is in the book; MOVE_PROTECTION widens the stop by 0.5. The
    case is a pure function of the arguments and is never mutated: it is built once for each."""
    long = side is LONG
    held = (
        (
            make_position(
                symbol=SPEC.symbol,
                direction=side,
                quantity=D(".01"),
                entry_price=D(100),
                stop_price=D(99) if long else D(101),
                leverage=1,
                isolated_wallet=D(1),
                liquidation_price=D(".5") if long else D(199),
            ),
        )
        if action in {"ADD", "MOVE_PROTECTION"}
        else ()
    )
    intent, inputs, limits, state, derived, policy = family_case(
        SPEC, price=D(100), direction=side, positions=held
    )
    document = intent.model_dump(mode="json") | {
        "origin": "AI",
        "authority_ref": CONTROL_REF[kind],
        "authority_kind": kind.value,
        "authority_valid_until_utc_ns": VALID_UNTIL,
        "authority_scope": {
            "symbols": [intent.reference_symbol],
            "clusters": [],
            "families": [],
            "excluded_symbols": [],
            "sides": [side.value],
        },
    }
    if action != "ENTER":
        document |= {"action": action, "trade_ref": TRADE_ID, "leg": 1}
    if action == "REPLACE_ENTRY":
        document["target_ref"] = CLIENT_ORDER_ID
        working = make_working_entry(
            symbol=SPEC.symbol,
            direction=side,
            quantity=D(".5"),
            price=D(100),
            stop_price=D(99) if long else D(101),
            trade_ref=TRADE_ID,
        )
        account = inputs.accounts[0].model_copy(update={"working_entries": (working,)})
        inputs = inputs.model_copy(update={"accounts": (account,)})
    if action == "MOVE_PROTECTION":
        document |= {
            "order_kind": None,
            "entry_price": None,
            "time_in_force": None,
            "sizing": None,
            "invalidation_price": None,
            "leverage_request": None,
            "margin_type_pref": None,
            "protection": {
                "stop": {
                    "trigger_price": "98.5" if long else "101.5",
                    "working_type": "MARK_PRICE",
                },
                "take_profits": [],
                "trailing": None,
            },
        }
    intent = TradeIntent.model_validate(document)
    if kind is AuthorityKind.ARMING:
        # This authority-positive control explicitly declares its empty FAST book budget.
        # The shared entry/family factories retain UNKNOWN; no runtime producer is implied.
        inputs = RiskInputs.model_validate(
            {
                **{name: getattr(inputs, name) for name in RiskInputs.model_fields},
                "fast_use": FastBookUse(
                    open_trades=0,
                    day_loss_usd=D(0),
                    day_start_equity_usd=D(10_000),
                    as_of_utc_ns=inputs.now_utc_ns,
                ),
            }
        )
        policy = replace(
            policy,
            fast_limits=FastLimits(
                risk_fraction_of_normal=D(".5"),
                max_open_positions=2,
                daily_loss_fraction=D(".005"),
            ),
        )
    assert policy.guard is not None
    registry = {CONTROL_REF[kind]: registered_for(intent)}
    policy = replace(policy, guard=replace(policy.guard, registered_authorities=registry))
    return on_book((intent, inputs, limits, state, derived, policy), book)


def flawed(control: FamilyCase, flaw: Flaw) -> FamilyCase:
    """``control`` with ``flaw`` applied to its intent, its registry, its margin and the time of
    its guard facts."""
    intent, inputs, limits, state, derived, policy = control
    assert policy.guard is not None
    changed = TradeIntent.model_validate(intent.model_dump(mode="json") | dict(flaw.intent))
    if changed.fast_budget and inputs.fast_use is None:
        # A PLAN control can become a lab-assumed ARMING refusal. Keep the independently
        # declared empty FAST budget known so the financial UNKNOWN is not a second flaw.
        inputs = RiskInputs.model_validate(
            {
                **{name: getattr(inputs, name) for name in RiskInputs.model_fields},
                "fast_use": FastBookUse(
                    open_trades=0,
                    day_loss_usd=D(0),
                    day_start_equity_usd=D(10_000),
                    as_of_utc_ns=inputs.now_utc_ns,
                ),
            }
        )
        policy = replace(
            policy,
            fast_limits=FastLimits(
                risk_fraction_of_normal=D(".5"),
                max_open_positions=2,
                daily_loss_fraction=D(".005"),
            ),
        )
    own = changed.authority_ref if changed.authority_ref is not None else intent.authority_ref
    assert own is not None
    row = replace(registered_for(intent), **dict(flaw.row))
    registry = dict.fromkeys((own,) if flaw.keys is None else flaw.keys, row)
    guard = policy.guard
    assert guard is not None
    assert guard.as_of_ns == inputs.now_utc_ns
    assert policy.max_guard_age_ns == MAX_GUARD_AGE_NS
    policy = replace(
        policy,
        guard=replace(
            guard,
            registered_authorities=registry,
            as_of_ns=inputs.now_utc_ns - flaw.guard_age_ns,
        ),
        authority_margin_ns=policy.authority_margin_ns
        if flaw.margin_ns is None
        else flaw.margin_ns,
    )
    return changed, inputs, limits, state, derived, policy


_P3_CRITICAL_KINDS: Final = (
    InputKind.CONNECTION,
    InputKind.MARK,
    InputKind.BOOK_TOP,
    InputKind.PRICE,
    InputKind.BOOK,
    InputKind.CANDLES,
)
_P3_GOOD_STATES: Final = (DataState.FRESH, DataState.QUIET, DataState.LAGGING)
_P3_BAD_STATES: Final = tuple(state for state in DataState if state not in GOOD_STATES)


@st.composite
def _p3_critical_states(draw: st.DrawFn) -> tuple[DataState, ...]:
    """Balance positive controls with mixed critical faults, without duplicate branches.

    Every bad vector belongs to its unique first-bad index. Earlier inputs are
    good, that input is bad, later inputs may be anything. The other branch is
    wholly good. All six states are consumed by the actual required-input aggregate.
    """
    first_bad = len(_P3_CRITICAL_KINDS)
    if draw(st.booleans()):
        first_bad = draw(st.integers(min_value=0, max_value=first_bad - 1))
    states: list[DataState] = []
    for index in range(len(_P3_CRITICAL_KINDS)):
        choices: tuple[DataState, ...]
        if index < first_bad:
            choices = _P3_GOOD_STATES
        elif index == first_bad:
            choices = _P3_BAD_STATES
        else:
            choices = tuple(DataState)
        states.append(draw(st.sampled_from(choices)))
    return tuple(states)


def _p3_only_bad(kind: InputKind) -> tuple[DataState, ...]:
    """A decisive isolated fault of each required kind beside otherwise FRESH inputs."""
    return tuple(
        DataState.STALE if candidate is kind else DataState.FRESH
        for candidate in _P3_CRITICAL_KINDS
    )


@given(
    states=_p3_critical_states(),
    global_state=st.sampled_from(tuple(GlobalState)),
    forged_open=st.one_of(st.none(), st.booleans()),
)
@example(states=(DataState.FRESH,) * 6, global_state=GlobalState.OK, forged_open=False)
@example(states=(DataState.FRESH,) * 6, global_state=GlobalState.NO_TRADE, forged_open=True)
@example(states=_p3_only_bad(InputKind.CONNECTION), global_state=GlobalState.OK, forged_open=True)
@example(states=_p3_only_bad(InputKind.MARK), global_state=GlobalState.OK, forged_open=True)
@example(states=_p3_only_bad(InputKind.BOOK_TOP), global_state=GlobalState.OK, forged_open=True)
@example(states=_p3_only_bad(InputKind.PRICE), global_state=GlobalState.OK, forged_open=True)
@example(states=_p3_only_bad(InputKind.BOOK), global_state=GlobalState.OK, forged_open=True)
@example(states=_p3_only_bad(InputKind.CANDLES), global_state=GlobalState.OK, forged_open=True)
def test_p3_real_aggregate_quality_and_forged_flags_obey_independent_gate(
    states: tuple[DataState, ...],
    global_state: GlobalState,
    forged_open: bool | None,
) -> None:
    intent, inputs, limits, risk_state, derived, policy = entry_case()
    quality, feed = projected_quality(
        judged_utc_ns=inputs.now_utc_ns,
        states=dict(zip(_P3_CRITICAL_KINDS, states, strict=True)),
        global_state=global_state,
        forged_gate_open=forged_open,
    )
    inputs = with_candidate_quality(inputs, quality, feed)
    # Literal sets form the oracle; neither implementation gate helper supplies it.
    expected = all(state in GOOD_STATES for state in states) and global_state in GOOD_GLOBALS
    event("gate open" if expected else "gate closed")
    report = evaluate_gates(intent, inputs, limits, risk_state, policy)
    assert report.open is expected
    original_codes = {RiskCode(code.value) for code in (*quality.ntc_codes, *feed.ntc_codes)}
    assert original_codes <= set(report.codes)
    answer = evaluate(intent, inputs, limits, risk_state, derived, policy)
    if expected:
        assert answer.approval is not None
        assert answer.verdict.decision in {
            VerdictDecision.APPROVED,
            VerdictDecision.APPROVED_CLIPPED,
        }
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.approval is None
        assert answer.protection_approval is None
        assert set(report.codes) <= set(answer.verdict.reason_codes)


@given(
    action=st.sampled_from(("REDUCE", "CLOSE", "MOVE_PROTECTION", "CANCEL_ENTRY")),
    side=st.sampled_from((PositionDirection.LONG, PositionDirection.SHORT)),
    reduce_percent=st.integers(min_value=1, max_value=99),
    book=st.sampled_from(tuple(RiskBook)),
    origin=st.sampled_from(("MANUAL", "AI")),
    authority=st.sampled_from(("none", *CONDITIONS)).flatmap(
        lambda condition: (
            st.just(Flaw("none", intent=tuple(dict.fromkeys(AUTHORITY_FIELDS).items())))
            if condition == "none"
            else flaws(AuthorityKind.PLAN, LONG, condition)
        )
    ),
)
def test_inverse_valid_reduction_ignores_all_ntcs_trips_nan_stats_and_guard(
    action: str,
    side: PositionDirection,
    reduce_percent: int,
    book: RiskBook,
    origin: str,
    authority: Flaw,
) -> None:
    """INV-20 and AMENDMENT 3: protection never waits for a brain. A reduction of the user's or
    of an AI book, on every book, with no authority or any authority an entry would be refused
    for, and with the guard unavailable, stays APPROVED."""
    _, inputs, _limits, state, _, policy = entry_case()
    long = side is PositionDirection.LONG
    old_stop, tightened_stop = (D(81000), "81518.60") if long else (D(84000), "83000")
    held = make_position(direction=side, stop_price=old_stop)
    working = make_working_entry(
        symbol=held.symbol,
        direction=side,
        price=held.entry_price,
        stop_price=old_stop,
        trade_ref=TRADE_ID,
    )
    protective = action == "MOVE_PROTECTION"
    unordered = protective or action == "CANCEL_ENTRY"
    intent = make_intent(
        book=book.value,
        action=action,
        trade_ref=TRADE_ID,
        target_ref=CLIENT_ORDER_ID if action == "CANCEL_ENTRY" else "NONE",
        origin=origin,
        **dict(authority.intent),
        leg=2,
        sizing=None,
        leverage_request=None,
        margin_type_pref=None,
        invalidation_price=None,
        order_kind=None if unordered else "MARKET",
        entry_price=None,
        time_in_force=None,
        reduce_fraction=str(D(reduce_percent) / D(100)) if action == "REDUCE" else None,
        protection={
            "stop": {"trigger_price": tightened_stop, "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        }
        if protective
        else None,
        timeframe="1h" if protective else None,
    )
    quality, feed = projected_quality(
        judged_utc_ns=inputs.now_utc_ns,
        states={InputKind.MARK: DataState.INVALID, InputKind.BOOK: DataState.GAP},
        global_state=GlobalState.UNKNOWN,
    )
    inputs = with_candidate_quality(inputs, quality, feed)
    market = inputs.markets[0]
    assert market.mark is not None
    # Deliberately schema-invalid fault injection, not a supposedly valid sample.
    poisoned_mark = market.mark.model_copy(update={"mark_price": D("NaN"), "index_price": D("NaN")})
    inputs = inputs.model_copy(
        update={
            "book": book,
            "accounts": (
                make_account(
                    positions=(held,),
                    working_entries=(working,),
                    reconciled=False,
                    modes=make_modes(one_way=False, single_asset_ok=False, trading_locked=True),
                ),
            ),
            "operating": make_operating(
                ai_available=False,
                db_ok=False,
                audit_ok=False,
                malformed_ai_response=True,
            ),
            "venue_operating": (
                make_venue_operating(
                    network_down=True,
                    exchange_degraded=True,
                    exchange_inconsistent=True,
                    reconciliation=ReconciliationStatus.FAILED,
                    unknown_position_symbols=(held.symbol,),
                    clock_usable=False,
                    withdrawal_permission_detected=True,
                ),
            ),
            "markets": (market.model_copy(update={"mark": poisoned_mark}),),
            "instruments": (),
            "brackets": (),
            "fees": (),
        }
    )
    state = state.model_copy(
        update={
            "book": book,
            "trips": tuple(
                Trip(
                    trip_id=f"inverse-{kind.value}",
                    kind=kind,
                    source=TripSource.ENGINE,
                    scope=state.scope,
                    started_ns=inputs.now_utc_ns,
                    flatten=True,
                )
                for kind in TripKind
            ),
            "day": state.day.model_copy(update={"latched": True}),
        }
    )
    policy = replace(
        policy,
        gate_codes=tuple(code for code in RiskCode if code.value.startswith("NTC.")),
        guard=None,
        guard_leverage=None,
    )
    # Limits/statistics may be absent and the poisoned entry fields must not be read
    # or serialized on this path. The held target itself remains well formed.
    answer = evaluate(intent, inputs, None, state, None, policy)
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.book is book
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.reason_codes == ()
    assert answer.approval is None
    assert answer.protection_approval is None
    assert answer.verdict.reservation_id is None
    assert answer.verdict.limit_set_hash is None


@given(entry=flawed_entries())
def test_amd3_no_ai_entry_without_a_valid_registered_authority_is_ever_approved(
    entry: FlawedEntry,
) -> None:
    """AMENDMENT 3 with AMD8 M2: an AI ENTER_LONG, ENTER_SHORT, ADD, REPLACE_ENTRY or widening
    MOVE_PROTECTION on any book is REJECTED with exactly RISK.NO_BRAIN_AUTHORITY when its
    authority is missing, malformed, absent from registered_authorities, expired (now, whatever
    the age of the fresh guard facts, at or after valid_until minus the margin), out of scope or
    registered for another scope (wider or narrower), or the lab's assumption on PAPER or LIVE. The
    control with a valid registered authority is approved, and the user's own order (MANUAL, no
    authority) over the same flawed registry and margin is exempt."""
    event(entry.flaw.condition)
    control = ai_entry(entry.action, entry.side, entry.book, entry.kind)
    approved = decide(*control)
    assert approved.verdict.decision in APPROVALS, approved.verdict.reason_codes
    assert (approved.approval or approved.protection_approval) is not None
    case = flawed(control, entry.flaw)
    intent = case[0]
    if entry.flaw.condition == "malformed":
        assert intent.authority_ref is not None
        assert not (
            intent.authority_ref.startswith(PREFIX[entry.kind])
            and WELL_FORMED.fullmatch(intent.authority_ref) is not None
        )
    answer = decide(*case)
    assert answer.verdict.effect is IntentEffect.RISK_INCREASING
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.NO_BRAIN_AUTHORITY,)
    assert answer.approval is None
    assert answer.protection_approval is None
    assert answer.verdict.reservation_id is None
    # The user's own order carries no authority (an approval refuses a MANUAL one that does).
    manual = intent.model_copy(
        update={"origin": IntentOrigin.MANUAL, **dict.fromkeys(AUTHORITY_FIELDS)}
    )
    exempt = decide(manual, *case[1:])
    assert exempt.verdict.decision in APPROVALS, exempt.verdict.reason_codes


# --- multi-venue task MV14c: MVP-3 and MVP-5 (the AGGREGATE layer's coin rule and stop scopes) --

_MV_BINANCE: Final = VenueId.BINANCE
_MV_BYBIT: Final = VenueId.BYBIT
_MV_OKX: Final = VenueId.OKX
_MV_TEN_K: Final = MvVenue(_MV_BINANCE, D(10_000))
# A stale OKX holding a PEPE-USDT-SWAP short while Binance trades 1000PEPEUSDT: one coin, PEPE.
_MVP3_PEPE: Final = MvDraw(
    venues=(_MV_TEN_K, MvVenue(_MV_OKX, D(5_000), "old")),
    rows=(MvRow(_MV_OKX, ExposureKind.POSITION, "PEPE", SHORT, 300, 500, 2),),
    coin="PEPE",
    request_bp=1_000,
)
# A Bybit reservation of a BTC short: a hedge on another venue is a second bet, never a credit.
_MVP3_HEDGE: Final = MvDraw(
    venues=(_MV_TEN_K, MvVenue(_MV_BYBIT, D(1_000))),
    rows=(MvRow(_MV_BYBIT, ExposureKind.RESERVATION, "BTC", SHORT, 100, 500, 1),),
    coin="BTC",
    request_bp=1_000,
)
# Bybit holds ETH and Binance's own book holds PEPE: BTC is held on no other venue.
_MVP3_FREE: Final = MvDraw(
    venues=(_MV_TEN_K, MvVenue(_MV_BYBIT, D(1_000))),
    rows=(
        MvRow(_MV_BYBIT, ExposureKind.WORKING_ENTRY, "ETH", LONG, 100, 500, 1),
        MvRow(_MV_BINANCE, ExposureKind.POSITION, "PEPE", LONG, 500, 500, 5),
    ),
    coin="BTC",
    request_bp=1_000,
)


@settings(max_examples=mv_examples(4))
@given(draw=mv_draws(), registered=st.booleans())
@example(draw=_MVP3_PEPE, registered=True)
@example(draw=_MVP3_HEDGE, registered=True)
@example(draw=_MVP3_FREE, registered=True)
@example(draw=_MVP3_HEDGE, registered=False)
def test_mvp3_one_bet_per_coin_across_venues(draw: MvDraw, registered: bool) -> None:
    """MVP-3 (conflict C8, Q10): with the aggregate keys at their REGISTERED defaults (read by
    name from trader.config.keys, as the composition root reads them: one bet per coin), an entry
    on Binance is refused with exactly RISK.UNDERLYING_HELD_ON_OTHER_VENUE when ANOTHER venue holds
    its coin: as a position, a resting entry or a reservation, long or short (a hedge is a second
    bet, never a credit), on a stale venue too (at its last snapshot), and through a multiplier
    instrument (1000PEPEUSDT and PEPE-USDT-SWAP are one coin). Otherwise the rule never refuses,
    and with his key OFF it never does."""
    world = mv_world_of(draw)
    policy = mv_policy() if registered else mv_policy(one_venue_per_underlying=False)
    case = world.entry(_MV_BINANCE, draw.coin, draw.request_bp)
    answer = decide(*case, aggregate=world.scope(policy))
    held = {
        row.venue for row in draw.rows if row.coin == draw.coin and row.venue is not _MV_BINANCE
    }
    if registered and held:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
        assert answer.approval is None
    else:
        assert RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE not in answer.verdict.reason_codes


_MVP5_SLOTS: Final = (None, _MV_BINANCE, _MV_BYBIT, _MV_OKX)
"""The state slots of the MVP-5 book: AGGREGATE and each venue's."""
_MVP5_CODES: Final = {
    TripKind.DAILY_LOSS: RiskCode.LIMIT_DAILY_LOSS,
    TripKind.DRAWDOWN: RiskCode.LIMIT_DRAWDOWN,
    TripKind.LOSS_VELOCITY: RiskCode.LIMIT_LOSS_VELOCITY,
    TripKind.CONSECUTIVE_LOSSES: RiskCode.LIMIT_CONSECUTIVE_LOSSES,
}
"""The reason code a stop of each loss kind adds beside RISK.KILL_SWITCH_ACTIVE (plan R8)."""
_MVP5_HELD: Final = MvRow(_MV_BINANCE, ExposureKind.POSITION, "ETH", LONG, 500, 500, 5)
"""Binance's own ETH long, which the reduction of MVP-5 closes."""
_MVP5_STOPS: Final = st.tuples(
    st.lists(st.sampled_from(tuple(TripKind)), unique=True, max_size=3),
    st.integers(min_value=0, max_value=100),
)
"""What a slot is observed with: the conditions its caller reports (any stop kind) and how far
its equity fell, in percent."""


@cache
def _mvp5_world() -> MvWorld:
    """The MVP-5 book (frozen facts, built once): Binance's 10,000 USD holding its ETH long,
    Bybit's 1,000 and OKX's 5,000, every fact read now."""
    return mv_world(
        (_MV_TEN_K, MvVenue(_MV_BYBIT, D(1_000)), MvVenue(_MV_OKX, D(5_000))), (_MVP5_HELD,)
    )


@cache
def _mvp5_clean() -> GateAnswer:
    """The BTC entry on Binance under the MVP-5 book's clean slots (computed once)."""
    world = _mvp5_world()
    return decide(*world.entry(_MV_BINANCE, "BTC", 1_000), aggregate=world.scope(mv_policy()))


def _mvp5_slot(
    world: MvWorld, venue: VenueId | None, kinds: list[TripKind], loss: int
) -> RiskState:
    """The slot of ``venue`` (AGGREGATE for None) observed now with ``kinds`` reported and its
    equity ``loss`` percent below its start. Binance's own slot is never marked down: a loss there
    moves its venue layer's own sizing (the drawdown brake), which is P4's, not MVP-5's."""
    if venue is None:
        start = next(item for item in world.states if item.scope == RiskScope.aggregate())
    else:
        start = world.state(venue)
    if venue is _MV_BINANCE:
        loss = 0
    equity = start.ledger.equity * (100 - loss) / 100
    observation = RiskObservation(now_ns=NOW_UTC_NS, equity=equity, active_conditions=tuple(kinds))
    return evaluate_trips(start, observation, RiskPolicy()).state


@settings(max_examples=mv_examples(4))
@given(stops=st.tuples(*(st.one_of(st.just(([], 0)), _MVP5_STOPS) for _ in _MVP5_SLOTS)))
@example(stops=(([], 0), ([], 0), ([], 15), ([], 0)))
@example(stops=(([], 40), ([], 0), ([], 0), ([], 0)))
@example(stops=(([], 0), ([], 0), ([TripKind.USER_STOP], 0), ([], 0)))
@example(stops=(([], 0), ([], 0), ([TripKind.DATA_OUTAGE, TripKind.LOSS_VELOCITY], 10), ([], 0)))
@example(stops=(([], 0), ([TripKind.EXCHANGE_FAULT], 0), ([], 0), ([], 0)))
def test_mvp5_a_stop_refuses_the_venues_its_scope_covers_and_a_reduction_always_passes(
    stops: tuple[tuple[list[TripKind], int], ...],
) -> None:
    """MVP-5 (P4 AMENDMENT 7, each exchange stops alone): with stops engaged on the AGGREGATE slot
    and on each venue's slot (any kind a caller reports, and the loss trips and daily latch of a
    fall in equity), an entry on Binance is refused RISK.KILL_SWITCH_ACTIVE, with the code of each
    loss kind among them, exactly when some stop's scope covers Binance (AGGREGATE, or Binance
    itself: the HUMAN-only stops and the total-loss stop are AGGREGATE-scoped wherever they
    engaged); a stop scoped to Bybit or OKX alone leaves the answer the clean book's, size and
    rows. The inverse: a reduction of Binance's own position (a CLOSE) passes under the same stops,
    exactly as it does without the AGGREGATE layer."""
    world = _mvp5_world()
    slots = tuple(
        _mvp5_slot(world, venue, kinds, loss)
        for venue, (kinds, loss) in zip(_MVP5_SLOTS, stops, strict=True)
    )
    policy = mv_policy()
    intent, inputs, limits, _, derived, entry_policy = world.entry(_MV_BINANCE, "BTC", 1_000)
    own = next(item for item in slots if item.scope == RiskScope.of_venue(_MV_BINANCE))
    stopped = world.scope(policy, states=slots)
    answer = decide(intent, inputs, limits, own, derived, entry_policy, aggregate=stopped)
    clean = _mvp5_clean()
    trips = [trip for slot in slots for trip in slot.trips]
    covering = [trip for trip in trips if trip.scope.venue in {None, _MV_BINANCE}]
    codes = set(answer.verdict.reason_codes)
    if covering:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert RiskCode.KILL_SWITCH_ACTIVE in codes
        expected = {_MVP5_CODES[trip.kind] for trip in covering if trip.kind in _MVP5_CODES}
        assert expected <= codes
        others = {_MVP5_CODES[trip.kind] for trip in trips if trip.kind in _MVP5_CODES}
        assert not (others - expected) & codes
    else:
        fields = ("decision", "reason_codes", "approved_quantity", "binding_constraint")
        assert {name: getattr(answer.verdict, name) for name in fields} == {
            name: getattr(clean.verdict, name) for name in fields
        }
        assert answer.verdict.utilization == clean.verdict.utilization
        assert answer.verdict.decision in APPROVALS
    close = make_intent(
        action="CLOSE",
        trade_ref="trd_01JF0000000000000000000000",
        symbol="ETHUSDT",
        reference_symbol="ETHUSDT",
        leg=2,
        sizing=None,
        leverage_request=None,
        margin_type_pref=None,
        invalidation_price=None,
        protection=None,
        timeframe=None,
    )
    plain = evaluate(close, inputs, limits, own, derived, entry_policy)
    reduced = evaluate(close, inputs, limits, own, derived, entry_policy, aggregate=stopped)
    assert reduced.verdict.effect is IntentEffect.RISK_REDUCING
    assert reduced.verdict.decision is VerdictDecision.APPROVED
    assert reduced == plain


# KR12 MVP-9: the USD venue's FX state cannot alter the other venue's entry quantity.
@given(price_tick=st.integers(90000, 110000))
@example(price_tick=95000)
@example(price_tick=110000)
def test_kr12_usdt_only_collateral_keeps_other_venue_entry_independent_of_basis(
    price_tick: int,
) -> None:
    from tests.unit.risk.test_kr12_aggregate import component_pool, with_settlement  # noqa: PLC0415 - append-only KR12 extension
    from tests.unit.risk.test_kr12_composition import settlement_case  # noqa: PLC0415 - append-only KR12 extension
    from trader_domain.risk_verify import verify_approval  # noqa: PLC0415 - append-only KR12 extension

    price = D(price_tick).scaleb(-5)
    case, scope = settlement_case(price=str(price))
    bare = case[1].model_copy(update={"accounts": (case[1].accounts[0],)})
    inputs = with_settlement(
        bare, component_pool(quantity="191.2", price=str(price)), price=str(price)
    )
    control = evaluate(*entry_case())
    answer = evaluate(case[0], inputs, *case[2:], aggregate=scope)
    assert control.approval is not None
    assert answer.approval is not None
    assert answer.approval.quantity == control.approval.quantity
    assert verify_approval(case[0], inputs, *case[2:], answer, aggregate=scope)
    assert RiskCode.SETTLEMENT_BASIS_EXTREME not in answer.verdict.reason_codes
