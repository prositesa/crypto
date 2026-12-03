"""Armings and coverage (plan 6.6b and 6.10, task OP6 lane E).

Every coverage golden is asked of the product and of the trigger oracle's own ``coverage`` on the
same sheets, and both must give the expected answer: DISARM wins, expiry is exclusive, an
exclusion beats GLOBAL, the smallest factor counts, an unknown lineage is not covered (the plan's
arming goldens), and the readings around them. A seeded corpus of 400 random sheet sets compares
the two on every query. The record refusal corpus is plan 6.10's: an unknown lineage, size_factor
"1.5", valid_minutes 61, a JSON number in a decimal field, free text, duplicates.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.bridge import product_sheet
from trader_domain.arming import (
    MAX_SHEET_ENTRIES,
    MAX_SHEET_EXCLUDED,
    ArmingEntry,
    ArmingFaultCode,
    ArmingParams,
    ArmingRefusal,
    ArmingSheet,
    ArmSides,
    ArmState,
    Authority,
    CoverageMiss,
    ExcludedSymbol,
    ExclusionReason,
    NotCovered,
    RationaleCode,
    ScopeKind,
    arming_record,
    arming_sheet_of,
    coverage,
)
from trader_domain.exchange_models import PositionDirection

LINEAGE: Final = "lin_pump"
CATALOGUE: Final = frozenset({LINEAGE, "lin_other"})
SYMBOL: Final = "ETHUSDT"
FAMILY: Final = "CRYPTO"
CLUSTER: Final = "L1"
LONG, SHORT = PositionDirection.LONG, PositionDirection.SHORT
MINUTE: Final = 60_000


def arm(n: int) -> str:
    """An arming id whose order is the order of ``n``."""
    return f"arm_{n:026d}"


def entry(scope: str, value: str, **fields: object) -> oracle.Entry:
    return replace(oracle.Entry(LINEAGE, scope, value), **fields)  # type: ignore[arg-type]


def sheet(n: int, at: int, *entries: oracle.Entry, **fields: object) -> oracle.Sheet:
    return replace(oracle.Sheet(arm(n), at, entries), **fields)  # type: ignore[arg-type]


def both(
    sheets: list[oracle.Sheet],
    now: int,
    *,
    lineage: str = LINEAGE,
    side: PositionDirection = LONG,
    max_valid_s: int = 3600,
) -> Authority | NotCovered:
    """The product's answer, after checking that the oracle gives the same."""
    product = coverage(
        [product_sheet(s) for s in sheets],
        catalogue=CATALOGUE,
        lineage_id=lineage,
        symbol=SYMBOL,
        side=side,
        now_exch_ms=now,
        family=FAMILY,
        cluster=CLUSTER,
        params=ArmingParams(max_valid_s),
    )
    scope = oracle.Scope(FAMILY, CLUSTER, max_valid_s)
    expected = oracle.coverage(sheets, CATALOGUE, lineage, SYMBOL, side.value, now, scope)
    assert _same(product, expected), (product, expected)
    return product


def _same(product: Authority | NotCovered, expected: oracle.Authority | oracle.NotCovered) -> bool:
    if isinstance(product, NotCovered) or isinstance(expected, oracle.NotCovered):
        return (
            isinstance(product, NotCovered)
            and isinstance(expected, oracle.NotCovered)
            and product.reason.value == expected.reason
        )
    return (
        product.arm_id,
        product.valid_until_ms,
        product.scope_kind.value,
        product.scope_value,
        Fraction(product.size_factor),
    ) == (
        expected.arm_id,
        expected.valid_until,
        expected.scope_kind,
        expected.scope_value,
        expected.size_factor,
    )


GLOBAL_AND_SYMBOL: Final = sheet(
    1, 0, entry("GLOBAL", "ALL"), entry("SYMBOL", SYMBOL, size_factor="0.5")
)


# --- the plan's arming goldens -------------------------------------------------------------------


def test_the_smallest_factor_of_the_matching_entries_and_the_most_specific_scope() -> None:
    found = both([GLOBAL_AND_SYMBOL], 1000)
    assert found == Authority(arm(1), 60 * MINUTE, ScopeKind.SYMBOL, SYMBOL, Decimal("0.5"))


def test_expiry_is_exclusive() -> None:
    assert isinstance(both([GLOBAL_AND_SYMBOL], 60 * MINUTE - 1), Authority)
    assert both([GLOBAL_AND_SYMBOL], 60 * MINUTE) == NotCovered(CoverageMiss.NOT_ARMED)


def test_disarm_wins_over_armed() -> None:
    disarm = sheet(2, 10, entry("FAMILY", FAMILY, state="DISARMED"))
    assert both([GLOBAL_AND_SYMBOL, disarm], 1000) == NotCovered(CoverageMiss.DISARMED)


def test_an_exclusion_beats_global() -> None:
    excluded = sheet(3, 20, excluded=((SYMBOL, "NEWS"),))
    assert both([GLOBAL_AND_SYMBOL, excluded], 1000) == NotCovered(CoverageMiss.EXCLUDED)


def test_an_unknown_lineage_is_not_covered() -> None:
    assert both([GLOBAL_AND_SYMBOL], 1000, lineage="lin_ghost") == NotCovered(
        CoverageMiss.UNKNOWN_LINEAGE
    )


# --- the readings around them --------------------------------------------------------------------


def test_disarm_all_voids_armings_decided_at_or_before_it_only() -> None:
    stop = sheet(4, 30, disarm_all=True)
    assert both([GLOBAL_AND_SYMBOL, stop], 1000) == NotCovered(CoverageMiss.DISARM_ALL)
    rearm = sheet(5, 40, entry("GLOBAL", "ALL", size_factor="0.75"))
    found = both([GLOBAL_AND_SYMBOL, stop, rearm], 1000)
    assert found == NotCovered(CoverageMiss.DISARM_ALL)
    only_new = sheet(6, 40, entry("SYMBOL", SYMBOL, size_factor="0.25"))
    newest = both([stop, only_new], 1000)
    assert isinstance(newest, Authority)
    assert newest.arm_id == arm(6)
    same_time = sheet(7, 30, entry("GLOBAL", "ALL"))
    assert both([stop, same_time], 1000) == NotCovered(CoverageMiss.DISARM_ALL)


def test_sides_must_match_and_flat_is_never_covered() -> None:
    short_only = sheet(1, 0, entry("GLOBAL", "ALL", sides="SHORT"))
    assert both([short_only], 1) == NotCovered(CoverageMiss.NOT_ARMED)
    assert isinstance(both([short_only], 1, side=SHORT), Authority)
    long_only = sheet(1, 0, entry("GLOBAL", "ALL", sides="LONG"))
    assert isinstance(both([long_only], 1), Authority)
    assert not ArmSides.BOTH.covers(PositionDirection.FLAT)


def test_the_validity_is_capped_by_arming_max_valid_s() -> None:
    found = both([GLOBAL_AND_SYMBOL], 1000, max_valid_s=300)
    assert isinstance(found, Authority)
    assert found.valid_until_ms == 300_000
    assert both([GLOBAL_AND_SYMBOL], 300_000, max_valid_s=300) == NotCovered(CoverageMiss.NOT_ARMED)


def test_an_exclusion_lapses_after_max_valid_s() -> None:
    excluded = sheet(3, 0, excluded=((SYMBOL, "NEWS"),))
    rearm = sheet(4, 3_000_000, entry("GLOBAL", "ALL"))
    assert both([excluded, rearm], 3_599_999) == NotCovered(CoverageMiss.EXCLUDED)
    assert isinstance(both([excluded, rearm], 3_600_000), Authority)


def test_the_newest_entry_per_lineage_and_scope_wins() -> None:
    disarm = sheet(2, 10, entry("GLOBAL", "ALL", state="DISARMED"))
    rearm = sheet(3, 20, entry("GLOBAL", "ALL", size_factor="0.25"))
    found = both([sheet(1, 0, entry("GLOBAL", "ALL")), disarm, rearm], 1000)
    assert isinstance(found, Authority)
    assert (found.arm_id, found.size_factor) == (arm(3), Decimal("0.25"))
    assert both([rearm, disarm, sheet(1, 0, entry("GLOBAL", "ALL"))], 1000) == found
    same_time = sheet(9, 20, entry("GLOBAL", "ALL", state="DISARMED"))
    assert both([rearm, same_time], 1000) == NotCovered(CoverageMiss.DISARMED)


def test_a_sheet_decided_after_now_does_not_count_yet() -> None:
    later = sheet(1, 5000, entry("GLOBAL", "ALL"))
    assert both([later], 4999) == NotCovered(CoverageMiss.NOT_ARMED)
    assert isinstance(both([later], 5000), Authority)
    later_exclusion = sheet(2, 5000, excluded=((SYMBOL, "DELISTING"),))
    assert isinstance(both([GLOBAL_AND_SYMBOL, later_exclusion], 4999), Authority)


def test_the_earliest_valid_until_and_ties_of_scope_by_arm_id() -> None:
    first = sheet(2, 0, entry("FAMILY", FAMILY, valid_minutes=10))
    second = sheet(1, 60_000, entry("CLUSTER", CLUSTER, valid_minutes=60, size_factor="0.75"))
    found = both([first, second], 120_000)
    assert found == Authority(arm(1), 10 * MINUTE, ScopeKind.CLUSTER, CLUSTER, Decimal("0.75"))
    older_id = sheet(8, 0, entry("SYMBOL", SYMBOL, size_factor="0.25"))
    newer_id = sheet(9, 0, entry("SYMBOL", SYMBOL))
    tied = both([newer_id, older_id], 1)
    assert isinstance(tied, Authority)
    assert (tied.arm_id, tied.size_factor) == (arm(9), Decimal(1))


def test_a_disarmed_entry_does_not_lapse_with_its_validity() -> None:
    """The oracle's reading (the conservative side): only a newer entry of the same key or a
    newer statement lifts a DISARMED."""
    disarm = sheet(2, 0, entry("FAMILY", FAMILY, state="DISARMED", valid_minutes=5))
    arming = sheet(3, 2 * 3_600_000, entry("GLOBAL", "ALL"))
    assert both([disarm, arming], 2 * 3_600_000 + 1) == NotCovered(CoverageMiss.DISARMED)
    lifted = sheet(4, 2 * 3_600_000, entry("FAMILY", FAMILY))
    assert isinstance(both([disarm, arming, lifted], 2 * 3_600_000 + 1), Authority)


def test_a_family_or_cluster_entry_covers_only_its_own_name() -> None:
    other_family = sheet(1, 0, entry("FAMILY", "TRADFI"))
    other_cluster = sheet(2, 0, entry("CLUSTER", "MEME"))
    other_symbol = sheet(3, 0, entry("SYMBOL", "SOLUSDT"))
    assert both([other_family, other_cluster, other_symbol], 1) == NotCovered(
        CoverageMiss.NOT_ARMED
    )
    other_lineage = sheet(4, 0, replace(entry("GLOBAL", "ALL"), lineage_id="lin_other"))
    assert both([other_lineage], 1) == NotCovered(CoverageMiss.NOT_ARMED)


# --- a seeded corpus: product and oracle agree on every query ------------------------------------

_SCOPES: Final = (
    ("GLOBAL", "ALL"),
    ("FAMILY", FAMILY),
    ("CLUSTER", CLUSTER),
    ("SYMBOL", SYMBOL),
    ("FAMILY", "TRADFI"),
)
_FACTORS: Final = ("0.25", "0.5", "0.75", "1.0")


class _Lcg:
    def __init__(self, seed: int) -> None:
        self.x = seed

    def next(self, bound: int) -> int:
        self.x = (1103515245 * self.x + 12345) % 2**31
        return self.x % bound


def _random_sheets(rng: _Lcg) -> list[oracle.Sheet]:
    sheets: list[oracle.Sheet] = []
    for _ in range(rng.next(5) + 1):
        keys: set[tuple[str, str, str]] = set()
        entries: list[oracle.Entry] = []
        for _ in range(rng.next(4)):
            lineage = (LINEAGE, "lin_other")[rng.next(2)]
            scope, value = _SCOPES[rng.next(len(_SCOPES))]
            if (lineage, scope, value) in keys:
                continue
            keys.add((lineage, scope, value))
            entries.append(
                oracle.Entry(
                    lineage,
                    scope,
                    value,
                    state=("ARMED", "ARMED", "DISARMED")[rng.next(3)],
                    sides=("LONG", "SHORT", "BOTH")[rng.next(3)],
                    size_factor=_FACTORS[rng.next(4)],
                    valid_minutes=5 + rng.next(56),
                )
            )
        excluded = ((SYMBOL, "NEWS"),) if rng.next(8) == 0 else ()
        at = rng.next(4) * 600_000
        sheets.append(
            oracle.Sheet(arm(rng.next(50)), at, tuple(entries), excluded, rng.next(10) == 0)
        )
    unique = {s.arm_id: s for s in sheets}
    return list(unique.values())


def test_product_and_oracle_agree_on_400_seeded_sheet_sets() -> None:
    rng = _Lcg(20261023)
    answers: dict[str, int] = {}
    for _ in range(400):
        sheets = _random_sheets(rng)
        for now in (0, 300_000, 1_200_000, 2_400_000, 3_599_999, 4_000_000):
            for side in (LONG, SHORT):
                found = both(sheets, now, side=side)
                key = found.reason.value if isinstance(found, NotCovered) else "COVERED"
                answers[key] = answers.get(key, 0) + 1
    assert set(answers) == {"COVERED", "NOT_ARMED", "DISARMED", "DISARM_ALL", "EXCLUDED"}


# --- records -------------------------------------------------------------------------------------


def _good_record() -> dict[str, object]:
    return arming_record(product_sheet(GLOBAL_AND_SYMBOL))


def test_a_sheet_record_round_trips() -> None:
    record = _good_record()
    parsed = arming_sheet_of(record)
    assert parsed == product_sheet(GLOBAL_AND_SYMBOL)
    assert arming_record(parsed) == record
    entries = record["entries"]
    assert isinstance(entries, list)
    assert [row["size_factor"] for row in entries] == ["1.0", "0.5"]


def _with_entry(**changes: object) -> dict[str, object]:
    record = _good_record()
    entries = record["entries"]
    assert isinstance(entries, list)
    record["entries"] = [dict(entries[0], **changes), *entries[1:]]
    return record


REFUSALS: Final = [
    ("size_factor 1.5", _with_entry(size_factor="1.5"), ArmingFaultCode.SIZE_FACTOR),
    ("size_factor as a JSON number", _with_entry(size_factor=1.0), ArmingFaultCode.SIZE_FACTOR),
    (
        "size_factor as a Decimal",
        _with_entry(size_factor=Decimal("0.5")),
        ArmingFaultCode.SIZE_FACTOR,
    ),
    ("size_factor 0.50", _with_entry(size_factor="0.50"), ArmingFaultCode.SIZE_FACTOR),
    ("size_factor 1", _with_entry(size_factor="1"), ArmingFaultCode.SIZE_FACTOR),
    ("valid_minutes 61", _with_entry(valid_minutes=61), ArmingFaultCode.VALID_MINUTES),
    ("valid_minutes 4", _with_entry(valid_minutes=4), ArmingFaultCode.VALID_MINUTES),
    ("valid_minutes true", _with_entry(valid_minutes=True), ArmingFaultCode.VALID_MINUTES),
    ("valid_minutes text", _with_entry(valid_minutes="60"), ArmingFaultCode.VALID_MINUTES),
    ("a malformed lineage", _with_entry(lineage_id="Pump Hunter"), ArmingFaultCode.LINEAGE_ID),
    ("an empty lineage", _with_entry(lineage_id=""), ArmingFaultCode.LINEAGE_ID),
    ("a lineage that is not text", _with_entry(lineage_id=7), ArmingFaultCode.WRONG_TYPE),
    ("an empty scope value", _with_entry(scope_value=""), ArmingFaultCode.SCOPE_VALUE),
    ("an empty size factor", _with_entry(size_factor=""), ArmingFaultCode.SIZE_FACTOR),
    ("an empty state", _with_entry(state=""), ArmingFaultCode.OUTSIDE_ENUM),
    ("free text in an entry", _with_entry(note="arm it, trust me"), ArmingFaultCode.UNKNOWN_FIELD),
    (
        "a scope kind outside the enum",
        _with_entry(scope_kind="SECTOR"),
        ArmingFaultCode.OUTSIDE_ENUM,
    ),
    ("a GLOBAL entry not ALL", _with_entry(scope_value="EVERYTHING"), ArmingFaultCode.SCOPE_VALUE),
    ("a state outside the enum", _with_entry(state="HALF"), ArmingFaultCode.OUTSIDE_ENUM),
    (
        "a rationale outside the enum",
        _with_entry(rationale_code="GUT_FEELING"),
        ArmingFaultCode.OUTSIDE_ENUM,
    ),
    ("a number as a scope kind", _with_entry(scope_kind=3), ArmingFaultCode.WRONG_TYPE),
]


@pytest.mark.parametrize(("case", "record", "code"), REFUSALS, ids=[row[0] for row in REFUSALS])
def test_plan_6_10s_refusal_corpus(
    case: str, record: dict[str, object], code: ArmingFaultCode
) -> None:
    refused = arming_sheet_of(record)
    assert isinstance(refused, ArmingRefusal), case
    assert code in refused.codes, refused
    assert all(fault.where.startswith("entries[0].") for fault in refused.faults)


def test_sheet_level_refusals() -> None:
    good = _good_record()
    entries = good["entries"]
    assert isinstance(entries, list)
    cases: list[tuple[dict[str, object], ArmingFaultCode]] = [
        (dict(good, note="the brains are sure"), ArmingFaultCode.UNKNOWN_FIELD),
        ({k: v for k, v in good.items() if k != "excluded"}, ArmingFaultCode.MISSING_FIELD),
        (dict(good, arm_id="arm_1"), ArmingFaultCode.ARM_ID),
        (dict(good, arm_id=""), ArmingFaultCode.ARM_ID),
        (dict(good, arm_id=7), ArmingFaultCode.WRONG_TYPE),
        (dict(good, discussion_ref=""), ArmingFaultCode.DISCUSSION_REF),
        (dict(good, excluded=[{"symbol": "", "reason": "NEWS"}]), ArmingFaultCode.SYMBOL),
        (dict(good, arm_id="dec_" + "0" * 26), ArmingFaultCode.ARM_ID),
        (dict(good, discussion_ref="the chat"), ArmingFaultCode.DISCUSSION_REF),
        (dict(good, decided_at_exch_ms=-1), ArmingFaultCode.DECIDED_AT),
        (dict(good, decided_at_exch_ms="0"), ArmingFaultCode.DECIDED_AT),
        (dict(good, disarm_all="no"), ArmingFaultCode.WRONG_TYPE),
        (dict(good, entries="GLOBAL"), ArmingFaultCode.WRONG_TYPE),
        (dict(good, entries=[entries[0], entries[0]]), ArmingFaultCode.DUPLICATE_ENTRY),
        (
            dict(good, entries=[entries[0]] * (MAX_SHEET_ENTRIES + 1)),
            ArmingFaultCode.TOO_MANY_ENTRIES,
        ),
        (
            dict(good, excluded=[{"symbol": SYMBOL, "reason": "NEWS"}] * 2),
            ArmingFaultCode.DUPLICATE_EXCLUSION,
        ),
        (
            dict(
                good,
                excluded=[
                    {"symbol": f"S{i}USDT", "reason": "NEWS"} for i in range(MAX_SHEET_EXCLUDED + 1)
                ],
            ),
            ArmingFaultCode.TOO_MANY_EXCLUDED,
        ),
        (dict(good, excluded=[{"symbol": "eth", "reason": "NEWS"}]), ArmingFaultCode.SYMBOL),
        (
            dict(good, excluded=[{"symbol": SYMBOL, "reason": "RUMOUR"}]),
            ArmingFaultCode.OUTSIDE_ENUM,
        ),
        (dict(good, excluded=["ETHUSDT"]), ArmingFaultCode.WRONG_TYPE),
    ]
    for record, code in cases:
        refused = arming_sheet_of(record)
        assert isinstance(refused, ArmingRefusal), record
        assert code in refused.codes, (code, refused)
    assert isinstance(arming_sheet_of(["sheet"]), ArmingRefusal)
    assert arming_sheet_of(dict(good, entries=[], disarm_all=True)) == ArmingSheet(
        arm(1), 0, "epi_ref", (), (), disarm_all=True
    )


def _replaced(record: dict[str, object], path: tuple[str, ...], value: object) -> object:
    """``record`` with the field at ``path`` (``entries``/``excluded`` mean their first row)
    set to ``value``."""
    if len(path) == 1:
        return dict(record, **{path[0]: value})
    rows = record[path[0]]
    assert isinstance(rows, list)
    return dict(record, **{path[0]: [dict(rows[0], **{path[1]: value}), *rows[1:]]})


def test_no_value_in_any_field_makes_the_reader_raise() -> None:
    """Brain AMENDMENT 4 records are re-read by core (defence in depth): an empty string, a
    number, None or a bool in any field is a refusal with a reason, never an exception."""
    good = dict(_good_record(), excluded=[{"symbol": SYMBOL, "reason": "NEWS"}])
    entries = good["entries"]
    assert isinstance(entries, list)
    paths = [(key,) for key in good] + [("entries", key) for key in entries[0]]
    paths += [("excluded", "symbol"), ("excluded", "reason")]
    valid = {
        (("decided_at_exch_ms",), 7),
        (("entries", "valid_minutes"), 7),
        (("disarm_all",), True),
    }
    refused = 0
    for path in paths:
        for value in ("", 7, None, True, "x"):
            parsed = arming_sheet_of(_replaced(good, path, value))
            if (path, value) in valid:
                assert isinstance(parsed, ArmingSheet), (path, value)
                continue
            assert isinstance(parsed, ArmingRefusal), (path, value)
            assert parsed.faults, (path, value)
            refused += 1
    assert refused == 5 * len(paths) - len(valid)


def test_typed_values_refuse_what_plan_6_10_forbids() -> None:
    def make(**changes: object) -> ArmingEntry:
        fields: dict[str, object] = {
            "lineage_id": LINEAGE,
            "scope_kind": ScopeKind.GLOBAL,
            "scope_value": "ALL",
            "state": ArmState.ARMED,
            "sides": ArmSides.BOTH,
            "size_factor": Decimal("0.5"),
            "valid_minutes": 30,
            "rationale_code": RationaleCode.REGIME_FIT,
        }
        fields.update(changes)
        return ArmingEntry(**fields)  # type: ignore[arg-type]

    assert make().size_factor == Decimal("0.5")
    for changes in (
        {"size_factor": Decimal("1.5")},
        {"size_factor": Decimal("0.3")},
        {"valid_minutes": 61},
        {"valid_minutes": 4},
        {"scope_kind": ScopeKind.SYMBOL, "scope_value": "eth"},
        {"lineage_id": "X"},
    ):
        with pytest.raises(ValueError, match=r"plan 6\.10"):
            make(**changes)
    with pytest.raises(ValueError, match="reference symbol"):
        ExcludedSymbol("ETH-USDT", ExclusionReason.NEWS)
    entry_ok = make()
    with pytest.raises(ValueError, match=r"6\.6b"):
        ArmingSheet(arm(1), 0, "epi_ref", (entry_ok, entry_ok), (), disarm_all=False)
    with pytest.raises(ValueError, match=r"6\.6b"):
        ArmingSheet("arm_x", 0, "epi_ref", (), (), disarm_all=False)


@pytest.mark.parametrize(
    ("seconds", "ok"), [(299, False), (300, True), (3600, True), (3601, False)]
)
def test_arming_max_valid_s_lies_in_300_3600(seconds: int, ok: bool) -> None:
    if ok:
        assert ArmingParams(seconds).max_valid_ms == seconds * 1000
    else:
        with pytest.raises(ValueError, match=r"300\.\.3600"):
            ArmingParams(seconds)
