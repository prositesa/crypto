"""Native adapter bindings and one-meter Hub hooks, not ENTRY/source authority."""

import asyncio
from dataclasses import dataclass
from typing import cast

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.binance_read.scripted_session import ScriptedSessionTransport
from tests.unit.marketdata.hubrig import drive, make_hub
from trader.adapters.base.transport import Secret
from trader.adapters.base.transport.signing import RequestSigner
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings
from trader.adapters.binance.adapter import ReadCredentials, default_budgets
from trader.adapters.binance.client import ReadClient
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader_domain.clock import ClockOffsetPolicy, ManualClock, OffsetReason
from trader_domain.outcomes import ExchangeReadError

MS = 1_000_000
TIME = "/fapi/v1/time"


class BombKey:
    """A synthetic signing port which binding validation must NEVER invoke."""

    def sign(self, _payload: bytes) -> str:
        """No real credential or authentication proof is provided."""
        raise AssertionError("a native identity guard must not sign")


@dataclass
class NativeRig:
    """Complete actual bundle, actual raw HTTP transport and shared Clock."""

    clock: ManualClock
    transport: ScriptedTransport
    bundle: BinanceClockBundle


def native_rig(*, session: bool = False) -> NativeRig:
    """Create no request and no implicit time sample."""
    clock = ManualClock(1_791_619_231_000 * MS, 1000 * MS)
    transport = (
        ScriptedSessionTransport(clock, uplink_ns=10 * MS, downlink_ns=10 * MS, setup_ns=47 * MS)
        if session
        else ScriptedTransport(clock, uplink_ns=10 * MS, downlink_ns=10 * MS)
    )
    transport.respond_time()
    settings = BinanceReadSettings(
        futures_origin="https://clock-hook.example.invalid",
        clock_policy=ClockOffsetPolicy(sample_count=3),
        sync_clock_on_connect=False,
    )
    bundle = BinanceClockBundle(
        settings=settings,
        transport=transport,
        clock=clock,
        budgets=default_budgets(settings, clock),
        states=(),
        ledgers=(),
    )
    return NativeRig(clock, transport, bundle)


def test_native_handler_object_and_raw_signed_adapter_bindings_are_actual_and_stable() -> None:
    rig = native_rig()
    bundle = rig.bundle
    handler = bundle.service.clock_refused
    assert handler is bundle.service.clock_refused
    assert handler is bundle._raw_client._on_clock_refused
    assert handler is bundle._handler
    public = bundle.new_adapter(credentials=None)
    credentials = ReadCredentials(signing_key=BombKey(), api_key=Secret("SYNTHETIC-HOOK-KEY"))
    signed = bundle.new_adapter(credentials=credentials)
    assert public._client is bundle._raw_client
    assert signed._client is not public._client
    for adapter in (public, signed):
        assert adapter._settings is bundle._settings
        assert adapter._transport is rig.transport
        assert adapter._clock is rig.clock
        assert adapter._clock_service is bundle.service
        assert adapter._client._on_clock_refused is handler
        assert adapter._budgets is adapter._client.budgets
    assert bundle._raw_client._signer is None
    assert rig.transport.requests == []
    assert not rig.transport.closed
    with pytest.raises(TypeError):
        bundle.new_adapter()  # type:ignore[call-arg]


@pytest.mark.parametrize(
    "wrong", ["settings", "transport", "handler", "signer-source", "signer-class", "client-class"]
)
def test_native_adapter_refuses_one_actual_wrong_binding_before_io_or_signing(wrong: str) -> None:
    rig = native_rig()
    bundle = rig.bundle
    settings = bundle._settings
    transport = rig.transport
    handler = bundle.service.clock_refused
    signer: RequestSigner | None = None
    if wrong == "settings":
        settings = settings.model_copy()
    elif wrong == "transport":
        transport = ScriptedTransport(rig.clock)
    elif wrong == "handler":
        handler = bundle._cell.invalidate
        assert handler is not bundle.service.clock_refused
        assert handler == bundle.service.clock_refused
    elif wrong == "signer-source":
        other = native_rig()
        signer = RequestSigner(
            BombKey(),
            Secret("SYNTHETIC-HOOK-KEY"),
            other.bundle.exchange_time,
            bundle._settings.recv_window_ms,
        )
    elif wrong == "signer-class":
        signer = cast("RequestSigner", object())
    client_type = ReadClient
    if wrong == "client-class":

        class DerivedClient(ReadClient):
            """A subclass does not receive native exact-class trust."""

        client_type = DerivedClient
    client = client_type(
        settings=settings,
        transport=transport,
        budgets=bundle._budgets,
        signer=signer,
        on_clock_refused=handler,
    )
    with pytest.raises((TypeError, ValueError)):
        BinanceAdapter(
            bundle._settings,
            rig.transport,
            rig.clock,
            read_client=client,
            clock_service=bundle.service,
        )
    assert rig.transport.requests == []
    assert transport.requests == []
    assert not rig.transport.closed


def test_adapter_calibration_uses_actual_owner_and_keeps_warmup_out_of_shared_rtt() -> None:
    rig = native_rig(session=True)
    adapter = rig.bundle.new_adapter(credentials=None)
    estimate = asyncio.run(adapter.server_time_offset())
    held = rig.bundle.repository.clock_source().capture().snapshot.samples
    assert estimate == rig.bundle.service.estimate()
    assert len(held) == 3
    assert {sample.rtt_ns for sample in held} == {20 * MS}
    assert len(rig.transport.requests) == 4
    assert rig.bundle.metered_rest.samples == 0
    assert isinstance(rig.transport, ScriptedSessionTransport)
    assert [session.closed for session in rig.transport.sessions] == [True]
    assert not rig.transport.closed


def test_actual_clock_refusal_callback_invalidates_same_owner_without_mutating_raw_signer() -> None:
    rig = native_rig()
    bundle = rig.bundle
    asyncio.run(bundle.service.refresh_once())
    assert bundle.service.estimate().usable_for_signing
    # Force a real unsigned request to receive the actual clock-refusal code:
    # the handler belongs to the fixed actual raw client, not a synthetic token.
    rig.transport.on(TIME, response(fixtures.error_body(-1021), status=400))
    with pytest.raises(ExchangeReadError):
        asyncio.run(bundle.new_adapter(credentials=None).server_time_ms())
    assert bundle.repository.clock_source().capture().snapshot.invalidated
    assert bundle.service.estimate().reasons == (OffsetReason.INVALIDATED,)
    assert bundle._raw_client._signer is None


def test_hub_uses_given_actual_meter_and_its_single_window_for_scheduled_clock_reads() -> None:
    rig = make_hub(round_trip_s=0.02)
    assert rig.parts.rest is rig.owned_clock.metered
    assert rig.hub._rest is rig.parts.rest
    assert rig.hub._rtt is rig.owned_clock.metered.window
    assert rig.hub._rtt is rig.owned_clock.window

    async def main() -> None:
        report = await drive(rig.driver, rig.hub._clock_sync.measure_now(), 1)
        assert report.installed == rig.owned_clock.service.policy.sample_count
        assert rig.owned_clock.metered.samples == report.installed
        assert len(rig.rest.calls_of("time")) == report.attempted

    asyncio.run(main())


def test_native_signer_guard_accepts_only_its_actual_readonly_owner_without_signing() -> None:
    rig = native_rig()
    signer = RequestSigner(BombKey(), Secret("SYNTHETIC-HOOK-KEY"), rig.bundle.exchange_time, 5000)
    signer.require_time_source(rig.bundle.exchange_time)
    other = native_rig()
    with pytest.raises(ValueError, match="source"):
        signer.require_time_source(other.bundle.exchange_time)
    assert rig.transport.requests == other.transport.requests == []
