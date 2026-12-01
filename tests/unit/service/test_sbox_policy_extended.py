"""Extended native read purposes require their own protected IMAGE policy."""

import asyncio
from pathlib import Path

import pytest
from deploy.router import supervisor_image

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import sbox_channel
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import SystemClock


@pytest.mark.parametrize(
    "purpose", ["charter.get", "guard.facts", "guard.leverage_bound", "ceilings.get"]
)
def test_new_purpose_requires_explicit_v3_publication(
    purpose: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = SystemClock()
    owner = NativeImageChannelProfile(settings_at(tmp_path), clock)
    opener = NativeReadOpener(clock, profile_source=owner, purpose=purpose)
    v2 = sbox_channel._policy_body()
    v3 = {
        **v2,
        "format": "trader.sbox-channel.policy.v3",
        "purposes": [
            "gate.read",
            "stream.attach",
            "write.status",
            "charter.get",
            "guard.facts",
            "guard.leverage_bound",
            "ceilings.get",
        ],
    }

    assert canonical_bytes(v3) + b"\n" == supervisor_image._EXTENDED_CHANNEL_BYTES
    assert canonical_bytes(v2) + b"\n" == supervisor_image._STATUS_CHANNEL_BYTES
    assert (
        canonical_bytes(sbox_channel._policy_body(write_status=False)) + b"\n"
        == supervisor_image._LEGACY_CHANNEL_BYTES
    )

    async def scenario() -> None:
        try:
            for publication in (sbox_channel._policy_body(write_status=False), v2):
                raw = canonical_bytes(publication) + b"\n"
                monkeypatch.setattr(sbox_channel, "_fixed_policy_read", lambda raw=raw: raw)
                deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                assert await owner.channel_profile(deadline_ns=deadline, purpose=purpose) is None
            raw = canonical_bytes(v3) + b"\n"
            monkeypatch.setattr(sbox_channel, "_fixed_policy_read", lambda raw=raw: raw)
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            assert await owner.channel_profile(deadline_ns=deadline, purpose=purpose) is not None
        finally:
            await opener.close()
            await owner.close()
        assert opener.release_ready
        assert owner.release_ready

    asyncio.run(scenario())


def test_bootstrap_owns_and_retires_its_original_charter_opener(tmp_path: Path) -> None:
    clock = SystemClock()
    settings = settings_at(tmp_path)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)
    try:
        assert owner.reads._charter_opener is owner._charter_opener
        assert owner._charter_opener._source is owner._profile

        def opener_ready() -> bool:
            return owner._charter_opener.release_ready

        assert not opener_ready()
        asyncio.run(owner.reap())
        assert opener_ready()
        assert owner.workers_retired
    finally:
        store.close()


def test_stream_capability_is_taken_from_same_protected_policy_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = SystemClock()
    owner = NativeImageChannelProfile(settings_at(tmp_path), clock)
    original_v1 = canonical_bytes(sbox_channel._policy_body(write_status=False)) + b"\n"
    original_v2 = canonical_bytes(sbox_channel._policy_body()) + b"\n"
    explicit_v3 = canonical_bytes(sbox_channel._policy_body(extended=True)) + b"\n"
    publication = [original_v1]
    calls: list[bytes] = []

    def read() -> bytes:
        calls.append(publication[0])
        return publication[0]

    monkeypatch.setattr(sbox_channel, "_fixed_policy_read", read)

    async def scenario() -> None:
        try:
            for raw, expected in ((original_v1, False), (original_v2, False), (explicit_v3, True)):
                publication[0] = raw
                deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                profile, permitted = await owner._profile_and_guard(
                    deadline_ns=deadline, purpose="stream.attach"
                )
                assert profile is not None
                assert permitted is expected
            assert calls == [original_v1, original_v2, explicit_v3]
        finally:
            await owner.close()

    asyncio.run(scenario())
