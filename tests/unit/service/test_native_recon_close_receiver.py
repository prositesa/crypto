"""Actual Source receiver guard controls; closed-B positive is still a dependency.

The original nil-obligation FULL supplies the healthy baseline. These controls
do not donate a simulated Cover, reduction fill or SYSTEM snapshot to Source.
The actual closed-B positive still needs the genuine native upstream producer.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_native_recon_absence_receiver import _receiver
from trader.execution.protection import ProtectionDesk
from trader.store.audit_db import AuditLog
from trader.sys.service.recon_runtime import NativeLocalStateSource, NativeReconHeldError

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection


@pytest.mark.parametrize(
    ("target", "method"),
    [
        ("source", "_capture_native_close_contexts"),
        ("source", "_validate_native_close_captures"),
        ("source", "_validate_native_close_context"),
        ("source", "_validate_native_close_commit"),
        ("source", "_prepare_native_close_data"),
        ("source", "_check_native_close_preparations"),
        ("source", "_require_native_closed_cover_proof"),
        ("desk", "_prepare_native_recon_algo"),
        ("desk", "_check_native_recon_algo"),
        ("desk", "_abort_native_recon_algo"),
        ("desk", "_install_native_recon_algo"),
        ("desk", "_retire_native_recon_algo"),
        ("desk", "_native_close_parent"),
        ("desk", "_prepare_native_recon_close"),
        ("desk", "_native_close_owned"),
        ("desk", "_check_native_recon_close"),
        ("desk", "_install_native_recon_close"),
        ("desk", "_abort_native_recon_close"),
        ("desk", "_retire_native_recon_close"),
    ],
)
def test_actual_source_close_receiver_freezes_every_original_new_method(  # noqa: PLR0915 -- One real receiver/Writer lifetime and unchanged no-effect oracles.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str, method: str
) -> None:
    """A class replacement cannot donate the expected method back to itself."""
    with _receiver(tmp_path, monkeypatch) as world:
        inputs, store = world.inputs, world.risk.runtime
        writer_owner = store.core_writer
        invoked: list[None] = []

        def physical(writer: WriterConnection) -> tuple[object, ...]:
            assert writer is writer_owner._writer
            assert writer_owner.audit_connection_is_owned(writer)
            audit = AuditLog(writer, store.clock)
            return (
                audit.verify(),
                tuple(writer.query('SELECT * FROM "position"')),
                tuple(writer.query('SELECT * FROM "event_outbox"')),
            )

        def replaced(*_args: object, **_kwargs: object) -> NoReturn:
            invoked.append(None)
            raise AssertionError("the replaced class method must never supply authority")

        async def snapshot() -> tuple[object, ...]:
            return await asyncio.to_thread(
                writer_owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )

        async def scenario() -> None:  # noqa: PLR0915 -- Real baseline, fence and physical retirement share one native lifetime.
            owner = world.factory.create(world.settings, store)
            try:
                await owner.start()
                world.factory.bind(owner)
                await inputs.financial.repository.clock_source().probe_once()
                await inputs.start_execution(owner)
                assert len(world.lanes) == 1
                actual = world.lanes[0]
                source, desk = actual.local, actual.desk
                healthy = await actual.recon.full(
                    "CLOSE_RECEIVER_ORIGINAL_NIL_BASELINE", boot=True, execute=False
                )
                assert healthy is not None
                assert source._guard_binding is not None
                assert source._guard_binding_error is None
                source._check()
                source._check_desk(bound=True, desk=desk)
                assert desk.covers() == ()
                assert desk._native_recon_closes == {}
                before = await snapshot()
                financial = inputs.financial.repository.financial_snapshot()
                with monkeypatch.context() as changes:
                    if target == "source":
                        changes.setattr(NativeLocalStateSource, method, replaced)
                        expected = "RECON_NATIVE_BINDING_CHANGED"
                        with pytest.raises(NativeReconHeldError) as caught:
                            source._check()
                    else:
                        assert target == "desk"
                        changes.setattr(ProtectionDesk, method, replaced)
                        expected = "RECON_NATIVE_DESK_OPERATION_CHANGED"
                        with pytest.raises(NativeReconHeldError) as caught:
                            source._check_desk(bound=True, desk=desk)
                    assert str(caught.value) == expected
                    assert invoked == []
                    assert await snapshot() == before
                    assert inputs.financial.repository.financial_snapshot() == financial
                source._check()
                source._check_desk(bound=True, desk=desk)
                assert not any(engine._submitted for engine in world.engines)
                assert owner._users == {}
                assert owner._system_unobserved == {}
            finally:
                inputs.revoke()
                try:
                    await inputs.quiesce()
                finally:
                    await owner.reap()
                    await world.opener.close()
                    await world.profile.close()
                    assert owner.physical_reaped
                    assert owner.disposal_ready

        asyncio.run(scenario())
