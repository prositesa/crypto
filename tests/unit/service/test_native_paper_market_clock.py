"""Actual retained PAPER owner over declared financial DATA; no fresh-GR1 claim."""

import asyncio
import copy
import gc
import json
import os
import signal
import subprocess
import sys
import weakref
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_clock import parts
from tests.unit.service.test_paper_runtime import _financial, _started
from trader.adapters.base.transport import PatternScrubber, TransportKind, create_transport
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl import paper_clock_binding
from trader.admin.ctl.clock_service import (
    BinanceNativeClockParts,
    _BinanceClockService,
    _OwnedExchangeTime,
)
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.risk.memory_store import OwnedClockController
from trader.sys.service import paper_clock
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_funding import NativePaperFunding, PaperFundingUnavailableError
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.clock_service import OwnedClockRound, OwnedRoundStop
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import InstrumentKey


def test_original_paper_market_borrows_same_clock_root_and_http_lifetime(tmp_path: Path) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            repository = await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            before = repository._digest
            try:
                assert not repository.clock_source().capture().snapshot.samples
                wiring = BinanceMarketWiring(production_market_config(), native._settings)
                async with wiring.paper_runtime(bundle) as market:
                    source = market.hub._store._source_operations._sink
                    assert type(source) is BinanceMarketSource
                    assert source._bundle is bundle
                    assert source._controller is repository.market_source()
                    assert market.clock is paper.owner.clock
                    assert market.hub._rest is bundle.metered_rest
                    assert market.hub._clock_service is bundle.service
                    assert native_paper_market_bundle_values(bundle)["_repository"] is repository
                    assert repository._capture_root().market is not None
                    assert repository._digest == before
                    assert not repository.clock_source().capture().snapshot.samples
                    assert transport.requests == 0
                assert not transport.closed
                bundle.require_current_metadata()
                assert repository._digest == before
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["copy", "unconstructed"])
def test_only_original_completed_clock_instance_can_bind_market_metadata(
    tmp_path: Path, kind: str
) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            try:
                shell = (
                    copy.copy(bundle) if kind == "copy" else object.__new__(NativePaperClockBundle)
                )
                with pytest.raises(RuntimeError, match="ORIGINAL_CONSTRUCTION_REQUIRED"):
                    native_paper_market_bundle_values(shell)
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


def test_closed_original_clock_cannot_reinitialize_its_market_lifetime(tmp_path: Path) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            try:
                bundle.close()
                with pytest.raises(RuntimeError, match="LIFETIME_CLOSED"):
                    native_paper_market_bundle_values(bundle)
                with pytest.raises(TypeError, match="ORIGINAL_CONSTRUCTION_REQUIRED"):
                    NativePaperClockBundle.__init__(bundle, parts=native, runtime=owner)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


@pytest.mark.parametrize("target", ["bundle", "service", "reader", "controller", "runtime"])
def test_actual_clock_owner_refuses_property_before_the_getter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            touched: list[str] = []

            def donated(_value: object) -> object:
                touched.append(target)
                return None

            targets: dict[str, tuple[type[Any], str, str]] = {
                "bundle": (
                    NativePaperClockBundle,
                    "require_current_metadata",
                    "PAPER_CLOCK_MARKET_CANONICAL_EXPORTS_REQUIRED",
                ),
                "service": (_BinanceClockService, "_read_time", "ORIGINAL_SERVICE_METHOD_REQUIRED"),
                "reader": (_OwnedExchangeTime, "estimate", "ORIGINAL_OWNER_METHOD_REQUIRED"),
                "controller": (OwnedClockController, "capture", "ORIGINAL_OWNER_METHOD_REQUIRED"),
                "runtime": (
                    NativePaperRuntime,
                    "require_started_repository",
                    "ORIGINAL_RUNTIME_METHOD_REQUIRED",
                ),
            }
            kind, name, error = targets[target]
            try:
                with monkeypatch.context() as local:
                    local.setattr(kind, name, property(donated))
                    with pytest.raises(RuntimeError, match=error):
                        native_paper_market_bundle_values(bundle)
                assert touched == []
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


def test_donated_clock_service_is_refused_before_its_original_property(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            touched: list[str] = []

            class Donated:
                @property
                def _original(self) -> object:
                    touched.append("service")
                    return None

            try:
                with monkeypatch.context() as local:
                    local.setattr(bundle, "_service", Donated())
                    with pytest.raises(RuntimeError, match="ORIGINAL_CONSTRUCTION_REQUIRED"):
                        native_paper_market_bundle_values(bundle)
                assert touched == []
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


def test_original_clock_declaration_cannot_be_reissued() -> None:
    with pytest.raises(RuntimeError, match="PAPER_CLOCK_MARKET_DECLARATION_REFUSED"):
        paper_clock_binding._DECLARE_NATIVE_PAPER_CLOCK()


@pytest.mark.parametrize("module_state", ["missing", "incomplete"])
def test_clock_declaration_requires_the_completed_defining_module(
    monkeypatch: pytest.MonkeyPatch, module_state: str
) -> None:
    name = paper_clock.__name__
    with monkeypatch.context() as local:
        if module_state == "missing":
            local.delitem(sys.modules, name)
            error = "PAPER_CLOCK_MARKET_COMPLETED_MODULE_REQUIRED"
        else:
            local.setitem(sys.modules, name, ModuleType(name))
            error = "PAPER_CLOCK_MARKET_DECLARATION_REFUSED"
        with pytest.raises(RuntimeError, match=error):
            paper_clock_binding._DECLARE_NATIVE_PAPER_CLOCK()
        assert not paper_clock_binding.is_native_paper_market_bundle(object())


@pytest.mark.parametrize("replacement", ["capsule", "module", "function", "registry", "code"])
def test_copied_or_replaced_clock_metadata_cannot_run_a_donated_operation(
    monkeypatch: pytest.MonkeyPatch, replacement: str
) -> None:
    original = paper_clock._NATIVE_PAPER_CLOCK_PORTS
    touched: list[str] = []

    def donated(_value: object) -> dict[str, Any]:
        touched.append(replacement)
        return {}

    with monkeypatch.context() as local:
        if replacement == "capsule":
            copied = tuple.__new__(type(original), tuple(original))
            assert copied is not original
            assert copied == original
            local.setattr(paper_clock, "_NATIVE_PAPER_CLOCK_PORTS", copied)
        elif replacement == "module":
            foreign = ModuleType(paper_clock.__name__)
            vars(foreign).update(vars(paper_clock))
            local.setitem(sys.modules, paper_clock.__name__, foreign)
        elif replacement == "function":
            local.setattr(paper_clock, "native_paper_market_bundle_values", donated)
        elif replacement == "registry":
            local.setattr(paper_clock, "_ISSUED", {})
        else:
            # This replacement has no free variables, matching the original.
            local.setattr(
                paper_clock.native_paper_market_bundle_values,
                "__code__",
                (lambda _value: {}).__code__,
            )
        with pytest.raises(RuntimeError, match="PAPER_CLOCK_MARKET_CANONICAL_EXPORTS_REQUIRED"):
            native_paper_market_bundle_values(object())
        assert touched == []
    assert paper_clock_binding._ports() is original


def test_actual_paper_clock_market_and_funding_keep_one_native_financial_owner(  # noqa: PLR0915 -- One complete original native lifecycle.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual native PAPER/HTTPX2/WS; financial seed and peer data are declared DATA."""
    with (
        _financial(tmp_path) as (paper, original_config),
        loopback_rig() as rig,
        exchange_peer.LoopbackStreams() as streams,
    ):
        exchange_peer.serve_rest(rig)
        clock = paper.owner.clock
        assert type(clock) is SystemClock
        key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
        anchor = clock.now_utc_ns() // NS_PER_MS - 60_000
        interval = exchange_peer.HOUR_MS  # Explicit synthetic peer cadence.
        rig.futures.respond(
            "/fapi/v1/fundingRate",
            [
                {"symbol": key.symbol, "fundingTime": anchor - interval, "fundingRate": "0.00030"},
                {"symbol": key.symbol, "fundingTime": anchor, "fundingRate": "-0.00025"},
            ],
        )
        original_frame = exchange_peer.synthetic_frame
        emitting_mark = [True]
        quiet_public_data = [False]

        def peer_frame(name: str, now_ms: int, counter: int) -> str | None:
            if quiet_public_data[0]:
                return None
            raw = original_frame(name, now_ms, counter)
            if raw is None or name != "!markPrice@arr@1s":
                return raw
            if not emitting_mark[0]:
                return None
            document = json.loads(raw)
            for mark in document["data"]:
                mark["T"] = anchor + interval
                mark["r"] = "0.00010000"
            return json.dumps(document)

        async def scenario() -> None:  # noqa: PLR0915 -- Keep physical owner retirement beside the actual wire.
            wiring = BinanceMarketWiring(
                production_market_config(),
                rig.settings(clock_policy=original_config.policy),
                stream_origins=streams.origins,
                allow_plaintext_loopback=True,
            )
            transport = create_transport(
                TransportKind.HTTPX2,
                wiring._read.transport_settings(allow_plaintext_loopback=True),
                clock,
                PatternScrubber(),
            )
            assert type(transport) is Httpx2Transport
            native = BinanceNativeClockParts(
                settings=wiring._read,
                transport=transport,
                clock=clock,
                budgets=default_budgets(wiring._read, clock),
            )
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            bundle: NativePaperClockBundle | None = None
            try:
                repository = await _started(owner)
                bundle = NativePaperClockBundle(parts=native, runtime=owner)
                before_digest = repository._digest
                assert not repository.clock_source().capture().snapshot.samples
                async with wiring.paper_runtime(bundle) as market:
                    source = market.hub._store._source_operations._sink
                    assert type(source) is BinanceMarketSource
                    funding = NativePaperFunding(source, (key,))
                    try:
                        assert (await bundle.service.calibrate_adapter()).usable_for_signing
                        held = repository.clock_source().capture()
                        assert len(held.snapshot.samples) == original_config.policy.sample_count
                        assert source._bundle is bundle
                        assert source._controller is repository.market_source()
                        assert market.clock is clock
                        await market.hub.start()
                        market.hub.watch((key.symbol,))
                        deadline = clock.monotonic_ns() + int(exchange_peer.JOIN_S * NS_PER_S)
                        while True:
                            try:
                                await funding.refresh(
                                    key, deadline_ns=deadline, max_age_ns=3 * NS_PER_S
                                )
                            except PaperFundingUnavailableError:
                                if clock.monotonic_ns() >= deadline:
                                    raise
                                await asyncio.sleep(0.02)
                            else:
                                break
                        emitting_mark[0] = False
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        cut = funding.capture(max_age_ns=3 * NS_PER_S)
                        (forecast,) = cut.forecasts
                        assert (
                            forecast.predicted_rate.as_tuple() == Decimal("0.00010000").as_tuple()
                        )
                        assert forecast.last_rate.as_tuple() == Decimal("-0.00025").as_tuple()
                        funding.validate(cut, max_age_ns=3 * NS_PER_S)
                        assert repository._digest == before_digest
                        assert not transport._closed
                        # Keep actual market sockets/owners live, but stop only the
                        # synthetic DATA while observing the original strict clock CAS.
                        # A lost whole predecessor is never an installed sample.
                        quiet_public_data[0] = True
                        refreshed = await _refresh_original_clock_after_quiet_peer(bundle)
                        assert refreshed.installed > 0, refreshed
                        assert bundle.exchange_time.estimate().usable_for_signing
                        assert repository._digest == before_digest
                        requests = rig.futures.requests_for("/fapi/v1/fundingRate")
                        assert len(requests) == 1
                        assert not requests[0].has_api_key_header
                    finally:
                        funding.close()
                assert not transport._closed
                bundle.require_current_metadata()
            finally:
                if bundle is not None:
                    await bundle.quiesce()
                await owner.close()
                await transport.aclose()
            assert transport._closed

        with monkeypatch.context() as local:
            local.setattr(exchange_peer, "synthetic_frame", peer_frame)
            asyncio.run(scenario())


def test_retired_original_clock_registry_does_not_keep_its_owner_alive(tmp_path: Path) -> None:
    def retired() -> weakref.ReferenceType[NativePaperClockBundle]:
        with parts(tmp_path) as (paper, native, _transport):

            async def scenario() -> weakref.ReferenceType[NativePaperClockBundle]:
                owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
                await _started(owner)
                bundle = NativePaperClockBundle(parts=native, runtime=owner)
                reference = weakref.ref(bundle)
                await bundle.quiesce()
                assert bundle.release_ready
                await owner.close()
                return reference

            return asyncio.run(scenario())

    reference = retired()
    gc.collect()
    assert reference() is None


def test_donated_empty_loan_map_cannot_issue_a_closed_clock_lifetime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            transport.hold_response = True
            job = asyncio.create_task(bundle.service.refresh_once())
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await transport.entered.wait()
                actual = bundle._loans
                origin = paper_clock._ISSUED[bundle]
                assert actual
                assert type(origin) is tuple
                with monkeypatch.context() as local:
                    local.setattr(bundle, "_loans", {})
                    with pytest.raises(RuntimeError, match="PHYSICAL_RETIREMENT_UNCONFIRMED"):
                        await bundle.quiesce()
                    assert paper_clock._ISSUED[bundle] is origin
                    assert not bundle.release_ready
                    assert not job.done()
            finally:
                # Restore the real loan map before releasing its actual HTTP.
                transport.release.set()
                await asyncio.gather(job, return_exceptions=True)
                # The first drain correctly refused the donated map. This
                # test-only original reaper now joins the SAME physical work.
                await NativePaperClockBundle._drain(bundle)
                assert bundle.release_ready
                await owner.close()

        asyncio.run(scenario())


def test_original_retained_clock_mro_refuses_before_an_inserted_property(tmp_path: Path) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            touched: list[str] = []

            class Inserted(_BinanceClockService):
                @property
                def _read_time(self) -> Any:
                    touched.append("inserted MRO property")
                    return None

            retained = type(bundle._service._original)
            original_bases = retained.__bases__
            assert original_bases == (_BinanceClockService,)
            try:
                try:
                    # __bases__ lives on type, not the class dictionary used by
                    # pytest.monkeypatch's automatic restore. Restore the actual
                    # original descriptor value before healthy access/cleanup.
                    type.__setattr__(retained, "__bases__", (Inserted,))
                    with pytest.raises(RuntimeError, match="ORIGINAL_SERVICE_METHOD_REQUIRED"):
                        native_paper_market_bundle_values(bundle)
                    assert touched == []
                finally:
                    type.__setattr__(retained, "__bases__", original_bases)
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


def test_actual_clock_instance_cannot_shadow_original_runtime_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            touched: list[str] = []

            def donated(_runtime: object) -> None:
                touched.append("instance runtime validation")

            try:
                refusal: str | None = None
                with monkeypatch.context() as local:
                    local.setitem(vars(bundle), "_check_runtime_methods", donated)
                    try:
                        native_paper_market_bundle_values(bundle)
                    except RuntimeError as error:
                        refusal = str(error)
                    assert touched == [], (touched, refusal)
                    assert refusal == "PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED"
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


@pytest.mark.parametrize(
    "export",
    [
        "native_paper_market_bundle_values",
        "is_native_paper_market_bundle",
        "native_paper_market_owned_reader",
    ],
)
def test_defining_clock_operations_cannot_be_donated_before_actual_consumer_import(
    export: str,
) -> None:
    root = Path(__file__).resolve().parents[3]
    script = r'''"""UNRUN real Linux fresh-child payload; sys.argv[1] selects one public export.

Use Root's existing bounded Popen/process-session cleanup, cwd=qualified tree.
No target imports or execution were performed during Windows preparation.
"""

import json
import sys
from pathlib import Path

project = Path.cwd()
assert (project / "src/trader/admin/ctl/paper_clock_binding.py").is_file()
assert len(sys.argv) == 2
export = sys.argv[1]
assert export in (
    "native_paper_market_bundle_values",
    "is_native_paper_market_bundle",
    "native_paper_market_owned_reader",
)
sys.path.insert(0, str(project / "src"))

import trader.admin.ctl.paper_clock_binding as binding  # noqa: E402

assert "trader.admin.ctl.market_source" not in sys.modules
assert "trader.sys.service.paper_clock" not in sys.modules
assert "trader.sys.service.paper_funding" not in sys.modules
original = getattr(binding, export)
calls = 0


def donated(_value: object) -> object:
    global calls  # noqa: PLW0603 -- Fresh-child bounded side-effect counter.
    calls += 1
    raise RuntimeError("E11_PREFIRSTIMPORT_DONATED_PUBLIC_EXPORT")


setattr(binding, export, donated)
refusal: str | None = None
cause: str | None = None
observed_type: type[BaseException] | None = None
cause_type: type[BaseException] | None = None
try:
    from trader.admin.ctl.market_source import BinanceMarketSource  # noqa: E402
    from trader.sys.service.paper_clock import NativePaperClockBundle  # noqa: E402

    shell = object.__new__(NativePaperClockBundle)
    if export == "native_paper_market_owned_reader":
        # Import this actual consumer AFTER replacing the defining public export.
        from trader.sys.service.paper_funding import (  # noqa: E402
            PaperFundingUnavailableError,
            _bundle_reader,
        )

        try:
            _bundle_reader(shell)
        except PaperFundingUnavailableError as error:
            refusal = str(error)
            observed_type = type(error)
            cause = None if error.__cause__ is None else str(error.__cause__)
            cause_type = None if error.__cause__ is None else type(error.__cause__)
    else:
        try:
            BinanceMarketSource(shell)
        except RuntimeError as error:
            refusal = str(error)
            observed_type = type(error)
finally:
    setattr(binding, export, original)

print(
    json.dumps(
        {"export": export, "donated_calls": calls, "refusal": refusal, "cause": cause},
        sort_keys=True,
    )
)
assert calls == 0, "donated public export ran before original construction refusal"
if export == "native_paper_market_owned_reader":
    assert observed_type is PaperFundingUnavailableError
    assert refusal == "PAPER_FUNDING_ORIGINAL_PUBLIC_OWNERS_REQUIRED"
    assert cause_type is RuntimeError
    assert cause == "PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED"
else:
    assert observed_type is RuntimeError
    assert refusal == "PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED"
'''
    with subprocess.Popen(
        [sys.executable, "-I", "-B", "-X", "utf8", "-c", script, export],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        start_new_session=True,
    ) as child:
        try:
            stdout, stderr = child.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000 * 10)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            stdout, stderr = child.communicate()
            pytest.fail(f"native preimport child timed out:\n{stdout}\n{stderr}")
        assert child.returncode == 0, (child.returncode, stdout, stderr)
        assert json.loads(stdout)["donated_calls"] == 0
        assert not stderr, stderr


async def _refresh_original_clock_after_quiet_peer(
    bundle: NativePaperClockBundle,
) -> OwnedClockRound:
    clock, repository = bundle._clock, bundle._repository
    measurement_deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    while True:
        observed_market = repository._capture_root().market
        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
        if repository._capture_root().market is not observed_market:
            assert clock.monotonic_ns() < measurement_deadline
            continue
        refreshed = await bundle.service.refresh_round()
        if refreshed.installed or refreshed.stop is not OwnedRoundStop.OWNER_CHANGED:
            return refreshed
        assert clock.monotonic_ns() < measurement_deadline, refreshed


def test_original_clock_port_registry_and_constructor_are_closed() -> None:
    """Actual imported metadata keeps one private issuance domain, no runtime grant."""
    namespace = vars(paper_clock_binding)
    assert "_PORTS_ISSUED" not in namespace
    assert "_make_declaration" not in namespace
    assert "_complete_clock_ports" not in namespace
    assert paper_clock_binding._canonical is paper_clock_binding._CANONICAL
    assert paper_clock_binding._canonical.__globals__ is namespace
    assert paper_clock_binding._DECLARE_NATIVE_PAPER_CLOCK.__globals__ is namespace
    assert paper_clock_binding._NativeClockPorts.__module__ == paper_clock_binding.__name__
    assert paper_clock_binding._NativeClockPorts.__qualname__ == "_NativeClockPorts"
    paper_clock_binding._PAPER_SERVICE_CLOCK_CANONICAL(
        paper_clock_binding._PAPER_SERVICE_CLOCK_BINDING
    )
    assert paper_clock_binding._ports() is paper_clock._NATIVE_PAPER_CLOCK_PORTS
    with pytest.raises(RuntimeError, match="PAPER_CLOCK_MARKET_DECLARATION_REFUSED"):
        paper_clock_binding._DECLARE_NATIVE_PAPER_CLOCK()
    assert paper_clock_binding._ports() is paper_clock._NATIVE_PAPER_CLOCK_PORTS


@pytest.mark.parametrize("donation", ["legacy_registry", "constructor"])
def test_donated_global_clock_registry_or_constructor_cannot_issue_copied_ports(
    monkeypatch: pytest.MonkeyPatch, donation: str
) -> None:
    """Borrow genuine metadata for a negative forgery; no DATA becomes a native owner."""
    original = paper_clock._NATIVE_PAPER_CLOCK_PORTS
    copied = tuple.__new__(type(original), tuple(original))
    assert copied is not original
    assert copied == original
    namespace = vars(paper_clock_binding)
    touched: list[str] = []

    def donated() -> object:
        touched.append(donation)
        return copied

    with monkeypatch.context() as local:
        if donation == "legacy_registry":
            canonical = paper_clock_binding._canonical
            cells = dict(
                zip(canonical.__code__.co_freevars, canonical.__closure__ or (), strict=True)
            )
            issued = cells["issued"].cell_contents
            assert type(issued) is list
            (witness,) = issued
            assert witness[0] is original
            forged = (copied, *witness[1:])
            local.setitem(namespace, "_PORTS_ISSUED", [forged])
            local.setattr(paper_clock, "_NATIVE_PAPER_CLOCK_PORTS", copied)
            with pytest.raises(RuntimeError, match="PAPER_CLOCK_MARKET_CANONICAL_EXPORTS_REQUIRED"):
                paper_clock_binding._ports()
        else:
            local.setitem(namespace, "_make_declaration", donated)
            local.setitem(namespace, "_complete_clock_ports", donated)
            with pytest.raises(RuntimeError, match="PAPER_CLOCK_MARKET_DECLARATION_REFUSED"):
                paper_clock_binding._DECLARE_NATIVE_PAPER_CLOCK()
            assert paper_clock_binding._ports() is original
        assert touched == []
    assert "_PORTS_ISSUED" not in namespace
    assert "_make_declaration" not in namespace
    assert "_complete_clock_ports" not in namespace
    assert paper_clock_binding._canonical is paper_clock_binding._CANONICAL
    paper_clock_binding._PAPER_SERVICE_CLOCK_CANONICAL(
        paper_clock_binding._PAPER_SERVICE_CLOCK_BINDING
    )
    assert paper_clock_binding._ports() is original
