"""The trigger vocabulary TV v1 (plan 6.6, task OP6 lane E): kinds, records, plans, ids, B2.

The 34 kinds are pinned in order against the trigger oracle's own table (an independent copy);
every refusal of the validator is a value with a code, and each code is reached by a named case
(T-SEQ-11: free text and an unknown kind are refused). The plan id is recomputed here from
hand-written canonical bytes, the standard library's base32 and the Crockford letter map, never
from the code under test. The B2 migration is fed real ``brain_outputs.Trigger`` models.

OP6-R part 1 (PLAN amendment LR-10 items 5 (b) and 8 (a)): V6 LIQ_FLOW takes GE only and never
stands in an INVALIDATION; the re-pinned kind table differs from lane E's (kept as test data in
``data/kind_table_lane_e.json``) in the V6 row alone; a ref-less S1 is refused in every block.

OP6-R part 2a (PLAN amendment LR-1, LR-2, LR-6, LR-10 item 8 (a)): B2's VOLUME_RATIO migrates to
V1 over one bar of its timeframe; C6 names the five session types (never UNKNOWN); S5 needs a ref
and a timeframe and stays refused until its producer lands; every SAMPLE or ESTIMATE kind is a
market condition (an ARM of S11 alone is refused). The re-pinned kind table differs from lane
E's in exactly C6, S5 and V6, and from round 1's (``data/kind_table_op6r1.json``) in exactly C6's
refs and S5's tf, ref and refs. Product and oracle agree on every vocabulary case.

OP6-R part 2a with OP7-C (PLAN amendment LR-2, LR-10 item 2 (d)): S5's producer
(``scan_features.donchian_break``) landed, so S5 IS UP and IS DOWN with a timeframe are admitted
in ARM, ALL, ANY and INVALIDATION; S5 without a ref stays REF_REQUIRED, without a timeframe
FRAME_REQUIRED, and INSIDE is never a ref. An S5-only TRIGGER satisfies the strict DATA price
predicate (the same plan without S5 is refused NO_DATA_PRICE_PREDICATE). The kinds without an
admissible ref are exactly S4, S6 and S8; the kind table is unchanged by this step.
"""

import base64
import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Final

import pytest

from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.bridge import product_predicate, product_spec
from tests.unit.trigger.support.plans import SYMBOL, T0, cross_up, ocross, oplan, pred, spec
from trader_domain.brain_outputs import (
    BtcState,
    CrossConfirm,
    CrossDirection,
    Trigger,
    TriggerKind,
    VolumeFrame,
)
from trader_domain.brain_outputs import PriceSource as B2Source
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import PositionDirection
from trader_domain.market_models import SessionType
from trader_domain.plan_vocab import (
    DATA_PRICE_KINDS,
    KIND_RULES,
    PLAN_KEYS,
    PREDICATE_KEYS,
    UNPINNED_REF_KINDS,
    WINDOWS_S,
    AdmittedPlan,
    B2Migration,
    BarFrame,
    Block,
    DataGrade,
    FaultCode,
    FieldUse,
    KindGroup,
    PlanAction,
    PlanOrigin,
    PlanRefusal,
    PlanSpec,
    Predicate,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    PriceGround,
    PriceSource,
    admit_plan,
    grounding_faults,
    migrate_b2_triggers,
    plan_id_of,
    plan_record,
    plan_spec_of,
    predicate_of,
    predicate_record,
    validate_plan,
    validate_predicate,
)
from trader_domain.risk_intent import AuthorityKind

K = PredicateKind
OP = PredicateOp
U = PredicateUnit
GE, LE, IS = OP.GE, OP.LE, OP.IS

# --- the kind table ------------------------------------------------------------------------------

GROUP_OF_ORACLE: Final = {
    "PRICE": KindGroup.PRICE,
    "FLOW": KindGroup.FLOW,
    "DERIV": KindGroup.DERIVATIVES,
    "CLOCK": KindGroup.CLOCK,
    "STATE": KindGroup.STATE,
}
GRADE_OF_ORACLE: Final = {
    "DATA": DataGrade.DATA,
    "ESTIMATE": DataGrade.ESTIMATE,
    "SAMPLE": DataGrade.SAMPLE,
    "SCAN": DataGrade.SCAN,
}
KIND_TABLE_SHA256: Final = "8d684a92845668094f194b9d46d32a81558806491b31c75bc12ab5070cf3f0ab"
LANE_E_TABLE_SHA256: Final = "53a73559ba3e42158fbdfad2a9080ac2211cbda2625ef6ca2f172112b0b3a31a"
"""The digest pinned by lane E (PR24), before the lead readings of 2026-10-29."""
LANE_E_TABLE_PATH: Final = Path(__file__).resolve().parent / "data" / "kind_table_lane_e.json"
OP6R1_TABLE_SHA256: Final = "d37197969522347c8f06b93209ef84a34d4f6e10ba93b236d030cf467eddbe29"
"""The digest pinned by OP6-R part 1 (V6 GE only, never in an INVALIDATION)."""
OP6R1_TABLE_PATH: Final = Path(__file__).resolve().parent / "data" / "kind_table_op6r1.json"
OPS_COLUMN: Final = 4
FRAME_COLUMN: Final = 8
REF_COLUMN: Final = 10
BLOCKS_COLUMN: Final = 11
REFS_COLUMN: Final = 16
SESSION_TOKENS: Final = ("PRE_MARKET", "REGULAR", "AFTER_MARKET", "OVERNIGHT", "NO_TRADING")
"""PLAN amendment LR-2: C6's refs, spelled here (the Phase 3 SessionType without UNKNOWN)."""


def _kind_table() -> list[list[object]]:
    return [
        [
            kind.value,
            rule.code,
            rule.group.value,
            rule.grade.value,
            sorted(op.value for op in rule.ops),
            sorted(unit.value for unit in rule.units),
            rule.scope.value,
            rule.source.value,
            rule.frame.value,
            rule.window.value,
            rule.ref.value,
            sorted(block.value for block in rule.blocks),
            sorted(block.value for block in rule.not_blocks),
            None if rule.low is None else str(rule.low),
            None if rule.high is None else str(rule.high),
            rule.whole,
            sorted(rule.refs),
        ]
        for kind, rule in KIND_RULES.items()
    ]


def test_the_34_kinds_are_the_oracles_in_order_with_codes_groups_and_grades() -> None:
    assert [kind.value for kind in PredicateKind] == list(oracle.KINDS)
    assert len(PredicateKind) == 34
    assert list(KIND_RULES) == list(PredicateKind)
    for kind, (code, group, grade) in oracle.KINDS.items():
        rule = KIND_RULES[PredicateKind(kind)]
        assert (rule.code, rule.group, rule.grade) == (
            code,
            GROUP_OF_ORACLE[group],
            GRADE_OF_ORACLE[grade],
        ), kind


def _table_digest(table: list[list[object]]) -> str:
    return hashlib.sha256(json.dumps(table, separators=(",", ":")).encode()).hexdigest()


def test_the_kind_table_is_pinned_append_only() -> None:
    """Any change of a kind's rule changes this digest; a new kind appends a row."""
    assert _table_digest(_kind_table()) == KIND_TABLE_SHA256


def _changed_rows(
    previous: list[list[object]], current: list[list[object]]
) -> dict[str, list[int]]:
    """The kinds whose row changed, with the indices of their changed columns."""
    assert [row[0] for row in current] == [row[0] for row in previous]
    return {
        str(new[0]): [i for i, (a, b) in enumerate(zip(old, new, strict=True)) if a != b]
        for old, new in zip(previous, current, strict=True)
        if old != new
    }


def _table(path: Path, digest: str) -> list[list[object]]:
    table: list[list[object]] = json.loads(path.read_text(encoding="utf-8"))
    assert _table_digest(table) == digest
    return table


def test_the_repinned_kind_table_differs_from_lane_es_in_c6_s5_and_v6_only() -> None:
    """LR-10 item 8 (a): the re-pin cannot absorb another row. Lane E's table is test data (its
    own digest is lane E's pin); since then exactly C6, S5 and V6 changed."""
    previous = _table(LANE_E_TABLE_PATH, LANE_E_TABLE_SHA256)
    current = _kind_table()
    changed = _changed_rows(previous, current)
    assert set(changed) == {"SESSION_STATE", "DONCHIAN_BREAK", "LIQ_FLOW"}
    old, new = next((o, n) for o, n in zip(previous, current, strict=True) if n[0] == "LIQ_FLOW")
    assert changed["LIQ_FLOW"] == [OPS_COLUMN, BLOCKS_COLUMN]
    assert (old[OPS_COLUMN], new[OPS_COLUMN]) == (["GE", "LE"], ["GE"])
    assert old[BLOCKS_COLUMN] == ["arm", "invalidation", "trigger.all", "trigger.any"]
    assert new[BLOCKS_COLUMN] == ["arm", "trigger.all", "trigger.any"]


def test_the_repinned_kind_table_differs_from_round_1s_in_c6s_refs_and_s5s_tf_ref_refs() -> None:
    """LR-10 item 8 (a) for this slice (LR-2): round 1's table is test data; C6 gained its refs,
    S5 a required tf and a required ref with refs UP and DOWN; nothing else changed."""
    previous = _table(OP6R1_TABLE_PATH, OP6R1_TABLE_SHA256)
    current = _kind_table()
    changed = _changed_rows(previous, current)
    assert changed == {
        "SESSION_STATE": [REFS_COLUMN],
        "DONCHIAN_BREAK": [FRAME_COLUMN, REF_COLUMN, REFS_COLUMN],
    }
    rows = {str(row[0]): (old, row) for old, row in zip(previous, current, strict=True)}
    c6_old, c6_new = rows["SESSION_STATE"]
    assert (c6_old[REFS_COLUMN], c6_new[REFS_COLUMN]) == ([], sorted(SESSION_TOKENS))
    s5_old, s5_new = rows["DONCHIAN_BREAK"]
    assert [s5_old[i] for i in (FRAME_COLUMN, REF_COLUMN, REFS_COLUMN)] == [
        "OPTIONAL",
        "OPTIONAL",
        [],
    ]
    assert [s5_new[i] for i in (FRAME_COLUMN, REF_COLUMN, REFS_COLUMN)] == [
        "REQUIRED",
        "REQUIRED",
        ["DOWN", "UP"],
    ]


def test_the_record_enumerations_are_plan_6_6s() -> None:
    assert [s.value for s in PriceSource] == list(oracle.SOURCES)
    assert [f.value for f in BarFrame] == list(oracle.TFS)
    assert {f.value: f.milliseconds for f in BarFrame if f is not BarFrame.NONE} == oracle.TF_MS
    assert WINDOWS_S == oracle.WINDOWS
    assert [o.value for o in PredicateOp] == list(oracle.OPS)
    assert [u.value for u in PredicateUnit] == list(oracle.UNITS)
    assert PREDICATE_KEYS == (
        "kind",
        "symbol",
        "source",
        "tf",
        "window_s",
        "op",
        "value",
        "unit",
        "ref",
    )


# --- one valid predicate per kind ----------------------------------------------------------------

VALID: Final = {
    K.PRICE_CROSS: (
        pred(K.PRICE_CROSS, OP.CROSS_DOWN, "2000", U.PRICE, source=PriceSource.MARK),
        Block.ALL,
    ),
    K.PRICE_LEVEL: (pred(K.PRICE_LEVEL, GE, "2000", U.PRICE, source=PriceSource.MID), Block.ALL),
    K.RETURN: (pred(K.RETURN, GE, "3", U.SIGMA, source=PriceSource.LAST, window_s=60), Block.ALL),
    K.HOUR_TO_DATE: (pred(K.HOUR_TO_DATE, GE, "40", U.BPS), Block.ALL),
    K.RANGE_POSITION: (pred(K.RANGE_POSITION, LE, "0.2", U.FRACTION, tf=BarFrame.H1), Block.ALL),
    K.VOLUME_RATIO: (
        pred(K.VOLUME_RATIO, GE, "3", U.RATIO, tf=BarFrame.M5, window_s=900),
        Block.ALL,
    ),
    K.TAKER_IMBALANCE: (pred(K.TAKER_IMBALANCE, GE, "0.3", U.RATIO, tf=BarFrame.M1), Block.ALL),
    K.BOOK_IMBALANCE: (pred(K.BOOK_IMBALANCE, GE, "-0.5", U.RATIO), Block.ALL),
    K.SPREAD: (pred(K.SPREAD, LE, "10", U.BPS), Block.ALL),
    K.DEPTH: (pred(K.DEPTH, GE, "50000", U.USD), Block.ALL),
    K.LIQ_FLOW: (pred(K.LIQ_FLOW, GE, "1000000", U.USD, window_s=60), Block.ALL),
    K.OI_CHANGE: (pred(K.OI_CHANGE, GE, "0.02", U.FRACTION, window_s=300), Block.ALL),
    K.FUNDING: (pred(K.FUNDING, GE, "1", U.BPS), Block.ALL),
    K.TIME_TO_FUNDING: (pred(K.TIME_TO_FUNDING, LE, "300", U.SECONDS), Block.ALL),
    K.PREMIUM: (pred(K.PREMIUM, LE, "-5", U.BPS), Block.ALL),
    K.BASIS: (pred(K.BASIS, GE, "20", U.BPS), Block.ALL),
    K.MINUTE_OF_HOUR: (pred(K.MINUTE_OF_HOUR, GE, "50", U.RATIO), Block.ALL),
    K.HOUR_OF_DAY: (pred(K.HOUR_OF_DAY, LE, "23", U.RATIO), Block.ALL),
    K.DAY_OF_WEEK: (pred(K.DAY_OF_WEEK, GE, "1", U.RATIO), Block.ALL),
    K.TIME_TO_HOUR_CLOSE: (pred(K.TIME_TO_HOUR_CLOSE, LE, "600", U.SECONDS), Block.ALL),
    K.EVENT_WINDOW: (pred(K.EVENT_WINDOW, IS, "0", U.STATE), Block.ALL),
    K.SESSION_STATE: (pred(K.SESSION_STATE, IS, "1", U.STATE, ref="REGULAR"), Block.ARM),
    K.BTC_SHOCK: (pred(K.BTC_SHOCK, IS, "0", U.STATE, ref="SHOCK_DOWN"), Block.ARM),
    K.BTC_CALM: (pred(K.BTC_CALM, IS, "1", U.STATE), Block.ALL),
    K.REGIME_IS: (pred(K.REGIME_IS, IS, "0", U.STATE, ref="STRESS"), Block.ALL),
    K.DONCHIAN_BREAK: (
        pred(K.DONCHIAN_BREAK, IS, "1", U.STATE, tf=BarFrame.H1, ref="UP"),
        Block.ALL,
    ),
    K.COMPRESSION: (pred(K.COMPRESSION, IS, "1", U.STATE, tf=BarFrame.M5), Block.ARM),
    K.CHANGE_ALARM: (pred(K.CHANGE_ALARM, IS, "1", U.STATE), Block.INVALIDATION),
    K.BREADTH: (pred(K.BREADTH, GE, "0.6", U.FRACTION), Block.ARM),
    K.LIQ_CLUSTER_DIST: (pred(K.LIQ_CLUSTER_DIST, LE, "50", U.BPS), Block.INVALIDATION),
    K.SURGE_ALARM: (pred(K.SURGE_ALARM, IS, "1", U.STATE), Block.ARM),
}


def test_every_kind_but_s4_s6_and_s8_has_a_valid_example() -> None:
    """LR-2: the kinds without an admissible ref are exactly S4, S6 and S8 (no task has pinned
    their enums); S5 left them when its producer landed (OP7-C) and has a valid example."""
    unpinned = {K.TREND_STATE, K.RANGE_STATE, K.VOL_REGIME}
    assert set(UNPINNED_REF_KINDS) == unpinned
    assert set(VALID) == set(PredicateKind) - unpinned
    assert K.DONCHIAN_BREAK in VALID


@pytest.mark.parametrize("kind", sorted(UNPINNED_REF_KINDS))
def test_a_kind_without_an_admissible_ref_is_refused_with_any_ref(kind: PredicateKind) -> None:
    """Plan 6.6: "ref: a state enum or NONE"; S4, S6 and S8 have no pinned enum (LR-2): every
    ref is refused and so is the ref-less form."""
    for ref in ("UP", "DOWN", "OPEN", "INSIDE", "LOW"):
        named = pred(kind, IS, "1", U.STATE, tf=BarFrame.H1, ref=ref)
        assert _fault_codes(named, Block.ALL) == {FaultCode.REF_NOT_FOR_KIND}, ref
        oracle_errs = oracle.validate_predicate(_oracle_pred(named), "p")
        assert oracle_errs == [f"p: {kind.value} ref {ref} is not in its pinned enum"]
    bare = pred(kind, IS, "1", U.STATE, tf=BarFrame.H1)
    assert _fault_codes(bare, Block.ALL) == {FaultCode.REF_REQUIRED}
    assert oracle.validate_predicate(_oracle_pred(bare), "p") == [f"p: {kind.value} needs a ref"]


def _oracle_pred(predicate: Predicate) -> oracle.Pred:
    """The oracle's record of a product predicate (the bridge maps it back exactly)."""
    record = oracle.Pred(
        predicate.kind.value,
        predicate.op.value,
        str(predicate.value),
        predicate.unit.value,
        symbol=predicate.symbol,
        source=predicate.source.value,
        tf=predicate.tf.value,
        window_s=predicate.window_s,
        ref=predicate.ref,
    )
    assert product_predicate(record) == predicate
    return record


@pytest.mark.parametrize("block", [Block.ARM, Block.ALL, Block.ANY, Block.INVALIDATION])
@pytest.mark.parametrize("ref", SESSION_TOKENS)
def test_c6_names_each_of_the_five_session_types(ref: str, block: Block) -> None:
    """LR-2: C6 SESSION_STATE is pinned to the Phase 3 session types without UNKNOWN."""
    session = pred(K.SESSION_STATE, IS, "1", U.STATE, ref=ref)
    assert _fault_codes(session, block) == set()
    assert oracle.validate_predicate(_oracle_pred(session), "p") == []
    assert isinstance(admit_plan(spec((cross_up("2000"), session))), AdmittedPlan)
    assert oracle.validate_plan(oplan("c6", (ocross("2000"), _oracle_pred(session)))) == []


@pytest.mark.parametrize("ref", ["UNKNOWN", "OPEN", "ASIA", "REGULAR_HOURS", "NONE"])
def test_c6_refuses_unknown_an_invented_token_and_no_ref(ref: str) -> None:
    session = pred(K.SESSION_STATE, IS, "1", U.STATE, ref=ref)
    code = FaultCode.REF_REQUIRED if ref == "NONE" else FaultCode.REF_NOT_FOR_KIND
    assert _fault_codes(session, Block.ALL) == {code}
    errs = oracle.validate_predicate(_oracle_pred(session), "p")
    if ref == "NONE":
        assert errs == ["p: SESSION_STATE needs a ref"]
    else:
        assert errs == [f"p: SESSION_STATE ref {ref} is not in its pinned enum"]
    refused = admit_plan(spec((cross_up("2000"), session)))
    assert isinstance(refused, PlanRefusal)
    assert refused.codes == {code}
    assert oracle.validate_plan(oplan("c6", (ocross("2000"), _oracle_pred(session)))) != []


def test_c6s_refs_are_the_phase_3_session_types_without_unknown() -> None:
    """The product derives C6's refs from market_models.SessionType; this spelling pins them."""
    assert {s.value for s in SessionType} - {"UNKNOWN"} == set(SESSION_TOKENS)
    assert KIND_RULES[K.SESSION_STATE].refs == set(SESSION_TOKENS)
    assert "UNKNOWN" not in KIND_RULES[K.SESSION_STATE].refs


S5_BLOCKS: Final = (Block.ARM, Block.ALL, Block.ANY, Block.INVALIDATION)


def _s5(ref: str = "NONE", tf: BarFrame = BarFrame.H1) -> Predicate:
    return pred(K.DONCHIAN_BREAK, IS, "1", U.STATE, tf=tf, ref=ref)


def _with_in(predicate: Predicate, block: Block) -> PlanSpec:
    """A brain plan holding ``predicate`` in ``block``, beside a cross in its TRIGGER.all."""
    if block is Block.ARM:
        return spec(arm=(predicate,), arm_window_s=60)
    if block is Block.ANY:
        return spec(trigger_any=(predicate,))
    if block is Block.INVALIDATION:
        return spec(invalidation=(predicate,))
    return spec((cross_up("2000"), predicate))


def _oracle_with_in(predicate: Predicate, block: Block) -> oracle.Plan:
    """The oracle's record of ``_with_in(predicate, block)``."""
    record = _oracle_pred(predicate)
    plan = oplan("in_block", (ocross("2000"),))
    if block is Block.ARM:
        return replace(plan, arm=(record,), arm_window_s=60)
    if block is Block.ANY:
        return replace(plan, trig_any=(record,))
    if block is Block.INVALIDATION:
        return replace(plan, inv=(record,))
    return replace(plan, trig_all=(ocross("2000"), record))


@pytest.mark.parametrize("block", S5_BLOCKS)
@pytest.mark.parametrize("ref", ["UP", "DOWN"])
def test_s5_is_up_and_is_down_with_a_timeframe_are_admitted_in_every_block(
    ref: str, block: Block
) -> None:
    """LR-2 with OP7-C: S5's producer (``scan_features.donchian_break``) landed, so S5 IS UP
    and IS DOWN with a timeframe are admitted in ARM, ALL, ANY and INVALIDATION, by the product
    and by the oracle."""
    donchian = _s5(ref)
    assert _fault_codes(donchian, block) == set()
    assert oracle.validate_predicate(_oracle_pred(donchian), "p") == []
    admitted = admit_plan(_with_in(donchian, block))
    assert isinstance(admitted, AdmittedPlan), admitted
    assert donchian in {p for _, preds in admitted.spec.blocks() for p in preds}
    assert oracle.validate_plan(_oracle_with_in(donchian, block)) == []


@pytest.mark.parametrize("block", S5_BLOCKS)
def test_s5_without_a_ref_or_a_timeframe_or_naming_another_token_is_refused(block: Block) -> None:
    """LR-2: S5's ref (UP or DOWN) and its tf are required: without a ref REF_REQUIRED, without
    a tf FRAME_REQUIRED; INSIDE (a token, never a ref), the producer's UNKNOWN and an invented
    token are REF_NOT_FOR_KIND. The plan holding one is refused for that fault alone."""
    rule = KIND_RULES[K.DONCHIAN_BREAK]
    assert (rule.ref, rule.frame, rule.refs) == (
        FieldUse.REQUIRED,
        FieldUse.REQUIRED,
        frozenset({"UP", "DOWN"}),
    )
    bare, no_tf = _s5(), _s5("UP", BarFrame.NONE)
    cases = [
        (bare, FaultCode.REF_REQUIRED, "p: DONCHIAN_BREAK needs a ref"),
        (no_tf, FaultCode.FRAME_REQUIRED, "p: DONCHIAN_BREAK needs a timeframe"),
    ]
    cases += [
        (
            _s5(token),
            FaultCode.REF_NOT_FOR_KIND,
            f"p: DONCHIAN_BREAK ref {token} is not in its pinned enum",
        )
        for token in ("INSIDE", "UNKNOWN", "BREAK_UP")
    ]
    for refused_pred, code, oracle_error in cases:
        assert _fault_codes(refused_pred, block) == {code}, refused_pred.ref
        assert oracle.validate_predicate(_oracle_pred(refused_pred), "p") == [oracle_error]
        refused = admit_plan(_with_in(refused_pred, block))
        assert isinstance(refused, PlanRefusal)
        assert refused.codes == {code}, refused_pred.ref
        assert oracle.validate_plan(_oracle_with_in(refused_pred, block)) != []


def test_the_pinned_ref_enums_are_s1s_shocks_s3s_groups_c6s_sessions_and_s5s_directions() -> None:
    """LR-2: OP7's shock directions, K13's groups, the Phase 3 session types without UNKNOWN and
    S5's two directions; every pinned enum is admissible (S5's producer landed with OP7-C) and
    matches the oracle's own spelling."""
    assert KIND_RULES[K.BTC_SHOCK].refs == {"SHOCK_UP", "SHOCK_DOWN"}
    assert KIND_RULES[K.REGIME_IS].refs == {
        "TREND_UP",
        "TREND_DOWN",
        "RANGE",
        "EXPANSION",
        "STRESS",
        "EVENT",
        "THIN",
    }
    assert KIND_RULES[K.SESSION_STATE].refs == set(SESSION_TOKENS)
    assert KIND_RULES[K.DONCHIAN_BREAK].refs == {"UP", "DOWN"}
    assert {kind for kind, rule in KIND_RULES.items() if rule.refs} == {
        K.BTC_SHOCK,
        K.REGIME_IS,
        K.SESSION_STATE,
        K.DONCHIAN_BREAK,
    }
    for kind, refs in oracle.REF_LISTS.items():
        assert KIND_RULES[PredicateKind(kind)].refs == set(refs)
    admissible = {kind for kind, rule in KIND_RULES.items() if rule.refs} - UNPINNED_REF_KINDS
    assert admissible == {K.BTC_SHOCK, K.REGIME_IS, K.SESSION_STATE, K.DONCHIAN_BREAK}
    assert admissible == {PredicateKind(kind) for kind in oracle.REF_LISTS}
    assert oracle.REF_LISTS["DONCHIAN_BREAK"] == ("DOWN", "UP")


@pytest.mark.parametrize("kind", [k for k in PredicateKind if k not in UNPINNED_REF_KINDS])
def test_a_well_formed_predicate_of_each_kind_validates(kind: PredicateKind) -> None:
    predicate, block = VALID[kind]
    assert validate_predicate(predicate, block, "p") == ()
    assert predicate_of(predicate_record(predicate), block) == predicate


# --- the refusal corpus of one predicate ---------------------------------------------------------

BAD: Final = [
    (
        "an operator the kind does not take",
        pred(K.SPREAD, OP.CROSS_UP, "5", U.BPS),
        Block.ALL,
        FaultCode.OP_NOT_FOR_KIND,
    ),
    (
        "a unit the kind does not take",
        pred(K.SPREAD, LE, "5", U.RATIO),
        Block.ALL,
        FaultCode.UNIT_NOT_FOR_KIND,
    ),
    (
        "a price kind without a source",
        pred(K.PRICE_LEVEL, GE, "1", U.PRICE),
        Block.ALL,
        FaultCode.SOURCE_REQUIRED,
    ),
    (
        "a source on a kind without one",
        pred(K.SPREAD, LE, "5", U.BPS, source=PriceSource.LAST),
        Block.ALL,
        FaultCode.SOURCE_UNUSED,
    ),
    (
        "VOLUME_RATIO without a timeframe",
        pred(K.VOLUME_RATIO, GE, "3", U.RATIO, window_s=60),
        Block.ALL,
        FaultCode.FRAME_REQUIRED,
    ),
    (
        "a timeframe on SPREAD",
        pred(K.SPREAD, LE, "5", U.BPS, tf=BarFrame.M1),
        Block.ALL,
        FaultCode.FRAME_UNUSED,
    ),
    (
        "a bar-close confirm on PRICE_CROSS (k_f is a ParamSpec)",
        pred(K.PRICE_CROSS, OP.CROSS_UP, "1", U.PRICE, source=PriceSource.LAST, tf=BarFrame.M1),
        Block.ALL,
        FaultCode.CONFIRM_NOT_BOUND,
    ),
    (
        "RETURN without a window",
        pred(K.RETURN, GE, "0", U.BPS, source=PriceSource.LAST),
        Block.ALL,
        FaultCode.WINDOW_REQUIRED,
    ),
    (
        "a window on SPREAD",
        pred(K.SPREAD, LE, "5", U.BPS, window_s=60),
        Block.ALL,
        FaultCode.WINDOW_UNUSED,
    ),
    (
        "a window outside the pinned set",
        pred(K.RETURN, GE, "0", U.BPS, source=PriceSource.LAST, window_s=7),
        Block.ALL,
        FaultCode.OUTSIDE_ENUM,
    ),
    (
        "a VOLUME_RATIO window of part of a bar",
        pred(K.VOLUME_RATIO, GE, "3", U.RATIO, tf=BarFrame.M5, window_s=60),
        Block.ALL,
        FaultCode.WINDOW_NOT_WHOLE_BARS,
    ),
    (
        "REGIME_IS without a ref",
        pred(K.REGIME_IS, IS, "1", U.STATE),
        Block.ALL,
        FaultCode.REF_REQUIRED,
    ),
    ("a ref on SPREAD", pred(K.SPREAD, LE, "5", U.BPS, ref="UP"), Block.ALL, FaultCode.REF_UNUSED),
    (
        "a free-text ref",
        pred(K.TREND_STATE, IS, "1", U.STATE, ref="going up"),
        Block.ALL,
        FaultCode.REF_MALFORMED,
    ),
    (
        "BTC_SHOCK naming no shock direction",
        pred(K.BTC_SHOCK, IS, "1", U.STATE, ref="CALM"),
        Block.ALL,
        FaultCode.REF_NOT_FOR_KIND,
    ),
    (
        "NOT REGIME_IS with a misspelled group",
        pred(K.REGIME_IS, IS, "0", U.STATE, ref="STRESSED"),
        Block.ALL,
        FaultCode.REF_NOT_FOR_KIND,
    ),
    (
        "REGIME_IS with a misspelled group in INVALIDATION",
        pred(K.REGIME_IS, IS, "1", U.STATE, ref="STRES"),
        Block.INVALIDATION,
        FaultCode.REF_NOT_FOR_KIND,
    ),
    (
        "REGIME_IS asking for the producer's UNKNOWN",
        pred(K.REGIME_IS, IS, "1", U.STATE, ref="UNKNOWN"),
        Block.ALL,
        FaultCode.REF_NOT_FOR_KIND,
    ),
    (
        "an invented TREND_STATE token",
        pred(K.TREND_STATE, IS, "1", U.STATE, ref="I_THINK_IT_GOES_UP"),
        Block.ALL,
        FaultCode.REF_NOT_FOR_KIND,
    ),
    (
        "INSIDE as a DONCHIAN_BREAK ref (a token, never a ref)",
        pred(K.DONCHIAN_BREAK, IS, "1", U.STATE, tf=BarFrame.H1, ref="INSIDE"),
        Block.ALL,
        FaultCode.REF_NOT_FOR_KIND,
    ),
    (
        "DONCHIAN_BREAK without a timeframe",
        pred(K.DONCHIAN_BREAK, IS, "1", U.STATE, ref="UP"),
        Block.ALL,
        FaultCode.FRAME_REQUIRED,
    ),
    (
        "NOT on DONCHIAN_BREAK",
        pred(K.DONCHIAN_BREAK, IS, "0", U.STATE, tf=BarFrame.H1, ref="DOWN"),
        Block.INVALIDATION,
        FaultCode.NOT_NOT_ALLOWED,
    ),
    (
        "a symbol on a clock kind",
        pred(K.MINUTE_OF_HOUR, GE, "5", U.RATIO, symbol="BTCUSDT"),
        Block.ALL,
        FaultCode.SYMBOL_UNUSED,
    ),
    (
        "a symbol on a market-wide kind",
        pred(K.BTC_CALM, IS, "1", U.STATE, symbol="BTCUSDT"),
        Block.ALL,
        FaultCode.SYMBOL_UNUSED,
    ),
    (
        "a dashed venue symbol",
        pred(K.SPREAD, LE, "5", U.BPS, symbol="BTC-USDT-SWAP"),
        Block.ALL,
        FaultCode.SYMBOL_MALFORMED,
    ),
    (
        "a lower-case symbol",
        pred(K.SPREAD, LE, "5", U.BPS, symbol="btcusdt"),
        Block.ALL,
        FaultCode.SYMBOL_MALFORMED,
    ),
    (
        "a price of zero",
        pred(K.PRICE_LEVEL, GE, "0", U.PRICE, source=PriceSource.LAST),
        Block.ALL,
        FaultCode.VALUE_OUT_OF_BOUNDS,
    ),
    (
        "SIGMA 25 (above 20)",
        pred(K.RETURN, GE, "25", U.SIGMA, source=PriceSource.LAST, window_s=60),
        Block.ALL,
        FaultCode.VALUE_OUT_OF_BOUNDS,
    ),
    (
        "SIGMA 0.4 (below 0.5)",
        pred(K.RETURN, LE, "-0.4", U.SIGMA, source=PriceSource.LAST, window_s=60),
        Block.ALL,
        FaultCode.VALUE_OUT_OF_BOUNDS,
    ),
    (
        "minute 60",
        pred(K.MINUTE_OF_HOUR, GE, "60", U.RATIO),
        Block.ALL,
        FaultCode.VALUE_OUT_OF_BOUNDS,
    ),
    (
        "minute 5.5",
        pred(K.MINUTE_OF_HOUR, GE, "5.5", U.RATIO),
        Block.ALL,
        FaultCode.VALUE_NOT_WHOLE,
    ),
    (
        "day of week 0",
        pred(K.DAY_OF_WEEK, GE, "0", U.RATIO),
        Block.ALL,
        FaultCode.VALUE_OUT_OF_BOUNDS,
    ),
    (
        "a taker imbalance above 1",
        pred(K.TAKER_IMBALANCE, GE, "1.5", U.RATIO, tf=BarFrame.M1),
        Block.ALL,
        FaultCode.VALUE_OUT_OF_BOUNDS,
    ),
    (
        "a negative spread",
        pred(K.SPREAD, LE, "-1", U.BPS),
        Block.ALL,
        FaultCode.VALUE_OUT_OF_BOUNDS,
    ),
    ("IS with value 2", pred(K.SURGE_ALARM, IS, "2", U.STATE), Block.ARM, FaultCode.STATE_VALUE),
    (
        "NOT on COMPRESSION",
        pred(K.COMPRESSION, IS, "0", U.STATE),
        Block.ALL,
        FaultCode.NOT_NOT_ALLOWED,
    ),
    (
        "NOT on SURGE_ALARM",
        pred(K.SURGE_ALARM, IS, "0", U.STATE),
        Block.ARM,
        FaultCode.NOT_NOT_ALLOWED,
    ),
    (
        "SURGE_ALARM in TRIGGER",
        pred(K.SURGE_ALARM, IS, "1", U.STATE),
        Block.ALL,
        FaultCode.KIND_NOT_IN_BLOCK,
    ),
    (
        "SURGE_ALARM in INVALIDATION",
        pred(K.SURGE_ALARM, IS, "1", U.STATE),
        Block.INVALIDATION,
        FaultCode.KIND_NOT_IN_BLOCK,
    ),
    (
        "CHANGE_ALARM positive in TRIGGER (gate only)",
        pred(K.CHANGE_ALARM, IS, "1", U.STATE),
        Block.ANY,
        FaultCode.KIND_NOT_IN_BLOCK,
    ),
    (
        "LIQ_CLUSTER_DIST in TRIGGER",
        pred(K.LIQ_CLUSTER_DIST, LE, "50", U.BPS),
        Block.ALL,
        FaultCode.KIND_NOT_IN_BLOCK,
    ),
]


@pytest.mark.parametrize(("case", "predicate", "block", "code"), BAD, ids=[row[0] for row in BAD])
def test_a_malformed_predicate_is_refused_with_its_code(
    case: str, predicate: object, block: Block, code: FaultCode
) -> None:
    assert isinstance(case, str)
    faults = validate_predicate(predicate, block, "p")  # type: ignore[arg-type]
    assert code in {fault.code for fault in faults}, faults
    assert all(fault.where == "p" for fault in faults)


def _fault_codes(predicate: Predicate, block: Block) -> set[FaultCode]:
    return {fault.code for fault in validate_predicate(predicate, block, "p")}


@pytest.mark.parametrize("block", [Block.ARM, Block.ALL, Block.INVALIDATION])
@pytest.mark.parametrize("value", ["1", "0"])
def test_s1_without_a_ref_is_refused_in_every_block(block: Block, value: str) -> None:
    """LR-10 item 8 (a) (LR-7 item 3): a ref-less BTC_SHOCK would be ambiguous."""
    assert _fault_codes(pred(K.BTC_SHOCK, IS, value, U.STATE), block) == {FaultCode.REF_REQUIRED}


V6_GE: Final = pred(K.LIQ_FLOW, GE, "1000000", U.USD)
V6_LE: Final = pred(K.LIQ_FLOW, LE, "1000000", U.USD)


def test_v6_is_a_lower_bound_ge_only_in_arm_and_trigger() -> None:
    """LR-10 item 5 (b): V6 LE can never be TRUE (OP_NOT_FOR_KIND); V6 in an INVALIDATION is
    refused with either op (GE would suspend below the level, LE never kills).

    V6 LE in an INVALIDATION reports OP_NOT_FOR_KIND alone, not KIND_NOT_IN_BLOCK too: the
    operator fault takes precedence, because ``validate_predicate`` checks the placement only
    when the predicate has no other fault (r1a review MINOR)."""
    assert KIND_RULES[K.LIQ_FLOW].ops == {GE}
    assert KIND_RULES[K.LIQ_FLOW].blocks == {Block.ARM, Block.ALL, Block.ANY}
    for block in (Block.ARM, Block.ALL, Block.ANY):
        assert _fault_codes(V6_GE, block) == set(), block
        assert _fault_codes(V6_LE, block) == {FaultCode.OP_NOT_FOR_KIND}, block
    assert _fault_codes(V6_GE, Block.INVALIDATION) == {FaultCode.KIND_NOT_IN_BLOCK}
    assert _fault_codes(V6_LE, Block.INVALIDATION) == {FaultCode.OP_NOT_FOR_KIND}
    windowed = pred(K.LIQ_FLOW, GE, "1000000", U.USD, window_s=60)
    assert _fault_codes(windowed, Block.INVALIDATION) == {FaultCode.KIND_NOT_IN_BLOCK}


def test_v5_keeps_both_operators_in_every_block() -> None:
    """V5 follows the lower-bound rule at evaluation (it may be published exact), not here."""
    for block in Block:
        for op in (GE, LE):
            assert _fault_codes(pred(K.DEPTH, op, "50000", U.USD), block) == set(), (block, op)


def test_the_probe_plan_with_an_invalidation_on_v6_is_refused_at_admission() -> None:
    """LR-10 item 5 (a): on main a plan whose INVALIDATION was V6 LIQ_FLOW GE 1,000,000 USD
    fired while the sample read 400,000. The plan is no longer admitted, by the product or by
    the oracle; the same V6 in the TRIGGER beside a cross is."""
    probe = admit_plan(spec((cross_up("2010"),), invalidation=(V6_GE,)))
    assert isinstance(probe, PlanRefusal)
    assert [(fault.code, fault.where) for fault in probe.faults] == [
        (FaultCode.KIND_NOT_IN_BLOCK, "invalidation[0]")
    ]
    under = admit_plan(spec((cross_up("2010"),), invalidation=(V6_LE,)))
    assert isinstance(under, PlanRefusal)
    assert under.codes == {FaultCode.OP_NOT_FOR_KIND}
    assert isinstance(admit_plan(spec((cross_up("2010"), V6_GE))), AdmittedPlan)
    flow = oracle.Pred("LIQ_FLOW", "GE", "1000000", "USD")
    assert oracle.validate_plan(oplan("ok", (ocross("2010"), flow))) == []
    refused = oracle.validate_plan(oplan("probe", (ocross("2010"),), inv=(flow,)))
    assert refused == ["LIQ_FLOW is a lower bound: usable in ARM and TRIGGER only"]
    le = oracle.Pred("LIQ_FLOW", "LE", "1000000", "USD")
    for where in ("trigger.all[1]", "invalidation[0]", "arm[0]"):
        assert oracle.validate_predicate(le, where) == [
            f"{where}: LIQ_FLOW is a lower bound and takes GE only"
        ]
    assert oracle.validate_predicate(flow, "arm[0]") == []


def test_a_negative_sigma_threshold_is_bounded_by_its_magnitude() -> None:
    for value in ("-3", "-0.5", "-20", "3"):
        down = pred(K.RETURN, LE, value, U.SIGMA, source=PriceSource.LAST, window_s=60)
        assert validate_predicate(down, Block.ALL, "p") == (), value


def test_not_stands_only_on_s1_s3_s9_and_on_the_event_window() -> None:
    allowed = {
        kind
        for kind in PredicateKind
        if Block.ALL in KIND_RULES[kind].not_blocks and IS in KIND_RULES[kind].ops
    }
    assert allowed == {K.BTC_SHOCK, K.REGIME_IS, K.CHANGE_ALARM, K.EVENT_WINDOW}
    assert validate_predicate(pred(K.CHANGE_ALARM, IS, "0", U.STATE), Block.ALL, "p") == ()


# --- records -------------------------------------------------------------------------------------


def _record(**changes: object) -> dict[str, object]:
    record = plan_record(spec())
    record.update(changes)
    return record


def test_a_plan_record_round_trips() -> None:
    plan = spec(
        (cross_up("2010"), pred(K.VOLUME_RATIO, GE, "3", U.RATIO, tf=BarFrame.M1, window_s=60)),
        trigger_any=(pred(K.FUNDING, GE, "1", U.BPS), pred(K.SPREAD, LE, "5", U.BPS)),
        invalidation=(pred(K.PRICE_LEVEL, LE, "1900", U.PRICE, source=PriceSource.MARK),),
    )
    assert set(plan_record(plan)) == set(PLAN_KEYS)
    assert plan_spec_of(plan_record(plan)) == plan
    assert plan_spec_of(json.loads(json.dumps(plan_record(plan)))) == plan


def test_t_seq_11_a_free_text_field_is_refused() -> None:
    refused = plan_spec_of(_record(note="buy the dip, it looks strong"))
    assert isinstance(refused, PlanRefusal)
    assert refused.faults[0].code is FaultCode.UNKNOWN_FIELD
    assert refused.faults[0].where == "note"


def test_t_seq_11_an_unknown_kind_is_refused() -> None:
    record = _record()
    trigger = record["trigger"]
    assert isinstance(trigger, dict)
    trigger["all"] = [dict(trigger["all"][0], kind="MOON")]
    refused = plan_spec_of(record)
    assert isinstance(refused, PlanRefusal)
    assert refused.codes == {FaultCode.UNKNOWN_KIND}


@pytest.mark.parametrize(
    ("value", "code"),
    [
        (2000, FaultCode.VALUE_NOT_DECIMAL_TEXT),
        (Decimal(2000), FaultCode.VALUE_NOT_DECIMAL_TEXT),
        (2000.0, FaultCode.VALUE_NOT_DECIMAL_TEXT),
        ("2e3", FaultCode.VALUE_NOT_DECIMAL_TEXT),
        ("+2000", FaultCode.VALUE_NOT_DECIMAL_TEXT),
        ("02000", FaultCode.VALUE_NOT_DECIMAL_TEXT),
        ("1" * 33, FaultCode.VALUE_NOT_DECIMAL_TEXT),
    ],
)
def test_a_value_that_is_not_a_plain_decimal_string_is_refused(
    value: object, code: FaultCode
) -> None:
    record = predicate_record(cross_up("2000"))
    record["value"] = value
    refused = predicate_of(record)
    assert isinstance(refused, PlanRefusal)
    assert refused.codes == {code}


def test_a_predicate_record_with_a_missing_an_extra_or_a_mistyped_field_is_refused() -> None:
    record = predicate_record(cross_up("2000"))
    missing = predicate_of({k: v for k, v in record.items() if k != "ref"}, where="x")
    assert isinstance(missing, PlanRefusal)
    assert [(f.code, f.where) for f in missing.faults] == [(FaultCode.MISSING_FIELD, "x.ref")]
    extra = predicate_of(dict(record, comment="x"))
    assert isinstance(extra, PlanRefusal)
    assert extra.codes == {FaultCode.UNKNOWN_FIELD}
    as_bool = predicate_of(dict(record, window_s=True))
    assert isinstance(as_bool, PlanRefusal)
    assert as_bool.codes == {FaultCode.WRONG_TYPE}
    bad_enum = predicate_of(dict(record, source="BEST"))
    assert isinstance(bad_enum, PlanRefusal)
    assert bad_enum.codes == {FaultCode.OUTSIDE_ENUM}
    assert isinstance(predicate_of(["PRICE_CROSS"]), PlanRefusal)


@pytest.mark.parametrize(
    ("field", "code"),
    [
        ("kind", FaultCode.UNKNOWN_KIND),
        ("source", FaultCode.OUTSIDE_ENUM),
        ("tf", FaultCode.OUTSIDE_ENUM),
        ("op", FaultCode.OUTSIDE_ENUM),
        ("unit", FaultCode.OUTSIDE_ENUM),
    ],
)
def test_an_empty_enum_text_is_refused_with_its_reason(field: str, code: FaultCode) -> None:
    refused = predicate_of(dict(predicate_record(cross_up("2000")), **{field: ""}), where="x")
    assert isinstance(refused, PlanRefusal)
    assert [(f.code, f.where) for f in refused.faults] == [(code, f"x.{field}")]


@pytest.mark.parametrize("field", ["origin", "side", "action", "authority"])
def test_an_empty_plan_enum_text_is_refused_with_its_reason(field: str) -> None:
    refused = plan_spec_of(_record(**{field: ""}))
    assert isinstance(refused, PlanRefusal)
    assert [(f.code, f.where) for f in refused.faults] == [(FaultCode.OUTSIDE_ENUM, field)]


ODD_VALUES: Final[tuple[object, ...]] = ("", 7, -1, None, True, "x", [], {})


def test_no_value_in_any_field_raises_or_is_refused_without_a_reason() -> None:
    """A record is data from a brain or a store: whatever a field holds, the reader returns a
    plan or a refusal that names at least one fault."""
    good = plan_record(spec())
    trigger = good["trigger"]
    assert isinstance(trigger, dict)
    first = trigger["all"][0]
    records: list[object] = [
        dict(good, **{key: value}) for key in PLAN_KEYS for value in ODD_VALUES
    ]
    records += [
        dict(good, trigger={"all": [dict(first, **{key: value})], "any": []})
        for key in PREDICATE_KEYS
        for value in ODD_VALUES
    ]
    refused = 0
    for record in records:
        parsed = plan_spec_of(record)
        if isinstance(parsed, PlanRefusal):
            assert parsed.faults, record
            refused += 1
    assert refused == len(records) - 2  # an empty arm or invalidation list is valid


def test_a_plan_record_with_bad_shapes_is_refused() -> None:
    for record, code in (
        (_record(trigger={"all": [], "any": [], "else": []}), FaultCode.UNKNOWN_FIELD),
        (_record(trigger=[]), FaultCode.WRONG_TYPE),
        (_record(arm="SURGE"), FaultCode.WRONG_TYPE),
        (_record(created_at_ms="0"), FaultCode.WRONG_TYPE),
        (_record(side="BUY"), FaultCode.OUTSIDE_ENUM),
        (_record(authority="LAB_ASSUMED_ARMED"), FaultCode.AUTHORITY_FOR_ORIGIN),
    ):
        refused = plan_spec_of(record)
        assert isinstance(refused, PlanRefusal), record
        assert code in refused.codes, (record, refused)
    assert isinstance(plan_spec_of("a plan"), PlanRefusal)


# --- the plan grammar ----------------------------------------------------------------------------

SPREAD_OK: Final = pred(K.SPREAD, LE, "5", U.BPS)
SURGE: Final = pred(K.SURGE_ALARM, IS, "1", U.STATE)


def _codes(plan: PlanSpec) -> set[FaultCode]:
    return {fault.code for fault in validate_plan(plan)}


def test_a_well_formed_plan_validates() -> None:
    assert validate_plan(spec()) == ()


def test_the_counts_of_the_grammar() -> None:
    four = (SURGE, SURGE, SURGE, SURGE)
    assert FaultCode.ARM_TOO_LONG in _codes(
        spec(arm=four, arm_window_s=60, origin=PlanOrigin.FAST, created=T0, until=T0 + 60_000)
    )
    assert FaultCode.ARM_TOO_LONG not in _codes(spec(arm=four[:3], arm_window_s=60))
    five = (cross_up("1"), SPREAD_OK, SPREAD_OK, SPREAD_OK, SPREAD_OK)
    any_two = (SPREAD_OK, SPREAD_OK)
    assert _codes(spec(five, trigger_any=any_two)) == set()
    assert FaultCode.TRIGGER_TOO_LONG in _codes(spec((*five, SPREAD_OK), trigger_any=any_two))
    assert _codes(spec((*five, SPREAD_OK))) == set()
    assert FaultCode.ANY_TOO_LONG in _codes(spec(trigger_any=(SPREAD_OK,) * 4))
    assert _codes(spec(trigger_any=(SPREAD_OK,) * 3)) == set()
    level = pred(K.PRICE_LEVEL, LE, "1900", U.PRICE, source=PriceSource.LAST)
    assert FaultCode.INVALIDATION_TOO_LONG in _codes(spec(invalidation=(level,) * 5))
    assert _codes(spec(invalidation=(level,) * 4)) == set()


def test_every_trigger_holds_a_data_price_predicate_in_its_all_part() -> None:
    level = pred(K.PRICE_LEVEL, GE, "2000", U.PRICE, source=PriceSource.LAST)
    assert FaultCode.NO_DATA_PRICE_PREDICATE in _codes(spec((level, SPREAD_OK)))
    assert FaultCode.NO_DATA_PRICE_PREDICATE in _codes(
        spec((SPREAD_OK,), trigger_any=(cross_up("1"),))
    )
    for price in (
        cross_up("1"),
        pred(K.RETURN, GE, "0", U.BPS, source=PriceSource.LAST, window_s=1),
        pred(K.HOUR_TO_DATE, GE, "10", U.BPS),
    ):
        assert _codes(spec((price,))) == set(), price.kind
    assert {kind.value for kind in DATA_PRICE_KINDS} == {
        "PRICE_CROSS",
        "RETURN",
        "HOUR_TO_DATE",
        "DONCHIAN_BREAK",
    }
    assert set(oracle.PRICE_DATA) == {"PRICE_CROSS", "RETURN", "HOUR_TO_DATE", "DONCHIAN_BREAK"}


def test_sample_and_estimate_kinds_are_never_the_only_market_condition() -> None:
    liq = pred(K.LIQ_FLOW, GE, "1000", U.USD)
    book = pred(K.BOOK_IMBALANCE, GE, "0.2", U.RATIO)

    def armed(*arm: Predicate) -> set[FaultCode]:
        return _codes(spec(arm=arm, arm_window_s=60, origin=PlanOrigin.FAST, until=T0 + 60_000))

    assert FaultCode.ONLY_SAMPLE_OR_ESTIMATE in armed(liq)
    assert FaultCode.ONLY_SAMPLE_OR_ESTIMATE not in armed(liq, SPREAD_OK)
    assert FaultCode.ONLY_SAMPLE_OR_ESTIMATE not in armed(SURGE)
    assert _codes(spec((cross_up("1"), book))) == set()
    assert FaultCode.ONLY_SAMPLE_OR_ESTIMATE in armed(liq, book)


NO_PRICE_ERROR: Final = "TRIGGER.all must hold a DATA price predicate (P1, P3, P4 or S5)"
LABELLED_ONLY_ERROR: Final = "trigger: SAMPLE or ESTIMATE kinds are the only market condition"


@pytest.mark.parametrize("ref", ["UP", "DOWN"])
@pytest.mark.parametrize(
    "others",
    [(), (pred(K.BOOK_IMBALANCE, GE, "0.2", U.RATIO),), (pred(K.LIQ_FLOW, GE, "1000", U.USD),)],
    ids=["S5 alone", "S5 + V3", "S5 + V6"],
)
def test_an_s5_only_trigger_satisfies_the_strict_data_price_predicate(
    ref: str, others: tuple[Predicate, ...]
) -> None:
    """Plan 6.6 names S5 one of the four DATA price predicates (the reason LR-2 makes its
    direction required). With its producer landed (OP7-C), a TRIGGER whose ALL part holds S5 as
    its only price predicate, alone or beside V3 or V6, is admitted by the product and the
    oracle; the same plan without S5 is refused NO_DATA_PRICE_PREDICATE (beside V3 or V6 alone
    also ONLY_SAMPLE_OR_ESTIMATE: S5 is the market condition that kept them company)."""
    donchian = pred(K.DONCHIAN_BREAK, IS, "1", U.STATE, tf=BarFrame.M5, ref=ref)
    plan = spec((donchian, *others))
    assert plan.trigger_all == (donchian, *others)
    admitted = admit_plan(plan)
    assert isinstance(admitted, AdmittedPlan), admitted
    mirror = oplan("s5", tuple(_oracle_pred(p) for p in plan.trigger_all))
    assert oracle.validate_plan(mirror) == []
    without = replace(plan, trigger_all=others)
    expected = {"NO_DATA_PRICE_PREDICATE"}
    oracle_expected = [NO_PRICE_ERROR]
    if others:
        expected.add("ONLY_SAMPLE_OR_ESTIMATE")
        oracle_expected.append(LABELLED_ONLY_ERROR)
    assert _codes(without) == expected
    assert oracle.validate_plan(replace(mirror, trig_all=mirror.trig_all[1:])) == oracle_expected


S11: Final = pred(K.LIQ_CLUSTER_DIST, LE, "50", U.BPS)
REGIME_UP: Final = pred(K.REGIME_IS, IS, "1", U.STATE, ref="TREND_UP")
CLOCK_EARLY: Final = pred(K.MINUTE_OF_HOUR, LE, "10", U.RATIO)


@pytest.mark.parametrize(
    ("arm", "refused"),
    [
        ((S11,), True),
        ((S11, REGIME_UP), True),
        ((S11, CLOCK_EARLY, REGIME_UP), True),
        ((S11, cross_up("2000")), False),
        ((S11, SPREAD_OK), False),
        ((REGIME_UP,), False),
        ((SURGE,), False),
        ((SURGE, S11), True),
    ],
    ids=[
        "S11 alone",
        "S11 + S3",
        "S11 + clock + S3",
        "S11 + P1",
        "S11 + V4",
        "S3 alone (no market condition)",
        "S12 alone (unchanged)",
        "S12 + S11",
    ],
)
def test_an_arm_holding_only_s11_among_its_market_conditions_is_refused(
    arm: tuple[Predicate, ...], refused: bool
) -> None:
    """LR-6: every SAMPLE or ESTIMATE kind is a market condition whatever its group, so S11
    (MODEL ESTIMATE, STATE group) never opens the window alone; S12 (SCAN) is unchanged."""
    plan = spec(arm=arm, arm_window_s=60, origin=PlanOrigin.FAST, until=T0 + 60_000)
    codes = _codes(plan)
    assert codes == ({FaultCode.ONLY_SAMPLE_OR_ESTIMATE} if refused else set()), codes
    if refused:
        assert [f.where for f in validate_plan(plan)] == [Block.ARM.value]
    mirror = replace(
        oplan("s11", (ocross("2000"),)),
        arm=tuple(_oracle_pred(p) for p in arm),
        arm_window_s=60,
        origin="FAST",
        authority="ARMING",
        created_at=T0,
        valid_until=T0 + 60_000,
    )
    assert product_spec(mirror) == plan
    errs = oracle.validate_plan(mirror)
    expected = ["arm: SAMPLE or ESTIMATE kinds are the only market condition"] if refused else []
    assert errs == expected


def test_max_entries_side_ids_and_authority() -> None:
    assert FaultCode.MAX_ENTRIES in _codes(replace(spec(), max_entries=2))
    assert FaultCode.SIDE in _codes(replace(spec(), side=PositionDirection.FLAT))
    assert FaultCode.LINEAGE_MALFORMED in _codes(replace(spec(), lineage_id="Lin Test"))
    assert FaultCode.SYMBOL_MALFORMED in _codes(replace(spec(), symbol="ETH-USDT"))
    assert FaultCode.RV_MALFORMED in _codes(replace(spec(), rv="v1"))
    rule_on_plan = replace(spec(origin=PlanOrigin.RULE), authority=AuthorityKind.PLAN)
    assert FaultCode.AUTHORITY_FOR_ORIGIN in _codes(rule_on_plan)
    brain_on_arming = replace(spec(), authority=AuthorityKind.ARMING)
    assert FaultCode.AUTHORITY_FOR_ORIGIN in _codes(brain_on_arming)
    lab = replace(spec(origin=PlanOrigin.RULE), authority=AuthorityKind.LAB_ASSUMED_ARMED)
    assert FaultCode.AUTHORITY_FOR_ORIGIN in _codes(lab)


@pytest.mark.parametrize(
    ("origin", "life_ms", "valid"),
    [
        (PlanOrigin.BRAIN_PLAN, 59_999, False),
        (PlanOrigin.BRAIN_PLAN, 60_000, True),
        (PlanOrigin.BRAIN_PLAN, 14_400_000, True),
        (PlanOrigin.BRAIN_PLAN, 14_400_001, False),
        (PlanOrigin.RULE, 3_600_000, True),
        (PlanOrigin.RULE, 3_600_001, False),
        (PlanOrigin.FAST, 1, True),
    ],
)
def test_k39_plan_life(origin: PlanOrigin, life_ms: int, valid: bool) -> None:
    plan = spec(origin=origin, created=T0, activated=T0, until=T0 + life_ms)
    assert (FaultCode.PLAN_LIFE not in _codes(plan)) is valid


def test_the_fire_margin_is_no_plan_field() -> None:
    """Plan 6.6 G4 uses the key plans.fire_margin_ms: a record that carries a margin is refused
    like any free field, so no author (a brain included) can set it to 0."""
    assert "fire_margin_ms" not in PLAN_KEYS
    refused = plan_spec_of(_record(fire_margin_ms=0))
    assert isinstance(refused, PlanRefusal)
    assert [(f.code, f.where) for f in refused.faults] == [
        (FaultCode.UNKNOWN_FIELD, "fire_margin_ms")
    ]


def test_times_and_arm_window() -> None:
    assert FaultCode.TIME_ORDER in _codes(spec(created=T0 + 1, activated=T0))
    assert FaultCode.TIME_ORDER in _codes(spec(activated=T0 + 600_000, until=T0 + 600_000))
    assert FaultCode.ARM_WINDOW in _codes(spec(arm=(SURGE,), arm_window_s=0))
    assert FaultCode.ARM_WINDOW in _codes(spec(arm_window_s=60))
    assert FaultCode.ARM_WINDOW in _codes(spec(arm=(SURGE,), arm_window_s=14_401))
    assert _codes(spec(arm=(SURGE,), arm_window_s=14_400)) == set()


# --- the plan id ---------------------------------------------------------------------------------

_STANDARD: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
_CROCKFORD: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _independent_id(record: dict[str, object]) -> str:
    text = json.dumps(
        {"plan": record, "v": 1}, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    digest = hashlib.sha256(text.encode("ascii")).digest()
    standard = base64.b32encode(digest).decode("ascii")
    return "pln_" + standard.translate(str.maketrans(_STANDARD, _CROCKFORD))[:26]


def test_the_plan_id_is_pln_and_26_crockford_characters_of_the_canonical_record() -> None:
    plan = spec()
    assert plan_id_of(plan) == _independent_id(plan_record(plan))
    assert (
        canonical_bytes({"plan": plan_record(plan), "v": 1})
        == json.dumps(
            {"plan": plan_record(plan), "v": 1}, sort_keys=True, separators=(",", ":")
        ).encode()
    )


def test_the_plan_id_follows_every_field_and_not_the_spelling_of_a_value() -> None:
    plan = spec()
    assert plan_id_of(plan) == plan_id_of(spec())
    same_value = spec((cross_up("2000.0"),))
    assert plan_id_of(same_value) == plan_id_of(plan)
    changed = [
        replace(plan, valid_until_ms=plan.valid_until_ms + 1),
        replace(plan, side=PositionDirection.SHORT),
        replace(plan, action=PlanAction.REDUCE),
        replace(plan, rv="rv_other"),
        spec((cross_up("2001"),)),
    ]
    assert len({plan_id_of(p) for p in [plan, *changed]}) == 1 + len(changed)


def test_admit_gives_the_id_and_the_symbols_or_every_fault() -> None:
    btc = pred(K.RETURN, GE, "0", U.BPS, symbol="BTCUSDT", source=PriceSource.LAST, window_s=5)
    plan = spec((cross_up("2000"), btc))
    admitted = admit_plan(plan)
    assert isinstance(admitted, AdmittedPlan)
    assert admitted.plan_id == plan_id_of(plan)
    assert admitted.symbols == frozenset({SYMBOL, "BTCUSDT"})
    refused = admit_plan(replace(plan, max_entries=2))
    assert isinstance(refused, PlanRefusal)
    assert refused.codes == {FaultCode.MAX_ENTRIES}


# --- grounding -----------------------------------------------------------------------------------

GROUND: Final = PriceGround(
    Decimal("0.01"), Decimal(1900), Decimal(2100), Decimal(2000), Decimal("0.03")
)


@pytest.mark.parametrize(
    ("level", "code"),
    [
        ("2000.01", None),
        ("2059.99", None),
        ("2000.015", FaultCode.PRICE_OFF_TICK),
        ("1899.99", FaultCode.PRICE_OUTSIDE_BAND),
        ("2060.01", FaultCode.PRICE_FAR_FROM_MARK),
        ("1940", None),
        ("1939.99", FaultCode.PRICE_FAR_FROM_MARK),
    ],
)
def test_a_price_level_is_on_the_tick_inside_the_band_and_near_the_mark(
    level: str, code: FaultCode | None
) -> None:
    faults = grounding_faults(spec((cross_up(level),)), {SYMBOL: GROUND})
    assert [fault.code for fault in faults] == ([] if code is None else [code])


def test_grounding_needs_the_symbols_ground_and_ignores_non_price_values() -> None:
    other = pred(K.PRICE_LEVEL, GE, "90000", U.PRICE, symbol="BTCUSDT", source=PriceSource.LAST)
    plan = spec((cross_up("2000"), SPREAD_OK), invalidation=(other,))
    faults = grounding_faults(plan, {SYMBOL: GROUND})
    assert [(f.code, f.where) for f in faults] == [
        (FaultCode.PRICE_UNGROUNDED, "invalidation[0].value")
    ]
    no_band = replace(GROUND, band_low=None, band_high=None)
    assert grounding_faults(spec((cross_up("2050"),)), {SYMBOL: no_band}) == ()
    with pytest.raises(ValueError, match="tick"):
        PriceGround(Decimal(0), None, None, Decimal(1), Decimal("0.1"))


# --- the B2 plan form (brain_outputs.Trigger), migrated (HB-01) ----------------------------------


def _b2(kind: TriggerKind, **fields: object) -> Trigger:
    neutral: dict[str, object] = {
        "direction": CrossDirection.NONE,
        "level": "",
        "price_source": B2Source.NONE,
        "confirm": CrossConfirm.NONE,
        "timeframe": VolumeFrame.NONE,
        "ratio_min": "",
        "btc_state": BtcState.NONE,
        "funding_min": "",
        "funding_max": "",
        "start_min": 0,
        "end_min": 0,
    }
    neutral.update(fields)
    return Trigger(kind=kind, **neutral)  # type: ignore[arg-type]


CROSS_B2: Final = _b2(
    TriggerKind.PRICE_CROSS,
    direction=CrossDirection.ABOVE,
    level="2010.5",
    price_source=B2Source.MARK,
    confirm=CrossConfirm.TOUCH,
)


def test_b2_price_cross_becomes_p1() -> None:
    below = _b2(
        TriggerKind.PRICE_CROSS,
        direction=CrossDirection.BELOW,
        level="1990",
        price_source=B2Source.LAST,
        confirm=CrossConfirm.TOUCH,
    )
    migrated = migrate_b2_triggers([CROSS_B2, below])
    assert migrated == B2Migration(
        (
            pred(K.PRICE_CROSS, OP.CROSS_UP, "2010.5", U.PRICE, source=PriceSource.MARK),
            pred(K.PRICE_CROSS, OP.CROSS_DOWN, "1990", U.PRICE, source=PriceSource.LAST),
        ),
        0,
        None,
    )
    assert validate_plan(spec(migrated.predicates)) == ()


@pytest.mark.parametrize(
    ("frame", "ratio", "tf", "window_s"),
    [
        (VolumeFrame.M1, "2.5", BarFrame.M1, 60),
        (VolumeFrame.M5, "1", BarFrame.M5, 300),
        (VolumeFrame.M15, "3", BarFrame.M15, 900),
        (VolumeFrame.H1, "50", BarFrame.H1, 3600),
    ],
)
def test_b2_volume_ratio_migrates_to_v1_over_one_bar_of_its_timeframe(
    frame: VolumeFrame, ratio: str, tf: BarFrame, window_s: int
) -> None:
    """LR-1: B2's VOLUME_RATIO and V1 share one baseline (the median quote volume of the 60
    closed bars before the window), so the B2 frame becomes V1 GE ratio_min, tf the B2
    timeframe, window_s one bar of it; every B2 frame but NONE is covered."""
    volume = _b2(TriggerKind.VOLUME_RATIO, timeframe=frame, ratio_min=ratio)
    migrated = migrate_b2_triggers([CROSS_B2, volume])
    assert migrated == B2Migration(
        (
            pred(K.PRICE_CROSS, OP.CROSS_UP, "2010.5", U.PRICE, source=PriceSource.MARK),
            pred(K.VOLUME_RATIO, GE, ratio, U.RATIO, tf=tf, window_s=window_s),
        ),
        0,
        None,
    )
    assert validate_plan(spec(migrated.predicates)) == ()
    assert {f for f in VolumeFrame if f is not VolumeFrame.NONE} == {
        VolumeFrame.M1,
        VolumeFrame.M5,
        VolumeFrame.M15,
        VolumeFrame.H1,
    }


def test_a_b2_volume_ratio_without_a_frame_or_a_decimal_ratio_is_a_field_fault() -> None:
    """The migration fails closed on the B2 fields it reads (the Trigger model refuses them
    first; a protocol reader that passes them is refused here)."""
    no_frame = _b2(TriggerKind.VOLUME_RATIO, timeframe=VolumeFrame.M1, ratio_min="2")
    no_frame = no_frame.model_copy(update={"timeframe": VolumeFrame.NONE})
    bad_ratio = _b2(TriggerKind.VOLUME_RATIO, timeframe=VolumeFrame.M1, ratio_min="2")
    bad_ratio = bad_ratio.model_copy(update={"ratio_min": "2e1"})
    for trigger in (no_frame, bad_ratio):
        refused = migrate_b2_triggers([CROSS_B2, trigger])
        assert isinstance(refused, PlanRefusal)
        assert [(f.code, f.where) for f in refused.faults] == [(FaultCode.B2_FIELD, "triggers[1]")]


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (BtcState.CALM, [(K.BTC_CALM, "1", "NONE")]),
        (BtcState.SHOCK_UP, [(K.BTC_SHOCK, "1", "SHOCK_UP")]),
        (BtcState.SHOCK_DOWN, [(K.BTC_SHOCK, "1", "SHOCK_DOWN")]),
        (BtcState.NO_SHOCK, [(K.BTC_SHOCK, "0", "SHOCK_UP"), (K.BTC_SHOCK, "0", "SHOCK_DOWN")]),
    ],
)
def test_b2_btc_state_becomes_s1_or_s2(
    state: BtcState, expected: list[tuple[PredicateKind, str, str]]
) -> None:
    migrated = migrate_b2_triggers([CROSS_B2, _b2(TriggerKind.BTC_STATE, btc_state=state)])
    assert isinstance(migrated, B2Migration)
    states = [(p.kind, str(p.value), p.ref) for p in migrated.predicates[1:]]
    assert states == expected
    assert validate_plan(spec(migrated.predicates)) == ()


def test_b2_funding_range_becomes_two_fraction_bounds() -> None:
    funding = _b2(TriggerKind.FUNDING_RANGE, funding_min="-0.0001", funding_max="0.0003")
    migrated = migrate_b2_triggers([CROSS_B2, funding])
    assert isinstance(migrated, B2Migration)
    assert migrated.predicates[1:] == (
        pred(K.FUNDING, GE, "-0.0001", U.FRACTION),
        pred(K.FUNDING, LE, "0.0003", U.FRACTION),
    )


def test_b2_time_windows_narrow_the_activation_and_an_empty_one_is_refused() -> None:
    first = _b2(TriggerKind.TIME_WINDOW, start_min=5, end_min=60)
    second = _b2(TriggerKind.TIME_WINDOW, start_min=10, end_min=45)
    migrated = migrate_b2_triggers([first, CROSS_B2, second])
    assert migrated == B2Migration((migrated.predicates[0],), 10, 45)  # type: ignore[union-attr]
    disjoint = _b2(TriggerKind.TIME_WINDOW, start_min=60, end_min=90)
    refused = migrate_b2_triggers([first, CROSS_B2, disjoint])
    assert isinstance(refused, PlanRefusal)
    assert refused.codes == {FaultCode.B2_EMPTY_WINDOW}


def test_b2_bar_close_confirm_and_unknown_kinds_are_refused() -> None:
    confirm = _b2(
        TriggerKind.PRICE_CROSS,
        direction=CrossDirection.ABOVE,
        level="2010",
        price_source=B2Source.LAST,
        confirm=CrossConfirm.CLOSE_5M,
    )
    refused = migrate_b2_triggers([confirm])
    assert isinstance(refused, PlanRefusal)
    assert refused.faults[0].code is FaultCode.CONFIRM_NOT_BOUND
    assert refused.faults[0].where == "triggers[0]"
    moon = CROSS_B2.model_copy(update={"kind": "MOON"})
    unknown = migrate_b2_triggers([CROSS_B2, moon])
    assert isinstance(unknown, PlanRefusal)
    assert [(f.code, f.where) for f in unknown.faults] == [
        (FaultCode.B2_KIND_UNKNOWN, "triggers[1]")
    ]


def test_every_b2_trigger_kind_has_a_translation() -> None:
    assert {kind.value for kind in TriggerKind} == {
        "PRICE_CROSS",
        "VOLUME_RATIO",
        "BTC_STATE",
        "FUNDING_RANGE",
        "TIME_WINDOW",
    }
    assert validate_predicate(pred(K.FUNDING, GE, "-0.05", U.FRACTION), Block.ALL, "p") == ()
    assert PlanOrigin.BRAIN_PLAN.value == "BRAIN_PLAN"
