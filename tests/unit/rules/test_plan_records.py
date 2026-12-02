"""Independent constructor/wire controls for OP12 candidate DATA; no financial pass."""

import json
from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.learn.test_adapt import changed
from tests.unit.learn.test_adapt import manifest as learning_manifest
from tests.unit.learn.test_adapt import version as learning_version
from tests.unit.trigger.support.plans import spec as plan_spec
from trader_domain.arming import (
    ArmingEntry,
    ArmingParams,
    ArmingSheet,
    ArmSides,
    ArmState,
    Authority,
    NotCovered,
    RationaleCode,
    ScopeKind,
    coverage,
)
from trader_domain.canonical_json import CanonicalJsonError
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import AdaptationSet, ParamSpec
from trader_domain.learn_vocab import Direction
from trader_domain.plan_records import (
    RuleEvidence,
    RuleReason,
    RuleRecord,
    RuleRequest,
    RuleStatus,
)
from trader_domain.plan_vocab import PlanOrigin, plan_id_of, plan_record, plan_spec_of
from trader_domain.risk_intent import RiskBook

D = Decimal


def request(
    *, book: RiskBook = RiskBook.PAPER, origin: str = "setup-1", created: int = 0
) -> RuleRequest:
    version = learning_version()
    plan = replace(
        plan_spec(origin=PlanOrigin.RULE, created=created, activated=created, until=3_600_000),
        lineage_id=version.lineage_id,
        rv=version.rule_version_id,
    )
    return RuleRequest(
        origin_id=origin,
        book=book,
        plan=plan,
        version=version,
        registrations=(
            ParamSpec(
                name="threshold",
                lo=D(0),
                hi=D(20),
                grid_step=D(1),
                default=D(10),
                direction_when_raised=Direction.TIGHTEN,
                frequency_proxy=False,
            ),
        ),
        cell=learning_manifest().cells[0].cell,
        family="CRYPTO",
        cluster="L1",
    )


def manifest() -> AdaptationSet:
    return learning_manifest()


def sheet(
    *,
    number: int = 1,
    decided: int = 0,
    minutes: int = 5,
    factor: str = "0.5",
    scope: ScopeKind = ScopeKind.SYMBOL,
) -> ArmingSheet:
    return ArmingSheet(
        arm_id=f"arm_{number:026d}",
        decided_at_exch_ms=decided,
        discussion_ref="epi_test",
        entries=(
            ArmingEntry(
                lineage_id="lineage",
                scope_kind=scope,
                scope_value="ETHUSDT" if scope is ScopeKind.SYMBOL else "ALL",
                state=ArmState.ARMED,
                sides=ArmSides.BOTH,
                size_factor=D(factor),
                valid_minutes=minutes,
                rationale_code=RationaleCode.REGIME_FIT,
            ),
        ),
        excluded=(),
        disarm_all=False,
    )


def authority() -> Authority:
    found = coverage(
        (sheet(),),
        catalogue=("lineage",),
        lineage_id="lineage",
        symbol="ETHUSDT",
        side=PositionDirection.LONG,
        now_exch_ms=1,
        family="CRYPTO",
        cluster="L1",
        params=ArmingParams(max_valid_s=3600),
    )
    assert not isinstance(found, NotCovered)
    return found


def record(*, book: RiskBook = RiskBook.PAPER, origin: str = "setup-1") -> RuleRecord:
    item = request(book=book, origin=origin)
    selected = manifest()
    return RuleRecord(
        request=item,
        effective_until_ms=300_000 if book is RiskBook.PAPER else 3_600_000,
        prepared_at_ms=1,
        adapt_set_id=selected.adapt_set_id,
        cell=selected.cells[0],
        authority=authority() if book is RiskBook.PAPER else None,
        status=RuleStatus.CANDIDATE,
        reason=None,
        evidence=(
            RuleEvidence.UNVALIDATED if book is RiskBook.PAPER else RuleEvidence.HYPOTHETICAL
        ),
    )


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_rule_request_round_trip_uses_the_original_plan_codec(book: RiskBook) -> None:
    original = request(book=book)
    restored = RuleRequest.from_bytes(original.canonical_bytes())
    assert restored == original
    assert restored.book is book
    wire = json.loads(original.canonical_bytes())
    assert wire["plan"] == plan_record(original.plan)
    assert plan_spec_of(wire["plan"]) == original.plan


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_rule_record_preserves_original_and_effective_deadlines(book: RiskBook) -> None:
    original = record(book=book)
    restored = RuleRecord.from_bytes(original.canonical_bytes())
    assert restored == original
    assert restored.request.plan.valid_until_ms == 3_600_000
    expected = 300_000 if book is RiskBook.PAPER else 3_600_000
    assert restored.admitted.spec.valid_until_ms == expected
    assert restored.admitted.plan_id == plan_id_of(
        replace(restored.request.plan, valid_until_ms=expected)
    )
    assert restored.evidence is (
        RuleEvidence.UNVALIDATED if book is RiskBook.PAPER else RuleEvidence.HYPOTHETICAL
    )


def test_simulation_record_has_no_authority_even_on_its_wire() -> None:
    original = record(book=RiskBook.SIMULATION)
    assert original.authority is None
    assert json.loads(original.canonical_bytes())["authority"] is None
    with pytest.raises(ValueError, match="structurally carries no authority"):
        changed(original, authority=authority())


@pytest.mark.parametrize("book", [RiskBook.LIVE, RiskBook.BACKTEST])
def test_rule_request_refuses_books_outside_the_two_planned_stages(book: RiskBook) -> None:
    with pytest.raises(ValueError, match="PAPER or SIMULATION"):
        request(book=book)


def test_python_request_requires_a_native_book_enum() -> None:
    with pytest.raises(TypeError, match="native RiskBook"):
        changed(request(), book="PAPER")


@pytest.mark.parametrize(
    "changes",
    [
        {"effective_until_ms": 3_600_001},
        {"effective_until_ms": 0},
        {"authority": None},
        {"cell": None},
        {"adapt_set_id": None},
        {"evidence": RuleEvidence.HYPOTHETICAL},
        {"reason": RuleReason.EXPIRED},
    ],
)
def test_candidate_record_refuses_inconsistent_external_fields(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        changed(record(), **changes)


def test_expiry_tombstone_keeps_absence_of_unobserved_facts_explicit() -> None:
    original = RuleRecord(
        request=request(),
        effective_until_ms=3_600_000,
        prepared_at_ms=3_600_000,
        adapt_set_id=None,
        cell=None,
        authority=None,
        status=RuleStatus.EXPIRED,
        reason=RuleReason.EXPIRED,
        evidence=RuleEvidence.UNVALIDATED,
    )
    restored = RuleRecord.from_bytes(original.canonical_bytes())
    assert restored == original
    assert restored.cell is None
    assert restored.authority is None
    assert restored.adapt_set_id is None


@pytest.mark.parametrize("target", ["record", "request"])
def test_wire_unknown_fields_are_refused_instead_of_silently_dropped(target: str) -> None:
    wire = json.loads(record().canonical_bytes())
    if target == "record":
        wire["financially_admitted"] = True
    else:
        wire["request"]["unknown_template_field"] = "enter immediately"
    with pytest.raises(ValidationError):
        RuleRecord.from_bytes(json.dumps(wire).encode("utf-8"))


def test_duplicate_json_keys_and_fractional_json_numbers_are_refused() -> None:
    original = record().canonical_bytes()
    duplicate = b'{"schema_version":1,' + original[1:]
    with pytest.raises(CanonicalJsonError):
        RuleRecord.from_bytes(duplicate)
    wire = json.loads(original)
    wire["prepared_at_ms"] = 1.5
    with pytest.raises(CanonicalJsonError):
        RuleRecord.from_bytes(json.dumps(wire).encode("utf-8"))
