"""Core consumes the original hashed SafeBox ceiling view through its read pool."""

import asyncio
import threading
from pathlib import Path

import pytest

from tests.safebox.consent.support import book
from tests.safebox.gate.test_verbs import world as gate_fixture  # noqa: F401 - pytest fixture
from tests.safebox.gate.wirepeer import lease_for
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.adapters.base.sbox_verbs import SboxGateReader, StreamLink
from trader_domain.guard_wire import CeilingView, decode
from trader_safebox import wire
from trader_safebox.consent.acts import CeilingsGet
from trader_safebox.gate.relay import Relay, serve_sbox


def test_real_ceiling_view_is_received_and_link_is_retired(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    gw = request.getfixturevalue("gate_fixture")
    (tmp_path / "consent").mkdir()
    with book(tmp_path / "consent") as consent:
        peer, lease = lease_for("sbox.sock", "core")
        handler = serve_sbox(
            gw.gate.pipeline,
            Relay(),
            gw.clock,
            {"ceilings.get": CeilingsGet(consent.consent)},
        )
        thread = threading.Thread(target=handler, args=(lease,), daemon=True)
        thread.start()

        class SocketOpener:
            def __init__(self) -> None:
                self.writer: asyncio.StreamWriter | None = None

            async def open(self, *, deadline_ns: int) -> StreamLink:
                assert deadline_ns > 0
                peer.setblocking(False)  # noqa: FBT003 -- socket API takes a positional boolean
                reader, writer = await asyncio.open_connection(sock=peer)
                self.writer = writer
                return StreamLink(reader, writer)

        async def scenario() -> None:
            opener = SocketOpener()
            reader = SboxGateReader(opener, gw.clock, ceilings_opener=opener)
            deadline = gw.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            view = await reader.ceiling_view(deadline_ns=deadline)
            original = consent.consent.ceilings.current()
            assert view == decode(CeilingView, wire.encode(original))
            assert view.as_of_ns == original.as_of_ns
            assert view.sha256 == original.sha256
            assert opener.writer is not None
            assert opener.writer.is_closing()
            await opener.writer.wait_closed()
            assert reader.connections == 0

        try:
            asyncio.run(scenario())
        finally:
            peer.close()
            thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            if not lease.closed:
                lease.close()
        assert not thread.is_alive()


@pytest.mark.parametrize("mutation", ["numbers", "constants", "view", "extra"])
def test_ceiling_decoder_refuses_changed_hash_inputs_and_unrelated_view(
    tmp_path: Path, mutation: str
) -> None:
    from trader.adapters.base.sbox_verbs import (  # noqa: PLC0415 - direct codec control
        VerbRefusedError,
        _decode_ceiling_view,
    )
    from trader_domain.canonical_json import canonical_bytes  # noqa: PLC0415

    with book(tmp_path) as consent:
        payload = consent.consent.ceilings.view_document()
        if mutation == "numbers":
            numbers = payload["numbers"]
            assert isinstance(numbers, dict)
            values = numbers["values"]
            assert isinstance(values, dict)
            values["TOTAL_LOSS"] = "0.01"
        elif mutation == "constants":
            constants = payload["constants"]
            assert isinstance(constants, dict)
            constants["m_min"] = "0.5"
        elif mutation == "view":
            view = payload["view"]
            assert isinstance(view, dict)
            view["gap_budget_on"] = not view["gap_budget_on"]
        else:
            payload["unrelated"] = True
        body = canonical_bytes({"v": 1, "verb": "ceilings.get", "payload": payload})
        with pytest.raises(VerbRefusedError, match="SBOX_CEILING_VIEW_REFUSED"):
            _decode_ceiling_view(body)


def test_native_guard_consumer_also_exposes_original_ceiling_source() -> None:
    from trader.adapters.base.sbox_verbs import StreamHub  # noqa: PLC0415 - direct composition
    from trader.sys.service.guard_stream import NativeGuardFacts  # noqa: PLC0415
    from trader.sys.service.sbox_channel import NativeReadOpener  # noqa: PLC0415
    from trader_domain.clock import SystemClock  # noqa: PLC0415
    from trader_domain.risk_ports import CeilingSource  # noqa: PLC0415

    clock = SystemClock()
    opener = NativeReadOpener(clock, profile_source=None, purpose="stream.attach")
    source = NativeGuardFacts(StreamHub(opener, clock))
    assert isinstance(source, CeilingSource)
