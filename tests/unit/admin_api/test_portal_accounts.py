"""Account read API over actual PortfolioRepository/Core Writer observations and codecs."""

import asyncio
import json
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.recon.test_compare import fill
from tests.unit.store.test_portal_account_reads import balance, deadline, income, query
from trader.admin.api.portal_accounts import PortalAccountReadApi
from trader.store import core_database_settings
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos.portal_accounts import AccountReadPage, PortalAccountRepository
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.writer_thread import WriterThread
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError
from trader_domain.portal_account_wire import (
    AccountBalanceV2,
    AccountFillV2,
    AccountIncomeV2,
    AccountReadRefusedV2,
    AccountReadReplyV2,
    AccountReadRequestV2,
    decode_account_reply,
    decode_account_request,
    encode_account_reply,
    encode_account_request,
    validate_account_response,
)
from trader_domain.venues import VenueId


@pytest.fixture
def owner(tmp_path: Path) -> Iterator[WriterThread]:
    data = tmp_path / "data"
    data.mkdir()
    clock = ManualClock(1_800_000_000_000_000_000)
    writer = WriterThread(
        core_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        yield writer
    finally:
        writer.close()


def api(owner: WriterThread) -> PortalAccountReadApi:
    return PortalAccountReadApi(
        PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    )


def test_actual_native_wallet_reply_preserves_missing_and_source_timestamp(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        balance(owner, "-12.125", asset="USD", segment=ContractVenue.KRAKEN_PF)
        clock = owner.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(NS_PER_MS)
        request = decode_account_request(encode_account_request(query()))
        reply = await api(owner).handle(1002, request, deadline_ns=deadline(owner))
        assert isinstance(reply, AccountReadReplyV2)
        assert reply.query == request
        assert reply.cut.sequence > 0
        assert len(reply.rows) == 1
        assert isinstance(reply.rows[0], AccountBalanceV2)
        row = reply.rows[0]
        assert row.venue_id is VenueId.KRAKEN
        assert row.margin_asset == "USD"
        assert row.wallet_balance == "-12.125"
        assert row.available_balance is None
        assert row.unrealized_pnl is None
        assert row.exchange_time_ms is None
        assert row.maker_fee is None
        assert row.taker_fee is None
        assert row.fee_tier is None
        assert reply.as_of_utc_ns > row.observed_utc_ns
        assert reply.missing_venues == (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX)
        assert decode_account_reply(encode_account_reply(reply)) == reply
        validate_account_response(request, reply)

    asyncio.run(scenario())


def test_actual_income_and_fill_retain_native_signed_fees_and_unknown_pnl_currency(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        income(owner, 1, 100)
        PortfolioRepository(owner).fill(
            fill(commission=Decimal("-0.125"), commission_asset="BNB", realized_pnl=Decimal("2.5"))
        )
        service = api(owner)
        income_reply = await service.handle(
            0, query("account.income", start=100, end=101), deadline_ns=deadline(owner)
        )
        assert isinstance(income_reply, AccountReadReplyV2)
        assert len(income_reply.rows) == 1
        assert isinstance(income_reply.rows[0], AccountIncomeV2)
        assert income_reply.rows[0].amount == "-0.000000000000000001"
        assert income_reply.rows[0].asset == "USDC"
        assert income_reply.rows[0].symbol is None
        fill_reply = await service.handle(
            1002, query("account.fills", start=1100, end=1101), deadline_ns=deadline(owner)
        )
        assert isinstance(fill_reply, AccountReadReplyV2)
        assert len(fill_reply.rows) == 1
        assert isinstance(fill_reply.rows[0], AccountFillV2)
        row = fill_reply.rows[0]
        assert row.commission == "-0.125"
        assert row.commission_asset == "BNB"
        assert row.realized_pnl == "2.5"
        assert row.realized_pnl_asset is None
        assert "maker" not in type(row).model_fields
        assert "taker" not in type(row).model_fields
        assert decode_account_reply(encode_account_reply(fill_reply)) == fill_reply

    asyncio.run(scenario())


@pytest.mark.parametrize("uid", [1000, 1001, 1003, -1, True])
def test_unadmitted_supplied_peer_cannot_read_even_when_store_is_closed(
    owner: WriterThread, uid: int
) -> None:
    async def scenario() -> None:
        service = api(owner)
        owner.close()
        reply = await service.handle(uid, query(), deadline_ns=deadline(owner))
        assert isinstance(reply, AccountReadRefusedV2)
        assert reply.code is PortalRefusalCode.PEER_REFUSED
        assert reply.detail == "PEER_REFUSED"

    asyncio.run(scenario())


def test_explicit_repository_audit_fault_is_closed_without_exporting_source_text(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        balance(owner, "5")
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

        async def fault(_request: AccountReadRequestV2, *, deadline_ns: int) -> AccountReadPage:
            del deadline_ns
            raise AuditIntegrityError("synthetic internal wallet source detail 500")

        monkeypatch.setattr(repository, "read", fault)
        reply = await PortalAccountReadApi(repository).handle(
            1002, query(), deadline_ns=deadline(owner)
        )
        assert isinstance(reply, AccountReadRefusedV2)
        assert reply.code is PortalRefusalCode.UNAVAILABLE
        assert reply.detail == "SOURCE_UNAVAILABLE"
        assert b"wallet" not in encode_account_reply(reply)
        assert b"500" not in encode_account_reply(reply)

    asyncio.run(scenario())


@pytest.mark.parametrize("observer_fails", [False, True])
def test_audit_fault_calls_composed_observer_once_with_closed_verb_and_keeps_errors_visible(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, observer_fails: bool
) -> None:
    async def scenario() -> None:
        repository = PortalAccountRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        observed: list[str] = []
        callback_error = LookupError("synthetic original-lifetime observer failure")

        async def fault(_request: AccountReadRequestV2, *, deadline_ns: int) -> AccountReadPage:
            del deadline_ns
            raise AuditIntegrityError("synthetic damaged financial source")

        def observer(verb: str) -> None:
            observed.append(verb)
            if observer_fails:
                raise callback_error

        monkeypatch.setattr(repository, "read", fault)
        service = PortalAccountReadApi(repository, integrity=observer)
        if observer_fails:
            with pytest.raises(
                LookupError, match="synthetic original-lifetime observer failure"
            ) as caught:
                await service.handle(1002, query(), deadline_ns=deadline(owner))
            assert caught.value is callback_error
        else:
            reply = await service.handle(1002, query(), deadline_ns=deadline(owner))
            assert isinstance(reply, AccountReadRefusedV2)
            assert reply.code is PortalRefusalCode.UNAVAILABLE
            assert reply.detail == "SOURCE_UNAVAILABLE"
        assert observed == ["account.balances"]

    asyncio.run(scenario())


def test_expired_deadline_and_absent_equity_producer_are_explicit_unavailable(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        balance(owner, "5")
        service = api(owner)
        for request, expires in (
            (query(), owner.clock.monotonic_ns()),
            (query("account.equity_series"), deadline(owner)),
        ):
            reply = await service.handle(1002, request, deadline_ns=expires)
            assert isinstance(reply, AccountReadRefusedV2)
            assert reply.code is PortalRefusalCode.UNAVAILABLE
            assert reply.detail == "SOURCE_UNAVAILABLE"

    asyncio.run(scenario())


def frame(body: object) -> bytes:
    # Deliberately malformed numeric TESTDATA must reach the actual wire decoder.
    # The production canonical serializer correctly refuses these floats itself.
    encoded = json.dumps(
        body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")
    return len(encoded).to_bytes(FRAME_HEADER_BYTES, "big") + encoded


@pytest.mark.parametrize(
    "change",
    [
        {"v": 1},
        {"v": True},
        {"actor": "HUMAN"},
        {"peer_uid": 1002},
        {"book": "PAPER"},
        {"venue_id": "ALL"},
        {"limit": 65},
        {"limit": 1.0},
        {"from_ms": 0},
        {"deadline_ns": 1},
    ],
)
def test_closed_request_codec_refuses_wrong_version_coercion_and_authority_fields(
    change: dict[str, object],
) -> None:
    with pytest.raises(WireError):
        decode_account_request(frame({**query().model_dump(mode="json"), **change}))


def test_frame_length_bound_and_canonical_encoding_use_original_core_wire() -> None:
    encoded = encode_account_request(query())
    with pytest.raises(WireError):
        decode_account_request(encoded + b"trailing")
    with pytest.raises(WireError):
        decode_account_request((MAX_FRAME_BYTES + 1).to_bytes(FRAME_HEADER_BYTES, "big"))
    noncanonical = b'{"v":2, "verb":"account.balances"}'
    with pytest.raises(WireError):
        decode_account_request(len(noncanonical).to_bytes(FRAME_HEADER_BYTES, "big") + noncanonical)


def test_reply_correlation_and_decimal_codec_reject_changed_native_amounts(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        balance(owner, "5")
        request = query()
        reply = await api(owner).handle(1002, request, deadline_ns=deadline(owner))
        assert isinstance(reply, AccountReadReplyV2)
        with pytest.raises(WireError):
            validate_account_response(query(request_id="another-request"), reply)
        for amount in (5.0, "5.0", "5e0", "NaN", "-0"):
            body = reply.model_dump(mode="json")
            body["rows"][0]["wallet_balance"] = amount
            with pytest.raises(WireError):
                decode_account_reply(frame(body))
        body = reply.model_dump(mode="json")
        body["missing_venues"] = ["BINANCE"]
        with pytest.raises(ValidationError):
            AccountReadReplyV2.model_validate_json(canonical_bytes(body), strict=True)

    asyncio.run(scenario())
