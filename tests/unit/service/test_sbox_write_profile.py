"""Shared native worker/lifetime controls; callback policy bytes are explicit DATA.

These tests prove no Root file custody, authenticated peer, passed phase, slot or
write permission. Original SignedVenueClient must still refuse without its lock.
"""

import asyncio
from dataclasses import replace
from pathlib import Path
from threading import Event
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.service.test_app import settings_at
from tests.unit.transport.test_sbox_client import _request
from trader.adapters.base.sbox_client import (
    ChannelLimits,
    ChannelProfile,
    ClientRefusedError,
    ImagePeerPin,
    PeerMode,
    SignedVenueClient,
)
from trader.adapters.base.sbox_verbs import VerbRefusedError
from trader.config import Settings, build_settings
from trader.config.keys import EXEC_GATE_READ_TIMEOUT_MS, EXEC_GATE_WRITE_TIMEOUT_MS
from trader.sys.service import sbox_channel
from trader.sys.service.sbox_channel import (
    NativeGateWriteProfile,
    NativeImageChannelProfile,
    NativeReadOpener,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock, SystemClock

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def configured(tmp_path: Path) -> Settings:
    return build_settings(
        settings_at(tmp_path).bootstrap,
        (
            row(EXEC_GATE_READ_TIMEOUT_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
            row(EXEC_GATE_WRITE_TIMEOUT_MS, "3700"),
        ),
    )


@pytest.mark.parametrize("foreign", ["settings", "clock", "metadata"])
def test_only_the_same_actual_metadata_settings_and_clock_are_borrowed(
    tmp_path: Path, foreign: str
) -> None:
    settings, clock = configured(tmp_path), SystemClock()
    metadata = NativeImageChannelProfile(settings, clock)
    supplied = cast("NativeImageChannelProfile", object()) if foreign == "metadata" else metadata
    with pytest.raises(TypeError, match="SBOX_WRITE_PROFILE_OWNER_REQUIRED"):
        NativeGateWriteProfile(
            replace(settings) if foreign == "settings" else settings,
            SystemClock() if foreign == "clock" else clock,
            metadata=supplied,
        )
    assert metadata._job is None


def test_write_budget_uses_same_original_worker_and_keeps_read_policy_exact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, clock = configured(tmp_path), SystemClock()
    raw = canonical_bytes(sbox_channel._policy_body()) + b"\n"
    calls: list[None] = []

    def policy_data() -> bytes:
        calls.append(None)
        return raw

    monkeypatch.setattr(sbox_channel, "_fixed_policy_read", policy_data)
    metadata = NativeImageChannelProfile(settings, clock)
    view = NativeGateWriteProfile(settings, clock, metadata=metadata)

    async def case() -> None:
        try:
            result = await view.channel_profile(deadline_ns=clock.monotonic_ns() + 5_000_000_000)
            assert result == ChannelProfile(
                ImagePeerPin(PeerMode.UID, 1010), ChannelLimits(3700, 1000, 65536)
            )
            original_job = metadata._job
            assert original_job is not None
            original = await metadata.channel_profile(
                deadline_ns=clock.monotonic_ns() + 5_000_000_000
            )
            assert original == ChannelProfile(
                ImagePeerPin(PeerMode.UID, 1010),
                ChannelLimits(FUNCTIONAL_JOURNAL_WAIT_MS, 1000, 65536),
            )
            assert metadata._job is original_job
            assert calls == [None, None]
            assert raw == canonical_bytes(sbox_channel._policy_body()) + b"\n"
            assert sbox_channel._policy_body()["purposes"] == [
                "gate.read",
                "stream.attach",
                "write.status",
            ]
            with pytest.raises(VerbRefusedError, match="SBOX_READ_PURPOSE_REFUSED"):
                NativeReadOpener(clock, profile_source=view, purpose="gate.write")
        finally:
            await metadata.close()
        assert metadata.release_ready
        assert await view.channel_profile(deadline_ns=clock.monotonic_ns() + 5_000_000_000) is None

    asyncio.run(case())


@pytest.mark.parametrize("raw", [None, b"", b"UNQUALIFIED", b'{"ready":true}\n'])
def test_absent_or_foreign_metadata_never_becomes_a_write_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raw: bytes | None
) -> None:
    monkeypatch.setattr(sbox_channel, "_fixed_policy_read", lambda: raw)
    settings, clock = configured(tmp_path), SystemClock()
    metadata = NativeImageChannelProfile(settings, clock)
    view = NativeGateWriteProfile(settings, clock, metadata=metadata)

    async def case() -> None:
        try:
            assert (
                await view.channel_profile(deadline_ns=clock.monotonic_ns() + 5_000_000_000) is None
            )
        finally:
            await metadata.close()
        assert metadata.release_ready

    asyncio.run(case())


@pytest.mark.parametrize("bad", [True, 0, -1, "1"])
def test_malformed_deadline_allocates_no_native_worker(tmp_path: Path, bad: object) -> None:
    settings, clock = configured(tmp_path), SystemClock()
    metadata = NativeImageChannelProfile(settings, clock)
    view = NativeGateWriteProfile(settings, clock, metadata=metadata)
    with pytest.raises(VerbRefusedError, match="SBOX_WRITE_PROFILE_DEADLINE_REFUSED"):
        asyncio.run(view.channel_profile(deadline_ns=cast("int", bad)))
    assert metadata._job is None


def test_expired_send_cutoff_allocates_nothing(tmp_path: Path) -> None:
    settings, clock = configured(tmp_path), SystemClock()
    metadata = NativeImageChannelProfile(settings, clock)
    view = NativeGateWriteProfile(settings, clock, metadata=metadata)
    assert asyncio.run(view.channel_profile(deadline_ns=1)) is None
    assert metadata._job is None


def test_cancelled_write_metadata_observer_reuses_original_worker_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, clock = configured(tmp_path), SystemClock()
    entered, release = Event(), Event()
    calls: list[None] = []

    def policy_data() -> bytes:
        calls.append(None)
        entered.set()
        assert release.wait(WAIT_S)
        return canonical_bytes(sbox_channel._policy_body()) + b"\n"

    monkeypatch.setattr(sbox_channel, "_fixed_policy_read", policy_data)
    metadata = NativeImageChannelProfile(settings, clock)
    view = NativeGateWriteProfile(settings, clock, metadata=metadata)

    async def case() -> None:
        task = asyncio.create_task(
            view.channel_profile(deadline_ns=clock.monotonic_ns() + 3_000_000_000)
        )
        closing = None
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_S)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert metadata._job is not None
            assert metadata._job.pending
            assert metadata._job.uncollected
            assert (
                await metadata.channel_profile(deadline_ns=clock.monotonic_ns() + 3_000_000_000)
                is None
            )
            assert calls == [None]
            closing = asyncio.create_task(metadata.close())
            await asyncio.sleep(0)
            assert not closing.done()
            assert not bool(metadata.release_ready)
            assert (
                await view.channel_profile(deadline_ns=clock.monotonic_ns() + 3_000_000_000) is None
            )
        finally:
            release.set()
            if closing is not None:
                await closing
            else:
                await metadata.close()
        assert metadata.release_ready
        assert calls == [None]

    asyncio.run(case())


@pytest.mark.parametrize("changed", ["settings", "clock", "expired"])
def test_owner_change_or_expiry_during_native_observation_closes_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    settings, clock = configured(tmp_path), ManualClock(0)
    entered, release = Event(), Event()

    def policy_data() -> bytes:
        entered.set()
        assert release.wait(WAIT_S)
        return canonical_bytes(sbox_channel._policy_body()) + b"\n"

    monkeypatch.setattr(sbox_channel, "_fixed_policy_read", policy_data)
    metadata = NativeImageChannelProfile(settings, clock)
    view = NativeGateWriteProfile(settings, clock, metadata=metadata)

    async def case() -> None:
        task = asyncio.create_task(view.channel_profile(deadline_ns=2_000_000_000))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_S)
            if changed == "settings":
                metadata._settings = replace(settings)
            elif changed == "clock":
                metadata._clock = SystemClock()
            else:
                clock._monotonic_ns = 2_000_000_000
            release.set()
            try:
                assert await task is None
            except TimeoutError:
                assert changed == "expired"
        finally:
            release.set()
            await metadata.close()
        assert metadata.release_ready

    asyncio.run(case())


def test_original_signed_client_stays_closed_without_actual_software_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, clock = configured(tmp_path), SystemClock()
    metadata = NativeImageChannelProfile(settings, clock)
    view = NativeGateWriteProfile(settings, clock, metadata=metadata)
    calls: list[str] = []

    async def prohibited(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        calls.append(path)
        raise AssertionError("no socket may open")

    monkeypatch.setattr(asyncio, "open_unix_connection", prohibited)
    client = SignedVenueClient(clock, profile_source=view, live_lock=None)
    deadline = clock.monotonic_ns() + 3_000_000_000
    with pytest.raises(ClientRefusedError, match="SBOX_SOFTWARE_LOCK_MISSING"):
        asyncio.run(client.write(_request(), send_by_ns=deadline, deadline_ns=deadline))
    assert metadata._job is None
    assert calls == []
