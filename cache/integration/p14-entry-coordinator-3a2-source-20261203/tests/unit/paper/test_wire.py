"""Explicit deterministic wire decisions and real per-host measured RTT windows."""

import asyncio
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.paper import DEADLINE, order, rig
from trader.adapters.paper.wire import HashFaultSource, PaperWire
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import (
    Repository,
    RepositoryError,
    effect_hash,
    effect_key,
    insert_pending,
    load_row,
    sql_values,
)
from trader.store.repos.events import read_events
from trader.store.repos.models import PaperOrderRow
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.market_quality import RestRttWindow
from trader_domain.paper_money import (
    PAPER_MONEY_CODEC_FIELD,
    PaperMoneyCodec,
    paper_decimal_from_text,
    paper_decimal_text,
)
from trader_domain.paper_ports import PaperTransition, decode_transition, encode_transition
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import plain_object
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    from tests.unit.paper import Rig


def test_hash_fault_source_is_seed_counter_deterministic_without_entropy() -> None:
    source = HashFaultSource()
    first = [source.choose(seed=1, counter=i, rate=Decimal("0.002")) for i in range(100)]
    assert first == [
        HashFaultSource().choose(seed=1, counter=i, rate=Decimal("0.002")) for i in range(100)
    ]
    assert source.choose(seed=1, counter=0, rate=Decimal(0)) == "NONE"
    assert source.choose(seed=1, counter=0, rate=Decimal(1)) != "NONE"


def test_rtt_is_actual_per_host_median_and_missing_stale_never_become_zero() -> None:
    samples = RestRttWindow()
    wire = PaperWire(samples, HashFaultSource())
    with pytest.raises(ValueError, match="missing or stale"):
        wire.plan(host="fapi", mono_ns=100, max_age_ns=50, seed=1, counter=0, rate=Decimal(0))
    assert samples.add("fapi", 100, 23.0)
    assert samples.add("dapi", 100, 47.0)
    assert (
        wire.plan(
            host="fapi", mono_ns=100, max_age_ns=50, seed=1, counter=0, rate=Decimal(0)
        ).rtt_ns
        == 23_000_000
    )
    assert (
        wire.plan(
            host="dapi", mono_ns=100, max_age_ns=50, seed=1, counter=0, rate=Decimal(0)
        ).event_delay_ns
        == 23_500_000
    )
    with pytest.raises(ValueError, match="missing or stale"):
        wire.plan(host="fapi", mono_ns=151, max_age_ns=50, seed=1, counter=0, rate=Decimal(0))


def test_complete_codec_roundtrip_and_unbound_mirror_refusal(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            req = order(r.settings.profiles[0])
            await r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            saved = r.repo.latest(r.settings.scope)
            assert saved is not None
            raw = encode_transition(saved.transition)
            assert encode_transition(decode_transition(raw)) == raw
            assert decode_transition(raw) == saved.transition
            # Real construction and persisted input retain the mirror invariant. Own
            # model_copy/vars tampering is outside the runtime counterfeit threat model.
            with pytest.raises(ValueError, match="mirrors"):
                PaperTransition.model_validate(
                    {**vars(saved.transition), "orders": ()}, strict=True
                )
            unbound = plain_object(loads_strict(raw))
            unbound["orders"] = []
            with pytest.raises(ValueError, match="mirrors"):
                decode_transition(canonical_bytes(unbound))
            assert r.repo.latest(r.settings.scope) == saved

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("amount", "size"),
    [
        pytest.param(Decimal("1." + "1" * 399), 401, id="coefficient400"),
        pytest.param(Decimal("1e-31"), 33, id="derived-exponent-not-exchange30"),
        pytest.param(Decimal("1e-1022"), 1024, id="fractional-sql1024"),
        pytest.param(Decimal("1e400"), 401, id="positive-exponent-normalization"),
        pytest.param(Decimal("1e1023"), 1024, id="integer-sql1024"),
        pytest.param(Decimal("-1e1022"), 1024, id="negative-integer-sql1024"),
        pytest.param(Decimal("-1e-1021"), 1024, id="negative-fractional-sql1024"),
    ],
)
def test_exact_derived_paper_text_preserves_value_at_actual_bounds(
    amount: Decimal, size: int
) -> None:
    text = paper_decimal_text(amount)
    assert len(text) == size
    assert paper_decimal_from_text(text) == amount
    assert paper_decimal_text(paper_decimal_from_text(text)) == text
    with pytest.raises(CanonicalJsonError, match="exchange bounds"):
        # The approved internal PAPER codec does not widen the real exchange codec.
        canonical_bytes(amount)


@pytest.mark.parametrize(
    "amount",
    [
        pytest.param(True, id="boolean"),
        pytest.param(1.0, id="float"),
        pytest.param(Decimal("NaN"), id="nan"),
        pytest.param(Decimal("Infinity"), id="infinite"),
        pytest.param(Decimal("1." + "1" * 400), id="coefficient401"),
        pytest.param(Decimal("1e10000000"), id="unbounded-integer-allocation"),
        pytest.param(Decimal("1e-10000000"), id="unbounded-fraction-allocation"),
        # Exactly one character past the existing 1024-character SQL field.
        pytest.param(Decimal("1e-1023"), id="fractional-sql1025"),
        pytest.param(Decimal("1e1024"), id="integer-sql1025"),
        pytest.param(Decimal("-1e1023"), id="negative-integer-sql1025"),
        pytest.param(Decimal("-1e-1022"), id="negative-fractional-sql1025"),
    ],
)
def test_derived_paper_text_refuses_foreign_nonfinite_or_unstorable_values(amount: object) -> None:
    with pytest.raises(ValueError, match="derived PAPER"):
        paper_decimal_text(cast("Decimal", amount))


@pytest.mark.parametrize(
    "text", ["1e0", "1.0", "-0", "1" + "0" * 1024, "-1" + "0" * 1023, "0." + "0" * 1022 + "1"]
)
def test_derived_paper_decode_cannot_change_noncanonical_wire_money(text: str) -> None:
    with pytest.raises(ValueError, match="derived PAPER"):
        paper_decimal_from_text(text)


def _assert_positive_exponent_and_null_codec(
    r: "Rig", context: AuditContext, row: PaperOrderRow
) -> None:
    codec = PaperMoneyCodec.DERIVED_V1
    generic = Repository(r.owner, context, money_codec=codec)
    boundary = row.model_copy(
        update={
            "client_id": "codec-positive-exponent",
            "order_id": "codec-positive-exponent-order",
            "avg_price": Decimal("1e400"),
        }
    )
    assert generic.insert(boundary, event_kind="PAPER_CODEC_CONTROL") == boundary
    decoded = generic.get(PaperOrderRow, boundary.client_id)
    assert decoded == boundary
    assert decoded is not None
    assert decoded.avg_price is not None
    assert len(decoded.avg_price.as_tuple().digits) == 1
    events = r.owner.call(lambda writer: read_events(writer, after=0, limit=256))
    controls = [event for event in events if event.kind == "PAPER_CODEC_CONTROL"]
    assert len(controls) == 1
    assert controls[0].payload[PAPER_MONEY_CODEC_FIELD] == codec.value
    with pytest.raises(CanonicalJsonError, match="exchange bounds"):
        r.owner.call(
            lambda writer: load_row(
                writer, PaperOrderRow, (boundary.client_id,), r.clock, verify_effect=False
            )
        )
    null_row = row.model_copy(update={"client_id": "codec-null", "order_id": "codec-null-order"})

    def apply(writer: WriterConnection) -> None:
        with writer.transaction():
            payload = {
                PAPER_MONEY_CODEC_FIELD: None,
                "effects": {
                    effect_key(null_row, money_codec=codec): effect_hash(
                        null_row, money_codec=codec
                    )
                },
            }
            audit = AuditLog(writer, r.clock).append_pending("PAPER_CODEC_NULL", payload, context)
            insert_pending(writer, null_row, audit.sequence, money_codec=codec)

    r.owner.call(apply)
    with pytest.raises(RepositoryError, match="VERSION_REFUSED"):
        generic.get(PaperOrderRow, null_row.client_id)
    # Unverified legacy interpretation is not version/integrity acceptance.
    assert (
        r.owner.call(
            lambda writer: load_row(
                writer, PaperOrderRow, (row.client_id,), r.clock, verify_effect=False
            )
        )
        == row
    )


def test_actual_generic_legacy_and_versioned_paper_readers_verify_the_same_audit(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            req = order(r.settings.profiles[0])
            await r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            r.inputs.publish()
            await r.venue.refresh()
            codec = PaperMoneyCodec.DERIVED_V1
            context = AuditContext("SYSTEM", "paper.generic.codec.control", RiskBook.PAPER)
            explicit = Repository(r.owner, context, money_codec=codec)
            row = explicit.get(PaperOrderRow, req.client_id)
            assert row is not None
            assert row.avg_price == 101
            # Existing <=40 canonical row/effect preimages stay byte-identical.
            assert sql_values(row, money_codec=codec) == sql_values(row)
            assert effect_key(row, money_codec=codec) == effect_key(row)
            assert effect_hash(row, money_codec=codec) == effect_hash(row)
            _assert_positive_exponent_and_null_codec(r, context, row)
            legacy_row = row.model_copy(
                update={"client_id": "codec-legacy", "order_id": "codec-legacy-order"}
            )
            legacy = Repository(r.owner, context)
            assert legacy.insert(legacy_row, event_kind=None) == legacy_row
            assert legacy.get(PaperOrderRow, legacy_row.client_id) == legacy_row
            assert explicit.get(PaperOrderRow, legacy_row.client_id) == legacy_row
            unsupported = row.model_copy(
                update={"client_id": "codec-unknown", "order_id": "codec-unknown-order"}
            )

            def apply(writer: WriterConnection) -> None:
                with writer.transaction():
                    payload = {
                        PAPER_MONEY_CODEC_FIELD: "PAPER_DERIVED_DECIMAL_V99",
                        "effects": {
                            effect_key(unsupported, money_codec=codec): effect_hash(
                                unsupported, money_codec=codec
                            )
                        },
                    }
                    audit = AuditLog(writer, r.clock).append_pending(
                        "PAPER_CODEC_NEGATIVE", payload, context
                    )
                    insert_pending(writer, unsupported, audit.sequence, money_codec=codec)

            r.owner.call(apply)
            with pytest.raises(RepositoryError, match="VERSION_REFUSED"):
                explicit.get(PaperOrderRow, unsupported.client_id)
            with pytest.raises(RepositoryError, match="CONTEXT_REQUIRED"):
                Repository(r.owner, context).get(PaperOrderRow, req.client_id)
            with pytest.raises(RepositoryError, match="HOME_REFUSED"):
                Repository(
                    r.owner,
                    AuditContext("SYSTEM", "codec.foreign", RiskBook.LIVE),
                    money_codec=codec,
                )
            with pytest.raises(RepositoryError, match="BOOK_REFUSED"):
                sql_values(row.model_copy(update={"book": RiskBook.SIMULATION}), money_codec=codec)
            r.owner.call(lambda writer: AuditLog(writer, r.clock).verify())
            assert (
                r.owner.call(
                    lambda writer: load_row(
                        writer, PaperOrderRow, (legacy_row.client_id,), r.clock, money_codec=codec
                    )
                )
                == legacy_row
            )

    asyncio.run(scenario())
