"""E18 crosses native peer framing and the original default PAPER owner.

The abstract socket controls below isolate SO_PEERCRED only; they do not claim
the native Core1001 filesystem endpoint/DAC installation. The PAPER test uses
the genuine default owner, public TLS peers and native FULL publication graph.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast
from uuid import uuid4

from scripts.linux_uid_peer_fixture import start_sender

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.paper_brain_policy import healthy_external_brain
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.support import make_intent
from tests.unit.service import test_default_paper_bootstrap as bootstrap_cases
from tests.unit.service import test_default_paper_full_path as full_path
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service.test_paper_brain_authority import published_authorities
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.service.test_tool_sock import NoDispatch, frame
from trader.execution.settings_writes import SettingsVerdict
from trader.sys.service import tool_intake as tool_intake_module
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.server import ToolServer
from trader.sys.service.tool_intake import ToolIntake
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.tool_wire import ToolReply, decode_reply

if TYPE_CHECKING:
    from asyncio import StreamReader

    import pytest

    from trader.sys.service.tool_intake import ToolSubmission


async def reply_from(reader: StreamReader) -> bytes:
    header = await reader.readexactly(4)
    return header + await reader.readexactly(int.from_bytes(header, "big"))


def test_kernel_uid_1000_reaches_tool_live_refusal_and_other_uid_reads_no_payload() -> None:
    async def scenario() -> None:
        backend = NoDispatch()
        intake = ToolIntake(
            cast("ProductionExecutionBootstrap", backend),
            ManualClock(1),
            maximum_per_minute=10,
            report_wait_ms=1000,
        )
        service = ToolServer(FakePublicHub(), health, path=Path("/unused/tool.sock"), intake=intake)
        target = "\0si5-peer-" + uuid4().hex
        # Own isolated Linux test socket: no product parent/UID ownership is faked.
        listener = await asyncio.start_unix_server(service._accept, path=target)
        try:
            sender = await asyncio.to_thread(
                start_sender, 1001, target, frame(make_intent()), (), 0, finish_write=False
            )
            try:
                await asyncio.to_thread(sender.ready)
            finally:
                await asyncio.to_thread(sender.close)
            # A real forbidden peer offered a complete PAPER AI frame. Removing
            # SO_PEERCRED would reach NoDispatch and fail this causal oracle.
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await asyncio.gather(*tuple(service._tasks))
            assert service.active_clients == 0
            assert backend.calls == 0
            assert os.geteuid() == 1000  # Original ordinary qualifying subject.
            reader, writer = await asyncio.open_unix_connection(target)
            try:
                writer.write(frame(on_book(entry_case(), RiskBook.LIVE)[0]))
                await writer.drain()
                reply = decode_reply(await reply_from(reader))
                assert reply.execution is not None
                assert reply.execution.code == "NTC.LIVE_NOT_AUTHORIZED"
                assert reply.execution.status == "REFUSED"
                assert backend.calls == 0
            finally:
                writer.close()
                await writer.wait_closed()
        finally:
            listener.close()
            await listener.wait_closed()
            # The listener was abstract/test-owned, so it has no filesystem
            # endpoint to retire; original accepted-client cleanup is retained.
            await service.close()
            assert service.active_clients == 0

    asyncio.run(scenario())


def test_actual_default_ai_paper_intake_uses_original_risk_full_and_same_parent(  # noqa: PLR0915 -- Retain real default startup, request/duplicate and unconditional physical cleanup.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    historical_hash = "fcc269fe6cc7f17d16e385c98828952b2f5fbd53d151cd2154b7a0588597fa5c"
    observed: list[tuple[str, dict[str, object]]] = []
    original_reply_of = tool_intake_module.reply_of

    def capture_reply(request_id: str, result: ToolSubmission) -> ToolReply:
        emitted = original_reply_of(request_id, result)
        verdict, risk = result.verdict, emitted.risk
        if request_id == "tool-1" and verdict is not None and risk is not None:
            gates = verdict.gates
            observed.append(
                (
                    risk.verdict_hash,
                    {
                        "decision": verdict.decision.value,
                        "reason_codes": tuple(code.value for code in verdict.reason_codes),
                        "gate_codes": (
                            None if gates is None else tuple(code.value for code in gates.codes)
                        ),
                        "gate_notes": None if gates is None else gates.notes,
                        "inputs_hash": verdict.inputs_hash,
                        "derived_hash": verdict.derived_hash,
                    },
                )
            )
        return emitted

    def report_original_reply(reply: ToolReply) -> None:
        report: dict[str, object] = {
            "wire_binding": "NOT_BOUND",
            "b58113_binding": "NOT_BOUND",
            "raw_input_verdict": "MISSING",
        }
        if len(observed) == 1 and reply.risk is not None:
            captured_hash, fields = observed[0]
            if captured_hash == reply.risk.verdict_hash:
                report.update(fields)
                report["wire_binding"] = "BOUND"
                report["wire_verdict_hash"] = captured_hash
                if captured_hash == historical_hash:
                    report["b58113_binding"] = "BOUND"
        sys.stdout.write("TOOL_RISK_BOUND_DIAG " + json.dumps(report, sort_keys=True) + "\n")

    async def scenario() -> None:  # noqa: PLR0915 -- One same-parent native PAPER lifetime and its exact original oracles.
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            peer.serve_rest(rig)
            clock = rig.clock
            assert isinstance(clock, SystemClock)  # loopback_rig constructs this actual clock.
            async with input_cases._offloop_actual_core(tmp_path, clock) as (
                settings,
                store,
                _,
            ):
                with published_authorities(tmp_path / "brain", rig.clock) as (
                    authorities,
                    decision_id,
                ):
                    assert decision_id is not None
                    grant = authorities.for_book(RiskBook.PAPER).registered_authorities()[
                        decision_id
                    ]
                    initial = rig, streams, settings, store
                    exchange = actor_cases._declared_native_exchange(rig.futures.server_time_ms())
                    with full_path._one_listed_contract(rig):
                        async with healthy_external_brain(
                            tmp_path, settings, monkeypatch
                        ) as ai_health:
                            owner = ProductionExecutionBootstrap(settings, store)
                            owner.bind_ai_health(ai_health)
                            owner.bind_tool_authorities(authorities)
                            context = owner.runtime(rig.clock)
                            with bootstrap_cases._declared_peer_inputs(
                                owner, rig, streams, monkeypatch
                            ):
                                public = await context.__aenter__()
                                try:
                                    await public.hub.start()
                                    with full_path._startup_primary_peer(
                                        owner, initial, exchange=exchange
                                    ):
                                        runtime = await owner.start_paper()
                                        assert runtime is not None
                                        document = plain_object(
                                            on_book(entry_case(), RiskBook.PAPER)[0]
                                        )
                                        document.update(
                                            created_utc_ns=rig.clock.now_utc_ns(),
                                            origin="AI",
                                            decision_id=decision_id,
                                            authority_ref=decision_id,
                                            authority_kind="PLAN",
                                            authority_valid_until_utc_ns=grant.valid_until_utc_ns,
                                            authority_scope={
                                                "symbols": ["BTCUSDT"],
                                                "clusters": [],
                                                "families": [],
                                                "excluded_symbols": [],
                                                "sides": ["LONG"],
                                            },
                                            sizing={"basis": "RISK_FRACTION", "value": "0.001"},
                                        )
                                        intent = TradeIntent.model_validate_json(
                                            canonical_bytes(document), strict=True
                                        )
                                        deadline = (
                                            rig.clock.monotonic_ns()
                                            + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                                        )
                                        prepared = await owner.prepare_paper_settings(
                                            intent, deadline_ns=deadline
                                        )
                                        assert prepared.verdict is SettingsVerdict.READY
                                        intake = ToolIntake(
                                            owner,
                                            rig.clock,
                                            maximum_per_minute=10,
                                            report_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                                        )
                                        tool = ToolServer(
                                            public.hub,
                                            health,
                                            path=Path("/unused/tool.sock"),
                                            intake=intake,
                                        )
                                        address = "\0si5-peer-" + uuid4().hex
                                        listener = await asyncio.start_unix_server(
                                            tool._accept, path=address
                                        )

                                        async def send_request(request_frame: bytes) -> ToolReply:
                                            reader, writer = await asyncio.open_unix_connection(
                                                address
                                            )
                                            try:
                                                writer.write(request_frame)
                                                await writer.drain()
                                                return decode_reply(await reply_from(reader))
                                            finally:
                                                writer.close()
                                                await writer.wait_closed()

                                        try:
                                            with monkeypatch.context() as observation:
                                                observation.setattr(
                                                    tool_intake_module, "reply_of", capture_reply
                                                )
                                                reply = await send_request(frame(intent))
                                                again = await send_request(
                                                    frame(intent, request_id="again")
                                                )
                                        finally:
                                            listener.close()
                                            await listener.wait_closed()
                                            await tool.close()
                                        report_original_reply(reply)
                                        assert reply.error is None
                                        assert reply.risk is not None
                                        assert reply.risk.decision in {
                                            "APPROVED",
                                            "APPROVED_CLIPPED",
                                        }
                                        assert reply.execution is not None
                                        assert reply.execution.code is None
                                        assert reply.execution.intent_id == intent.intent_id
                                        assert reply.execution.status == "RECORDED"
                                        service = owner.paper_service_for_admin()
                                        assert service is not None
                                        assert service.runtime is runtime
                                        assert service.preview_inputs is not None
                                        assert service._execution is not None
                                        assert (
                                            service._execution.risk is service.preview_inputs.risk
                                        )
                                        assert again.execution is not None
                                        assert again.execution.status == "DUPLICATE"
                                finally:
                                    await context.__aexit__(None, None, None)
                            assert owner.workers_retired
                            assert owner.disposal_ready

    run_async(scenario())
