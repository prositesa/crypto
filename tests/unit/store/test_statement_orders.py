"""Original FULL Risk/TX1/machine history; synthetic business/exchange DATA.

These read controls grant no LIVE, SafeBox, financial completeness or deployment
authority. Corruption subjects are detached copies of actual audited payloads.
"""

from __future__ import annotations

import asyncio
import hashlib
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_order_table import native
from tests.unit.store.test_order_machine import MachineRig, machine_rig, machine_row
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos import statement_orders as module
from trader.store.repos.base import effect_hash, record_plain
from trader.store.repos.models import DispatchRow, OrderMachineRow
from trader.store.repos.statement_orders import StatementOrders
from trader_domain.account_statement import StatementLimitError, StatementQuery
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import EvidenceSource
from trader_domain.guard_wire import WriteRequest, decode, encode
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId
from trader_safebox.guard.backstops import Action, Attribution, Backstop, Form, Trigger
from trader_safebox.guard.money import Side
from trader_safebox.guard.rules import Role
from trader_safebox.guard.shell import backstop_request
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader.store.connection import ReaderConnection, WriterConnection
    from trader_domain.account_statement import StatementRow


def original_payload(current: MachineRig, action: str) -> tuple[int, dict[str, object]]:
    owner = current.risk.runtime.core_writer

    def read(reader: ReaderConnection, check: Callable[[], None]) -> tuple[int, dict[str, object]]:
        audit = AuditLog(reader, owner.clock, abort_check=check)
        audit.verify_new()
        selected = reader.query("SELECT seq FROM audit_log WHERE action=? ORDER BY seq", (action,))
        assert len(selected) == 1
        sequence = selected[0][0]
        assert type(sequence) is int
        return sequence, dict(audit.payload(sequence))

    return asyncio.run(owner.read_snapshot(read, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))


def query(current: MachineRig, *, venue: VenueId | None = None) -> StatementQuery:
    return StatementQuery(
        book=RiskBook.LIVE,
        venue_id=venue,
        from_ms=0,
        to_ms=current.risk.runtime.clock.now_utc_ns() // NS_PER_MS + 1,
    )


def project(
    current: MachineRig,
    payload: dict[str, object],
    sequence: int,
    *,
    selection: StatementQuery | None = None,
    cut: int | None = None,
) -> StatementRow | None:
    owner = current.risk.runtime.core_writer

    def read(reader: ReaderConnection, check: Callable[[], None]) -> StatementRow | None:
        head = AuditLog(reader, owner.clock, abort_check=check).verify_new()
        return StatementOrders(
            reader, selection or query(current), head.sequence if cut is None else cut, check
        ).project(payload, sequence)

    return asyncio.run(owner.read_snapshot(read, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))


def changed_after(payload: dict[str, object], **changes: object) -> dict[str, object]:
    original = OrderMachineRow.model_validate_json(canonical_bytes(payload["after"]), strict=True)
    updated = original.model_copy(update=changes)
    return {**payload, "after": record_plain(updated), "effect_hash": effect_hash(updated)}


def test_original_primary_after_image_has_unique_historical_request_and_safe_native_fields(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        sequence, payload = original_payload(current, "ORDER_MACHINE_CREATED")
        reserve_sequence, _ = original_payload(current, "DISPATCH_RESERVE")
        created = machine_row(current)
        assert current.risk.runtime.journal.claim_sent(current.record)
        # The materialized dispatch is now SENT, but the join remains original TX1.
        result = project(current, payload, sequence, cut=sequence)
        assert result is not None
        values = dict(result.values)
        assert result.source_table == "order_machine"
        assert result.source_key == (machine_row(current).dk,)
        assert result.audit_seq == sequence
        assert result.observed_utc_ns == created.ts_utc_ns
        assert result.event_time_ms is None
        assert values["state"] == "CREATED"
        assert values["revision"] == 1
        assert values["stage"] == "CREATED"
        assert values["request_audit_seq"] == reserve_sequence < sequence
        assert values["side"] == "BUY"
        assert values["request_side"] == "BUY"
        assert values["request_type"] == "LIMIT"
        assert values["request_price"] == "82760"
        assert values["request_timeInForce"] == "GTC"
        assert values["request_px"] is None
        assert values["request_ordType"] is None
        assert not {
            "baseline_json",
            "current_json",
            "record_json",
            "canonical_request",
            "boot_id",
            "clock_json",
            "request_hash",
            "signed_ts_ms",
            "financial_head",
            "margin_asset",
            "realized_pnl",
        }.intersection(values)
        assert result.realized_pnl_asset is None


@pytest.mark.parametrize("subject", ["effect", "hash", "body", "scope", "key", "request"])
def test_changed_audited_effect_hash_body_scope_or_request_never_projects(
    tmp_path: Path,
    subject: str,
) -> None:
    with machine_rig(tmp_path) as current:
        sequence, payload = original_payload(current, "ORDER_MACHINE_CREATED")
        if subject == "effect":
            payload["effect_hash"] = "0" * 64
        elif subject == "hash":
            payload = changed_after(payload, current_hash="0" * 64)
        elif subject == "body":
            row = machine_row(current)
            noncanonical = row.current_json + " "
            payload = changed_after(
                payload,
                current_json=noncanonical,
                current_hash=hashlib.sha256(noncanonical.encode("ascii")).hexdigest(),
            )
        elif subject == "scope":
            payload = changed_after(payload, symbol="ETHUSDT")
        elif subject == "key":
            payload["key"] = ["foreign"]
        else:
            payload = changed_after(payload, request_hash="0" * 64)
        with pytest.raises(AuditIntegrityError, match="STATEMENT_ORDER_"):
            project(current, payload, sequence)


def test_original_dispatch_codec_refuses_changed_after_and_record_bindings(tmp_path: Path) -> None:
    with machine_rig(tmp_path) as current:
        _, payload = original_payload(current, "DISPATCH_RESERVE")
        machine = machine_row(current)
        with pytest.raises(AuditIntegrityError, match="REQUEST_AFTER_CHANGED"):
            module._dispatch({**payload, "effect_hash": "0" * 64}, machine, current.initial)
        row = DispatchRow.model_validate_json(canonical_bytes(payload["after"]), strict=True)
        updated = row.model_copy(update={"symbol": "ETHUSDT"})
        with pytest.raises(AuditIntegrityError, match="REQUEST_BINDING_CHANGED"):
            module._dispatch(
                {**payload, "after": record_plain(updated), "effect_hash": effect_hash(updated)},
                machine,
                current.initial,
            )
        malformed = row.model_copy(update={"record_json": "{}"})
        with pytest.raises(AuditIntegrityError, match="REQUEST_DOCUMENT_CHANGED"):
            module._dispatch(
                {
                    **payload,
                    "after": record_plain(malformed),
                    "effect_hash": effect_hash(malformed),
                },
                machine,
                current.initial,
            )


def test_later_replayed_reservation_cannot_hide_behind_cached_historical_match(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        owner = current.risk.runtime.core_writer
        created_seq, created = original_payload(current, "ORDER_MACHINE_CREATED")
        _, reserved = original_payload(current, "DISPATCH_RESERVE")

        def replay(writer: WriterConnection) -> None:
            # Deliberately corrupt DATA history through a real FULL audit append;
            # this is neither a native reservation nor admission/dispatch proof.
            require_full(writer)
            with writer.transaction():
                AuditLog(writer, owner.clock).append_pending(
                    "DISPATCH_RESERVE",
                    reserved,
                    AuditContext(
                        current.record.origin.value, "execution.db_journal", RiskBook.LIVE
                    ),
                    input_ref=current.record.request_hash,
                )

        owner.call(replay)
        assert current.risk.runtime.journal.claim_sent(current.record)
        claimed_seq, claimed = original_payload(current, "ORDER_MACHINE_CLAIMED")

        def read(reader: ReaderConnection, check: Callable[[], None]) -> None:
            head = AuditLog(reader, owner.clock, abort_check=check).verify_new()
            history = StatementOrders(reader, query(current), head.sequence, check)
            earlier = history.project(created, created_seq)
            assert earlier is not None
            with pytest.raises(AuditIntegrityError, match="REQUEST_AMBIGUOUS"):
                history.project(claimed, claimed_seq)

        asyncio.run(owner.read_snapshot(read, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))


def test_original_read_abort_is_retained_before_request_or_projection_completion(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        sequence, payload = original_payload(current, "ORDER_MACHINE_CREATED")
        owner = current.risk.runtime.core_writer
        interrupted = TimeoutError("original immutable caller deadline")

        def read(reader: ReaderConnection, owner_check: Callable[[], None]) -> None:
            head = AuditLog(reader, owner.clock, abort_check=owner_check).verify_new()
            checks = 0

            def check() -> None:
                nonlocal checks
                owner_check()
                checks += 1
                if checks == 2:
                    raise interrupted

            StatementOrders(reader, query(current), head.sequence, check).project(payload, sequence)

        with pytest.raises(TimeoutError) as observed:
            asyncio.run(owner.read_snapshot(read, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
        assert observed.value is interrupted


def test_original_exchange_time_selects_late_event_in_half_open_window_and_source_cut(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        assert current.risk.runtime.journal.claim_sent(current.record)
        sent = current.machine.read(current.record.key)
        current.oms.acknowledge(
            current.record.key,
            sent,
            native(sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000),
        )
        sequence, payload = original_payload(current, "ORDER_MACHINE_NATIVE_EVIDENCE")
        selected = StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=1000, to_ms=1001)
        result = project(current, payload, sequence, selection=selected)
        assert result is not None
        assert result.event_time_ms == 1000
        assert result.observed_utc_ns == machine_row(current).ts_utc_ns
        assert result.observed_utc_ns // NS_PER_MS > selected.to_ms
        assert dict(result.values)["state"] == "ACKED"
        assert (
            project(
                current,
                payload,
                sequence,
                selection=StatementQuery(
                    book=RiskBook.LIVE, venue_id=None, from_ms=999, to_ms=1000
                ),
            )
            is None
        )
        assert (
            project(current, payload, sequence, selection=query(current, venue=VenueId.OKX)) is None
        )
        with pytest.raises(AuditIntegrityError, match="MACHINE_CUT_CHANGED"):
            project(current, payload, sequence, cut=sequence - 1)


@pytest.mark.parametrize("budget", ["rows", "bytes", "bytes_total"])
def test_original_machine_and_request_have_independent_bounded_source_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    budget: str,
) -> None:
    with machine_rig(tmp_path) as current:
        sequence, payload = original_payload(current, "ORDER_MACHINE_CREATED")
        if budget == "rows":
            # One real machine consumes the first slot; its actual request is second.
            monkeypatch.setattr(module, "STATEMENT_MAX_ROWS", 1)
        elif budget == "bytes":
            monkeypatch.setattr(
                module, "STATEMENT_CONTENT_BYTES", len(canonical_bytes(payload)) - 1
            )
        else:
            _, request = original_payload(current, "DISPATCH_RESERVE")
            machine_bytes, request_bytes = (
                len(canonical_bytes(payload)),
                len(canonical_bytes(request)),
            )
            # Both individual original rows fit; their retained aggregate does not.
            byte_limit = max(machine_bytes, request_bytes)
            assert machine_bytes <= byte_limit
            assert request_bytes <= byte_limit
            assert machine_bytes + request_bytes > byte_limit
            monkeypatch.setattr(module, "STATEMENT_CONTENT_BYTES", byte_limit)
        with pytest.raises(StatementLimitError, match="STATEMENT_ORDER_SOURCE_LIMIT"):
            project(current, payload, sequence)


def test_original_observed_utc_is_half_open_when_exchange_time_is_unknown(tmp_path: Path) -> None:
    with machine_rig(tmp_path) as current:
        sequence, payload = original_payload(current, "ORDER_MACHINE_CREATED")
        observed = machine_row(current).ts_utc_ns // NS_PER_MS
        assert (
            project(
                current,
                payload,
                sequence,
                selection=StatementQuery(
                    book=RiskBook.LIVE, venue_id=None, from_ms=observed, to_ms=observed + 1
                ),
            )
            is not None
        )
        assert (
            project(
                current,
                payload,
                sequence,
                selection=StatementQuery(
                    book=RiskBook.LIVE, venue_id=None, from_ms=observed - 1, to_ms=observed
                ),
            )
            is None
        )


def test_old_native_history_does_not_consume_a_narrow_later_statement_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with machine_rig(tmp_path) as current:
        created_seq, created = original_payload(current, "ORDER_MACHINE_CREATED")
        owner = current.risk.runtime.core_writer
        clock = owner.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(NS_PER_MS)
        assert current.risk.runtime.journal.claim_sent(current.record)
        claimed_seq, claimed = original_payload(current, "ORDER_MACHINE_CLAIMED")
        now_ms = clock.now_utc_ns() // NS_PER_MS
        selection = StatementQuery(
            book=RiskBook.LIVE, venue_id=VenueId.BINANCE, from_ms=now_ms, to_ms=now_ms + 1
        )
        # Literal independent oracle: exactly one retained machine plus its one
        # genuine reservation fit two slots. Earlier observed history is excluded.
        monkeypatch.setattr(module, "STATEMENT_MAX_ROWS", 2)

        def read(reader: ReaderConnection, check: Callable[[], None]) -> None:
            head = AuditLog(reader, clock, abort_check=check).verify_new()
            history = StatementOrders(reader, selection, head.sequence, check)
            assert history.project(created, created_seq) is None
            result = history.project(claimed, claimed_seq)
            assert result is not None
            assert dict(result.values)["state"] == "SENT"
            assert result.observed_utc_ns == clock.now_utc_ns()
            assert dict(result.values)["request_audit_seq"] is not None

        asyncio.run(owner.read_snapshot(read, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))


def test_real_kraken_guard_collar_alias_preserves_exact_request_text() -> None:
    # Actual original guard builder, only DATA: no PRIMARY/native venue claim,
    # signer, permission or exchange producer is created for this alias control.
    action = Action(
        backstop=Backstop.B2,
        trigger=Trigger.B2,
        role=Role.GFL,
        venue=Venue.KRAKEN,
        symbol="PF_XBTUSD",
        closes=Side.LONG,
        form=Form.CLOSE_IOC,
        qty=Decimal("0.0037"),
        price=Decimal("60348.125"),
        attribution=Attribution.MARKET_BACKSTOP,
    )
    segment, endpoint, params = backstop_request(action, "gflL00" + "0" * 26)
    assert (segment, endpoint) == ("KRAKEN_PF", "KR-W1")
    assert params["limitPrice"] == "60348.125"
    wire = WriteRequest(
        request_id="kr-alias-data",
        venue=VenueId.KRAKEN,
        segment=segment,
        endpoint_id=endpoint,
        params=params,
        client_id="gflL00" + "0" * 26,
        intent_id=None,
        envelope=None,
    )
    actual = module._request_values(decode(WriteRequest, encode(wire)))
    assert actual["request_limitPrice"] == "60348.125"
    assert actual["request_orderType"] == "ioc"
    assert actual["request_side"] == "sell"
    assert actual["request_price"] is None
    assert actual["request_px"] is None
