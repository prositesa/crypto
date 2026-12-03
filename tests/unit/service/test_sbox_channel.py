"""Read-channel ordinary controls; raw peer tuples are DATA, not native UID proof."""

import asyncio
import socket
import struct
import sys
import threading
from contextlib import closing
from pathlib import Path
from threading import Event
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from trader.adapters.base import sbox_verbs
from trader.adapters.base.sbox_client import (
    ChannelProfile,
    ImagePeerPin,
    PeerMode,
)
from trader.adapters.base.sbox_verbs import (
    GateReadRequest,
    LinkFailureError,
    LinkPhase,
    SboxGateReader,
    VerbRefusedError,
)
from trader.sys.service import sbox_channel
from trader.sys.service.sbox_channel import (
    NativeImageChannelProfile,
    NativeImageRegistry,
    NativeReadOpener,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId


class ProfileData:
    """No IMAGE authority: an explicitly absent profile with an observable barrier."""

    def __init__(self, entered: asyncio.Event, release: asyncio.Event) -> None:
        self.entered, self.release, self.calls = entered, release, 0

    async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile | None:
        assert type(deadline_ns) is int
        assert deadline_ns > 0
        self.calls += 1
        self.entered.set()
        await self.release.wait()
        return None


@pytest.mark.parametrize("purpose", ["gate.write", "halt", "", "GATE.READ"])
def test_only_exact_read_or_stream_purpose_can_be_constructed(purpose: str) -> None:
    with pytest.raises(VerbRefusedError, match="SBOX_READ_PURPOSE_REFUSED"):
        NativeReadOpener(SystemClock(), profile_source=None, purpose=purpose)


def test_missing_protected_profile_opens_nothing_and_retires_owned_task() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        owner = NativeReadOpener(clock, profile_source=None, purpose="gate.read")
        with pytest.raises(VerbRefusedError, match="SBOX_IMAGE_PROFILE_UNAVAILABLE"):
            await owner.open(deadline_ns=clock.monotonic_ns() + 1_000_000_000)
        await owner.close()
        assert owner.release_ready

    asyncio.run(scenario())


def test_cancelled_profile_observer_retains_exact_open_until_real_completion() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        entered, release = asyncio.Event(), asyncio.Event()
        source = ProfileData(entered, release)
        owner = NativeReadOpener(clock, profile_source=source, purpose="gate.read")
        operation = asyncio.create_task(
            owner.open(deadline_ns=clock.monotonic_ns() + 5_000_000_000)
        )
        closing = None
        try:
            await asyncio.wait_for(entered.wait(), timeout=5)
            operation.cancel()
            with pytest.raises(asyncio.CancelledError):
                await operation
            closing = asyncio.create_task(owner.close())
            await asyncio.sleep(0)
            assert not closing.done()
            assert not bool(owner.release_ready)
            assert source.calls == 1
        finally:
            release.set()
            if closing is None:
                await owner.close()
            else:
                await closing
        assert source.calls == 1
        assert owner.release_ready

    asyncio.run(scenario())


class RawPeerData:
    """An isolated bytes parser port, never an actual socket or peer admission."""

    def __init__(self, raw: bytes) -> None:
        self.raw = raw

    def getsockopt(self, level: int, option: int, size: int) -> bytes:
        assert level == socket.SOL_SOCKET
        assert option == socket.SO_PEERCRED
        assert size == 12
        return self.raw


class WriterData:
    def __init__(self, raw: bytes) -> None:
        self.peer = RawPeerData(raw)

    def get_extra_info(self, name: str) -> RawPeerData:
        assert name == "socket"
        return self.peer


@pytest.mark.parametrize("pid", [0, 120])
def test_peer_tuple_parser_does_not_invent_positive_cross_container_pid(pid: int) -> None:
    writer = WriterData(struct.pack("=iII", pid, 1010, 1010))
    sbox_channel._peer(cast("asyncio.StreamWriter", writer), ImagePeerPin(PeerMode.UID, 1010))


@pytest.mark.parametrize("uid", [0, 1000, 1001, 1120])
def test_peer_tuple_parser_refuses_foreign_uid_even_with_positive_pid(uid: int) -> None:
    writer = WriterData(struct.pack("=iII", 120, uid, uid))
    with pytest.raises(VerbRefusedError, match="SBOX_PEER_REFUSED"):
        sbox_channel._peer(cast("asyncio.StreamWriter", writer), ImagePeerPin(PeerMode.UID, 1010))


def test_peer_tuple_parser_refuses_malformed_native_bytes() -> None:
    writer = WriterData(b"short")
    with pytest.raises(VerbRefusedError, match="SBOX_PEER_UNOBSERVED"):
        sbox_channel._peer(cast("asyncio.StreamWriter", writer), ImagePeerPin(PeerMode.UID, 1010))


def test_actual_keyless_reader_classifies_missing_profile_before_sending() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        opener = NativeReadOpener(clock, profile_source=None, purpose="gate.read")
        reader = SboxGateReader(opener, clock)
        request = GateReadRequest("read1", VenueId.BINANCE, "BINANCE_USDM", "BX-ACC-01", {})
        try:
            with pytest.raises(LinkFailureError) as failure:
                await reader.read(request, deadline_ns=clock.monotonic_ns() + 1_000_000_000)
            assert failure.value.phase is LinkPhase.CONNECT
            assert reader.connections == 0
        finally:
            await opener.close()
        assert opener.release_ready

    asyncio.run(scenario())


@pytest.mark.parametrize("mutation", ["bool", "extra", "uid", "write", "newline", "missing"])
def test_policy_parser_requires_exact_eight_field_native_publication_bytes(mutation: str) -> None:
    body = sbox_channel._policy_body()
    assert sbox_channel._policy_bytes(canonical_bytes(body) + b"\n")
    if mutation == "bool":
        body["peer_uid"] = True
    elif mutation == "extra":
        body["ready"] = True
    elif mutation == "uid":
        body["peer_uid"] = 0
    elif mutation == "write":
        body["purposes"] = ["gate.write"]
    elif mutation == "missing":
        del body["frame_deadline_ms"]
    raw = canonical_bytes(body) + (b"" if mutation == "newline" else b"\n")
    assert not sbox_channel._policy_bytes(raw)
    assert "ready" not in sbox_channel._policy_body()


def test_session_scope_requires_new_publication_and_preserves_prior_capabilities() -> None:
    from deploy.router import supervisor_image  # noqa: PLC0415 -- The original Root publisher.

    current = sbox_channel._SESSION_MAIL_POLICY
    previous = sbox_channel._EXTENDED_POLICY
    assert current == supervisor_image._CHANNEL_BYTES
    assert previous == supervisor_image._EXTENDED_CHANNEL_BYTES
    assert sbox_channel._SESSION_POLICY == supervisor_image._SESSION_CHANNEL_BYTES
    assert sbox_channel._policy_bytes(sbox_channel._SESSION_POLICY, purpose="stream.session")
    assert not sbox_channel._policy_bytes(sbox_channel._SESSION_POLICY, purpose="mail.send")
    assert sbox_channel._policy_bytes(current, purpose="mail.send")
    assert sbox_channel._policy_bytes(current, purpose="stream.session")
    for old in (previous, sbox_channel._STATUS_POLICY, sbox_channel._LEGACY_POLICY):
        assert sbox_channel._policy_bytes(old, purpose="stream.attach")
        assert not sbox_channel._policy_bytes(old, purpose="stream.session")
    for retained in ("charter.get", "guard.facts", "guard.leverage_bound", "ceilings.get"):
        assert sbox_channel._policy_bytes(previous, purpose=retained)
        assert sbox_channel._policy_bytes(current, purpose=retained)


def test_native_profile_exposes_session_scope_for_v4_and_session_mail_v5(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        metadata = NativeImageChannelProfile(settings_at(tmp_path), clock)
        try:
            for raw, guard, session in (
                (sbox_channel._LEGACY_POLICY, False, False),
                (sbox_channel._STATUS_POLICY, False, False),
                (sbox_channel._EXTENDED_POLICY, True, False),
                (sbox_channel._SESSION_POLICY, True, True),
                (sbox_channel._MAIL_POLICY, True, False),
                (sbox_channel._SESSION_MAIL_POLICY, True, True),
            ):
                monkeypatch.setattr(sbox_channel, "_fixed_policy_read", lambda raw=raw: raw)
                profile, actual_guard, actual_session = await metadata._profile_and_capabilities(
                    deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    purpose="stream.attach",
                )
                assert profile is not None
                assert actual_guard is guard
                assert actual_session is session
        finally:
            await metadata.close()
        assert metadata.release_ready

    asyncio.run(scenario())


def test_legacy_native_policy_preserves_read_without_authorizing_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = SystemClock()
    raw = canonical_bytes(sbox_channel._policy_body(write_status=False)) + b"\n"
    monkeypatch.setattr(sbox_channel, "_fixed_policy_read", lambda: raw)
    metadata = NativeImageChannelProfile(settings_at(tmp_path), clock)
    opener = NativeReadOpener(clock, profile_source=metadata, purpose="write.status")

    async def read_profiles() -> None:
        try:
            deadline = clock.monotonic_ns() + 5_000_000_000
            assert await metadata.channel_profile(deadline_ns=deadline) is not None
            with pytest.raises(VerbRefusedError, match="SBOX_IMAGE_PROFILE_UNAVAILABLE"):
                await opener.open(deadline_ns=deadline)
            assert not opener._links
            assert not opener._opening
            current = canonical_bytes(sbox_channel._policy_body()) + b"\n"
            monkeypatch.setattr(sbox_channel, "_fixed_policy_read", lambda: current)
            assert await metadata.channel_profile(deadline_ns=deadline, require_write_status=True)
        finally:
            await opener.close()
            await metadata.close()
        assert opener.release_ready
        assert metadata.release_ready

    asyncio.run(read_profiles())


@pytest.mark.parametrize(
    ("mutation", "value"),
    [
        ("client_id", "different"),
        ("status", True),
        ("status", 99),
        ("kind", "UNKNOWN"),
        ("kind", "NEVER_SENT"),
        ("kind", "NEW"),
        ("body", {"orderId": 77}),
        ("extra", False),
    ],
)
def test_write_status_refuses_foreign_or_malformed_receipt(mutation: str, value: object) -> None:
    client_id = "entL01" + "0" * 26
    payload: dict[str, object] = {
        "client_id": client_id,
        "status": 200,
        "body": "{}",
        "kind": "SENT",
    }
    payload[mutation] = value
    raw = canonical_bytes({"payload": payload, "v": 1, "verb": "write.status"})
    with pytest.raises(VerbRefusedError, match="SBOX_WRITE_STATUS_ANSWER_REFUSED"):
        sbox_verbs._decode_write_status(raw, client_id)


@pytest.mark.parametrize(
    ("cid", "boot"),
    [("foreign", "11111111-2222-4333-8444-555555555555"), ("entL01" + "0" * 26, "wrong-boot")],
)
def test_write_status_rejects_invalid_identity_before_opening(cid: str, boot: str) -> None:
    with pytest.raises(VerbRefusedError, match="SBOX_WRITE_STATUS_REQUEST_REFUSED"):
        sbox_verbs._write_status_body(cid, boot)


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION, RiskBook.BACKTEST])
def test_scoped_status_refuses_non_live_book_before_open(book: RiskBook) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        opener = NativeReadOpener(clock, profile_source=None, purpose="gate.read")
        reader = SboxGateReader(opener, clock, status_opener=opener)
        scope = VenueScope(book=book, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
        key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
        try:
            with pytest.raises(VerbRefusedError, match="SBOX_SCOPED_WRITE_STATUS_REQUEST_REFUSED"):
                await reader.write_status_scoped(
                    scope,
                    key,
                    "entL01" + "0" * 26,
                    "00000000-0000-0000-0000-000000000001",
                    deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            assert reader.connections == 0
            assert not opener._opening
        finally:
            await opener.close()

    asyncio.run(scenario())


def test_scoped_status_codec_refuses_foreign_or_incomplete_scope() -> None:
    client_id = "entL01" + "0" * 26
    payload: dict[str, object] = {
        "client_id": client_id,
        "status": 200,
        "body": "{}",
        "kind": "SENT",
        "venue": "BINANCE",
        "segment": "USD_M",
        "symbol": "ETHUSDT",
    }
    raw = canonical_bytes({"payload": payload, "v": 1, "verb": "write.status"})
    receipt = sbox_verbs._decode_scoped_write_status(raw, client_id, "BINANCE", "USD_M", "ETHUSDT")
    assert receipt.kind is sbox_verbs.WriteStatusKind.SENT
    for mutation in (
        {"venue": "BYBIT"},
        {"segment": "COIN_M"},
        {"symbol": "BTCUSDT"},
        {"client_id": "other"},
        {"extra": True},
    ):
        wrong = canonical_bytes(
            {"payload": {**payload, **mutation}, "v": 1, "verb": "write.status"}
        )
        with pytest.raises(VerbRefusedError):
            sbox_verbs._decode_scoped_write_status(wrong, client_id, "BINANCE", "USD_M", "ETHUSDT")
    missing = canonical_bytes(
        {
            "payload": {k: v for k, v in payload.items() if k != "symbol"},
            "v": 1,
            "verb": "write.status",
        }
    )
    with pytest.raises(VerbRefusedError):
        sbox_verbs._decode_scoped_write_status(missing, client_id, "BINANCE", "USD_M", "ETHUSDT")


@pytest.mark.skipif(sys.platform != "linux", reason="Linux SO_PEERCRED prerequisite")
@pytest.mark.parametrize(
    ("known", "same_boot", "expected"),
    [(True, False, "SENT"), (False, False, "UNKNOWN"), (False, True, "NEVER_SENT")],
)
def test_write_status_reads_original_reopened_journal_over_gate(
    tmp_path: Path, expected: str, *, known: bool, same_boot: bool
) -> None:
    from tests.safebox.gate.fakes import BOOT_A, BOOT_B, FakeClock, make_gate, own_id  # noqa: PLC0415 -- Linux gate integration fixture.
    from tests.unit.adapters.binance.test_user_stream import PairOpener, _lease  # noqa: PLC0415 -- Linux gate integration fixture.
    from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState  # noqa: PLC0415 -- Linux gate integration fixture.
    from trader_safebox.gate.relay import Relay, serve_sbox  # noqa: PLC0415 -- Linux gate integration fixture.
    from trader_safebox.gate.verbs import WriteStatus  # noqa: PLC0415 -- Linux gate integration fixture.

    clock = FakeClock()
    directory = tmp_path / "journal"
    gate = make_gate(directory, clock=clock)
    original = own_id("ent")
    raw = '{"orderId":77, "clientOrderId":"' + original + '"}'
    key = WriteKey("BINANCE", "USD_M", "BTCUSDT", original)
    try:
        gate.journal.record(key, "place", WriteState.INTENT, action=WriteAction.PLACE)
        gate.journal.record(
            key, "place", WriteState.SENT, action=WriteAction.PLACE, status=200, body=raw
        )
        gate.journal.record(key, "cancel", WriteState.INTENT, action=WriteAction.CANCEL)
        gate.journal.record(
            key, "cancel", WriteState.SENT, action=WriteAction.CANCEL, status=400, body="{}"
        )
    finally:
        gate.journal.close()
    cid = original if known else own_id("ent", 2)
    with closing(Journal(directory, boot_id=BOOT_B, clock=clock)) as restored:
        handler = serve_sbox(gate.pipeline, Relay(), clock, {"write.status": WriteStatus(restored)})
        sbox_end, core_end = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        with sbox_end, core_end:
            thread = threading.Thread(target=handler, args=(_lease(sbox_end),), daemon=True)
            thread.start()
            run_clock = SystemClock()
            reader = SboxGateReader(
                NativeReadOpener(run_clock, profile_source=None, purpose="gate.read"),
                run_clock,
                status_opener=PairOpener(core_end),
            )
            try:
                receipt = asyncio.run(
                    reader.write_status(
                        cid,
                        BOOT_B if same_boot else BOOT_A,
                        deadline_ns=(
                            run_clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                        ),
                    )
                )
                assert receipt.client_id == cid
                assert receipt.kind.value == expected
                assert (receipt.status, receipt.body) == ((200, raw) if known else (None, None))
                assert reader.connections == 0
            finally:
                core_end.close()
                thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert not thread.is_alive()


def test_profile_native_worker_is_retained_after_bounded_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real worker/timer ownership; callback bytes are DATA, not Root file custody."""
    settings = settings_at(tmp_path)
    clock = SystemClock()
    entered, release = Event(), Event()
    calls = 0

    def data_read() -> bytes:
        nonlocal calls
        calls += 1
        entered.set()
        release.wait()
        return canonical_bytes(sbox_channel._policy_body()) + b"\n"

    monkeypatch.setattr(sbox_channel, "_fixed_policy_read", data_read)

    async def scenario() -> None:
        owner = NativeImageChannelProfile(settings, clock)
        closing = None
        try:
            operation = asyncio.create_task(
                owner.channel_profile(deadline_ns=clock.monotonic_ns() + 100_000_000)
            )
            assert await asyncio.to_thread(entered.wait, 5)
            with pytest.raises(TimeoutError):
                await operation
            assert calls == 1
            assert (
                await owner.channel_profile(deadline_ns=clock.monotonic_ns() + 1_000_000_000)
                is None
            )
            assert calls == 1
            closing = asyncio.create_task(owner.close())
            await asyncio.sleep(0)
            assert not closing.done()
            assert not bool(owner.release_ready)
        finally:
            release.set()
            if closing is None:
                await owner.close()
            else:
                await closing
        assert owner.release_ready
        assert calls == 1

    asyncio.run(scenario())


def test_completed_late_policy_data_is_not_reused_for_a_fresh_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_at(tmp_path)
    clock = SystemClock()
    entered, release, finished = Event(), Event(), Event()
    calls = 0

    def data_read() -> bytes:
        nonlocal calls
        calls += 1
        if calls == 1:
            entered.set()
            release.wait()
            finished.set()
            return canonical_bytes(sbox_channel._policy_body()) + b"\n"
        return b"UNQUALIFIED DATA"

    monkeypatch.setattr(sbox_channel, "_fixed_policy_read", data_read)

    async def scenario() -> None:
        owner = NativeImageChannelProfile(settings, clock)
        try:
            operation = asyncio.create_task(
                owner.channel_profile(deadline_ns=clock.monotonic_ns() + 100_000_000)
            )
            assert await asyncio.to_thread(entered.wait, 5)
            with pytest.raises(TimeoutError):
                await operation
            release.set()
            assert await asyncio.to_thread(finished.wait, 5)
            assert owner._job is not None
            assert owner._job._bridge is not None
            completed = asyncio.Event()
            owner._job._bridge.add_done_callback(lambda _future: completed.set())
            await asyncio.wait_for(completed.wait(), timeout=5)
            assert (
                await owner.channel_profile(deadline_ns=clock.monotonic_ns() + 1_000_000_000)
                is None
            )
            assert calls == 2
        finally:
            release.set()
            await owner.close()
        assert owner.release_ready

    asyncio.run(scenario())


# All hashes and callback publications below are declared public DATA. They are
# not installed IMAGE receipts, native Root custody, active slot or write approval.
def _registry_document_data() -> dict[str, object]:
    return {
        "format": "trader.sbox-registry-metadata.v1",
        "registries": [
            {
                "venue": venue.value,
                "source_sha256": str(index) * 64,
                "rows": [
                    {
                        "endpoint_id": row.endpoint_id,
                        "segment": row.segment.value,
                        "operation": row.operation.value,
                        "method": row.method,
                        "path": row.path,
                        "algo_params_verified": row.algo_params_verified,
                    }
                    for row in rows
                ],
            }
            for index, (venue, rows) in enumerate(sbox_channel._REGISTRY_TABLES, 1)
        ],
    }


def test_registry_codec_retains_full_original_rows_and_legitimate_shared_endpoint_aliases() -> None:
    data = canonical_bytes(_registry_document_data()) + b"\n"
    records = sbox_channel._registry_bytes(data)
    assert records is not None
    assert tuple((record.venue, record.rows) for record in records) == sbox_channel._REGISTRY_TABLES
    bybit = next(record for record in records if record.venue is VenueId.BYBIT)
    shared = tuple(
        row
        for row in bybit.rows
        if sum(old.endpoint_id == row.endpoint_id for old in bybit.rows) > 1
    )
    assert shared
    assert len(set(shared)) == len(shared)
    assert any(
        a.endpoint_id == b.endpoint_id and a.operation is not b.operation
        for a in shared
        for b in shared
    )
    assert sbox_channel._registry_bytes(data[:-1]) is None
    assert sbox_channel._registry_bytes(data + b"\n") is None


@pytest.mark.parametrize(
    "mutation",
    [
        "extra",
        "missing",
        "proof-int",
        "hash-bool",
        "duplicate",
        "conflict",
        "row-order",
        "venue-order",
        "unknown-venue",
    ],
)
def test_registry_codec_rejects_malformed_foreign_or_conflicting_metadata(mutation: str) -> None:
    document = _registry_document_data()
    records = cast("list[dict[str, object]]", document["registries"])
    rows = cast("list[dict[str, object]]", records[0]["rows"])
    if mutation == "extra":
        document["approved"] = True
    elif mutation == "missing":
        del rows[0]["operation"]
    elif mutation == "proof-int":
        rows[0]["algo_params_verified"] = 1
    elif mutation == "hash-bool":
        records[0]["source_sha256"] = True
    elif mutation == "duplicate":
        rows.append(dict(rows[0]))
    elif mutation == "conflict":
        rows.append(dict(rows[0], path="/foreign", operation=rows[1]["operation"]))
    elif mutation == "row-order":
        rows.reverse()
    elif mutation == "venue-order":
        records.reverse()
    else:
        records[0]["venue"] = "FOREIGN"
    assert sbox_channel._registry_bytes(canonical_bytes(document) + b"\n") is None


def test_actual_registry_owner_fresh_reads_pin_once_and_never_adopts_newer_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = SystemClock()
    document = _registry_document_data()
    publication = [canonical_bytes(document) + b"\n"]
    calls: list[None] = []

    def read_data() -> bytes:
        calls.append(None)
        return publication[0]

    monkeypatch.setattr(sbox_channel, "_fixed_registry_read", read_data)
    owner = NativeImageRegistry(settings_at(tmp_path), clock, venue=VenueId.BYBIT)

    async def scenario() -> None:
        try:
            binding = await owner.load(deadline_ns=clock.monotonic_ns() + 5_000_000_000)
            assert binding is not None
            assert binding.source is owner
            original = next(
                rows for venue, rows in sbox_channel._REGISTRY_TABLES if venue is VenueId.BYBIT
            )
            selected = original[0]
            row = await owner.row(
                selected.endpoint_id, deadline_ns=clock.monotonic_ns() + 5_000_000_000
            )
            assert row is not None
            assert row.row == next(
                item for item in original if item.endpoint_id == selected.endpoint_id
            )
            assert row.registry_sha256 == binding.pin
            assert len(calls) == 2
            records = cast("list[dict[str, object]]", document["registries"])
            records[1]["source_sha256"] = "a" * 64
            publication[0] = canonical_bytes(document) + b"\n"
            assert (
                await owner.row(
                    selected.endpoint_id, deadline_ns=clock.monotonic_ns() + 5_000_000_000
                )
                is None
            )
            assert await owner.load(deadline_ns=clock.monotonic_ns() + 5_000_000_000) is None
            assert not bool(owner.release_ready)
        finally:
            await owner.close()
        assert bool(owner.release_ready)
        assert (
            await owner.row(selected.endpoint_id, deadline_ns=clock.monotonic_ns() + 5_000_000_000)
            is None
        )

    asyncio.run(scenario())


def test_registry_cancelled_observer_keeps_exact_native_worker_until_close_reaps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = SystemClock()
    entered, release = Event(), Event()
    data = canonical_bytes(_registry_document_data()) + b"\n"

    def read_data() -> bytes:
        entered.set()
        release.wait()
        return data

    monkeypatch.setattr(sbox_channel, "_fixed_registry_read", read_data)
    owner = NativeImageRegistry(settings_at(tmp_path), clock, venue=VenueId.BINANCE)

    async def scenario() -> None:
        observation = asyncio.create_task(
            owner.load(deadline_ns=clock.monotonic_ns() + 5_000_000_000)
        )
        retirement = None
        try:
            assert await asyncio.to_thread(entered.wait, 5)
            observation.cancel()
            with pytest.raises(asyncio.CancelledError):
                await observation
            assert owner._job is not None
            assert owner._job.pending
            assert owner._job.uncollected
            assert owner._pin is None
            retirement = asyncio.create_task(owner.close())
            await asyncio.sleep(0)
            assert not retirement.done()
            assert not bool(owner.release_ready)
        finally:
            release.set()
            if retirement is None:
                await owner.close()
            else:
                await retirement
        assert bool(owner.release_ready)
        assert owner._pin is None
        assert await owner.load(deadline_ns=clock.monotonic_ns() + 5_000_000_000) is None

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "mutation", ["proof-zero", "proof-promoted", "hash-upper", "row-extra", "row-id-type"]
)
def test_registry_codec_does_not_coerce_proof_hash_or_row_fields(mutation: str) -> None:
    document = _registry_document_data()
    records = cast("list[dict[str, object]]", document["registries"])
    rows = cast("list[dict[str, object]]", records[0]["rows"])
    if mutation == "proof-zero":
        rows[0]["algo_params_verified"] = 0
    elif mutation == "proof-promoted":
        rows[0]["algo_params_verified"] = True
    elif mutation == "hash-upper":
        records[0]["source_sha256"] = "A" * 64
    elif mutation == "row-extra":
        rows[0]["approved"] = True
    else:
        rows[0]["endpoint_id"] = True
    assert sbox_channel._registry_bytes(canonical_bytes(document) + b"\n") is None


def test_charter_digest_uses_existing_read_pool_and_closes_owned_link() -> None:
    class Link:
        def __init__(self) -> None:
            self.sent = b""
            self.closed = False

        async def send(self, body: bytes) -> None:
            self.sent = body

        async def receive(self) -> bytes:
            return canonical_bytes(
                {
                    "v": 1,
                    "verb": "charter.get",
                    "payload": {
                        "type": "charter.digest",
                        "format": 1,
                        "revision": 2,
                        "core_sha256": "a" * 64,
                    },
                }
            )

        async def close(self) -> None:
            self.closed = True

    class Opener:
        def __init__(self) -> None:
            self.link = Link()

        async def open(self, *, deadline_ns: int) -> Link:
            assert deadline_ns > 0
            return self.link

    async def scenario() -> None:
        clock = SystemClock()
        source = Opener()
        reader = SboxGateReader(source, clock, charter_opener=source)
        result = await reader.charter_digest(
            deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        )
        assert result.revision == 2
        assert result.sha256 == "a" * 64
        assert source.link.sent == canonical_bytes({"v": 1, "verb": "charter.get", "payload": {}})
        assert source.link.closed
        assert reader.connections == 0

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "charter.digest", "format": 1, "revision": True, "core_sha256": "a" * 64},
        {"type": "charter.digest", "format": 1, "revision": 1, "core_sha256": "A" * 64},
        {
            "type": "charter.digest",
            "format": 1,
            "revision": 1,
            "core_sha256": "a" * 64,
            "text": "refuse",
        },
        {"refused": "CHARTER_UNAVAILABLE"},
    ],
)
def test_charter_digest_rejects_malformed_or_held(payload: dict[str, object]) -> None:
    body = canonical_bytes({"v": 1, "verb": "charter.get", "payload": payload})
    with pytest.raises(VerbRefusedError):
        sbox_verbs._decode_charter_digest(body)
