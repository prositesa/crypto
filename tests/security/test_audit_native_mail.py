"""Real Store, Anchor, stdout and original MailSend/Outbox queue controls.

The P17 socketpair fixture supplies role/endpoint DATA, not accepted native peer,
installed IMAGE, SMTP delivery or a production measurement. No client is replaced.
"""

from __future__ import annotations

import asyncio
import io
import json
from threading import Event
from typing import TYPE_CHECKING

import pytest
from deploy.router import supervisor_image

from tests.security.test_audit_runtime_binding import (
    WAIT_S,
    _bind_mail_opener,
    _owners,
    _retire,
    _seed,
)
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_native_mail import ChangedAnswer, actual_mail
from trader.sys.service import sbox_channel
from trader.sys.service.app import JsonLog
from trader.sys.service.native_mail import MailState, MailSubmissionError, NativeMailClient
from trader.sys.service.runtime_inputs import RuntimeInputsUnavailableError
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    from trader.adapters.base.sbox_verbs import FrameLink
    from trader.admin.audit.anchor import AnchorReceipt
    from trader.admin.audit.verification import VerificationReceipt
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap


def _configure(bootstrap: ProductionExecutionBootstrap, anchors: Path) -> None:
    bootstrap.configure_audit(
        verify_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        anchor_directory=anchors,
        anchor_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        mail_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_current_image_mail_policy_preserves_original_capabilities_and_old_publications() -> None:
    current = sbox_channel._SESSION_MAIL_POLICY
    assert current == supervisor_image._CHANNEL_BYTES
    assert sbox_channel._MAIL_POLICY == supervisor_image._MAIL_CHANNEL_BYTES
    assert sbox_channel._SESSION_POLICY == supervisor_image._SESSION_CHANNEL_BYTES
    for purpose in (
        "gate.read",
        "stream.attach",
        "write.status",
        "charter.get",
        "guard.facts",
        "guard.leverage_bound",
        "ceilings.get",
        "stream.session",
        "mail.send",
    ):
        assert sbox_channel._policy_bytes(current, purpose=purpose)
    assert sbox_channel._policy_bytes(sbox_channel._MAIL_POLICY, purpose="mail.send")
    assert not sbox_channel._policy_bytes(sbox_channel._MAIL_POLICY, purpose="stream.session")
    for previous in (
        sbox_channel._LEGACY_POLICY,
        sbox_channel._STATUS_POLICY,
        sbox_channel._EXTENDED_POLICY,
        sbox_channel._SESSION_POLICY,
    ):
        assert not sbox_channel._policy_bytes(previous, purpose="mail.send")
    assert not sbox_channel._policy_bytes(current, purpose="gate.write")


def test_actual_anchor_stdout_then_original_template7_queue_ack(  # noqa: PLR0915 -- Preserve the original causal async body under the synchronous test driver.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- One complete Store/anchor/queue/retirement causal lifetime.
        bootstrap, store, vault, anchors = _owners(tmp_path)
        _configure(bootstrap, anchors)
        failures: list[BaseException] = []
        bootstrap.bind_runtime_failure(failures.append)
        stream = io.StringIO()
        vault.release.set()
        try:
            await bootstrap.prepare(vault)
            assert type(bootstrap.mail) is NativeMailClient
            assert bootstrap.mail._clock is store.clock
            assert bootstrap.mail._opener is bootstrap._mail_opener
            assert bootstrap._mail_opener._nonprotective_reader is bootstrap.reads
            writer = await asyncio.to_thread(lambda: store.core_writer)
            await asyncio.to_thread(_seed, writer)
            (tmp_path / "mail").mkdir()
            async with actual_mail(tmp_path / "mail") as served:
                _bind_mail_opener(bootstrap, served.opener, monkeypatch)
                horizon = store.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                bootstrap.audit_tick(JsonLog(stream).emit_chain_anchor)
                task = bootstrap._audit_task
                assert task is not None
                await asyncio.shield(task)
                result = bootstrap._audit_mail_result
                assert result is not None
                assert result.state is MailState.QUEUED
                rows = served.native.consent.outbox.rows()
                assert len(rows) == 1
                assert result.queued_id == rows[0].id
                assert rows[0].template_id == "CORE_AUDIT_ANCHOR"
                fields = json.loads(stream.getvalue())
                assert fields.pop("event") == "CHAIN_ANCHOR"
                assert set(rows[0].fields) == set(fields)
                assert rows[0].fields["verified_hash"] == fields["verified_hash"]
                assert rows[0].fields["anchored_hash"] == fields["anchored_hash"]
                assert rows[0].fields["anchor_file_sha256"] == fields["anchor_file_sha256"]
                assert served.native.transport.sent == []
                assert served.opener.deadlines == [horizon]
                assert bootstrap._audit_emitted
                assert bootstrap.mail.pending_result is None
                bootstrap.audit_tick(JsonLog(stream).emit_chain_anchor)
                following = bootstrap._audit_task
                assert following is not None
                await following
                assert served.opener.calls == 1
                assert len(stream.getvalue().splitlines()) == 1
                assert failures == []
        finally:
            vault.release.set()
            await _retire(bootstrap, store)
        assert bootstrap.mail.release_ready
        assert bootstrap._mail_opener.release_ready
        assert bootstrap.workers_retired

    asyncio.run(scenario())


def test_cancelled_daily_observer_collects_same_real_queued_operation(  # noqa: PLR0915 -- Preserve the original causal async body under the synchronous test driver.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        bootstrap, store, vault, anchors = _owners(tmp_path)
        _configure(bootstrap, anchors)
        failures: list[BaseException] = []
        bootstrap.bind_runtime_failure(failures.append)
        vault.release.set()
        entered, release = Event(), Event()
        pending: asyncio.Task[None] | None = None

        def after_queue() -> None:
            entered.set()
            assert release.wait(WAIT_S), "original queue ACK not released"

        try:
            await bootstrap.prepare(vault)
            writer = await asyncio.to_thread(lambda: store.core_writer)
            await asyncio.to_thread(_seed, writer)
            (tmp_path / "mail").mkdir()
            async with actual_mail(tmp_path / "mail", after_queue=after_queue) as served:
                _bind_mail_opener(bootstrap, served.opener, monkeypatch)
                bootstrap.audit_tick(JsonLog(io.StringIO()).emit_chain_anchor)
                pending = bootstrap._audit_task
                assert pending is not None
                try:
                    assert await asyncio.to_thread(entered.wait, WAIT_S)
                    pending.cancel()
                    turn = asyncio.Event()
                    asyncio.get_running_loop().call_soon(turn.set)
                    await turn.wait()
                    assert not pending.done()
                    assert served.opener.calls == 1
                finally:
                    release.set()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                result = bootstrap._audit_mail_result
                assert result is not None
                assert result.state is MailState.QUEUED
                assert result.queued_id == served.native.consent.outbox.rows()[0].id
                assert bootstrap.mail.pending_result is None
                assert served.opener.calls == 1
                assert served.native.transport.sent == []
                with pytest.raises(asyncio.CancelledError):
                    bootstrap.audit_tick(JsonLog(io.StringIO()).emit_chain_anchor)
                assert failures == []
        finally:
            release.set()
            if pending is not None:
                await asyncio.gather(pending, return_exceptions=True)
            await _retire(bootstrap, store)

    asyncio.run(scenario())


def test_unknown_daily_mail_retains_result_and_anchor_without_resubmission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        bootstrap, store, vault, anchors = _owners(tmp_path)
        _configure(bootstrap, anchors)
        failures: list[BaseException] = []
        bootstrap.bind_runtime_failure(failures.append)
        vault.release.set()
        stream = io.StringIO()
        retired = False

        def changed(link: FrameLink) -> FrameLink:
            return ChangedAnswer(
                link, canonical_bytes({"v": 1, "verb": "mail.send", "payload": {}})
            )

        try:
            await bootstrap.prepare(vault)
            writer = await asyncio.to_thread(lambda: store.core_writer)
            await asyncio.to_thread(_seed, writer)
            (tmp_path / "mail").mkdir()
            async with actual_mail(tmp_path / "mail", wrap=changed) as served:
                _bind_mail_opener(bootstrap, served.opener, monkeypatch)
                bootstrap.audit_tick(JsonLog(stream).emit_chain_anchor)
                pending = bootstrap._audit_task
                assert pending is not None
                with pytest.raises(MailSubmissionError) as failed:
                    await pending
                result = bootstrap._audit_mail_result
                assert result is failed.value.result
                assert result.state is MailState.UNKNOWN
                receipt = bootstrap._audit_anchored
                assert receipt is not None
                assert bootstrap._audit_emitted
                before = (anchors / "core.db.audit-anchor.jsonl").read_bytes()
                with pytest.raises(MailSubmissionError):
                    bootstrap.audit_tick(JsonLog(stream).emit_chain_anchor)
                assert bootstrap._audit_anchored is receipt
                assert (anchors / "core.db.audit-anchor.jsonl").read_bytes() == before
                assert len(served.native.consent.outbox.rows()) == 1
                assert len(stream.getvalue().splitlines()) == 1
                assert served.opener.calls == 1
                assert served.native.transport.sent == []
                assert failures == [failed.value]
            with pytest.raises(BaseExceptionGroup) as retired_failure:
                await _retire(bootstrap, store)
            retired = True
            assert retired_failure.value.subgroup(MailSubmissionError) is not None
            assert bootstrap.workers_retired
        finally:
            if not retired:
                await _retire(bootstrap, store)

    asyncio.run(scenario())


def test_cancelled_daily_observer_keeps_original_schema_refusal_visible(  # noqa: PLR0915 -- Preserve the original causal async body under the synchronous test driver.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- One cancelled Store/queue/retirement schedule.
        bootstrap, store, vault, anchors = _owners(tmp_path)
        _configure(bootstrap, anchors)
        failures: list[BaseException] = []
        bootstrap.bind_runtime_failure(failures.append)
        vault.release.set()
        entered, release = Event(), Event()
        pending: asyncio.Task[None] | None = None
        retired = False
        stream = io.StringIO()

        def after_original_answer() -> None:
            entered.set()
            assert release.wait(WAIT_S), "original schema refusal not released"

        def unsupported_fields(
            verified: VerificationReceipt, anchor: AnchorReceipt
        ) -> dict[str, object]:
            fields: dict[str, object] = dict(JsonLog(stream).emit_chain_anchor(verified, anchor))
            fields["unsupported_field"] = 1  # Original MailSend, not this test, refuses the schema.
            return fields

        try:
            await bootstrap.prepare(vault)
            writer = await asyncio.to_thread(lambda: store.core_writer)
            await asyncio.to_thread(_seed, writer)
            (tmp_path / "mail").mkdir()
            async with actual_mail(tmp_path / "mail", after_queue=after_original_answer) as served:
                _bind_mail_opener(bootstrap, served.opener, monkeypatch)
                bootstrap.audit_tick(unsupported_fields)
                pending = bootstrap._audit_task
                assert pending is not None
                try:
                    assert await asyncio.to_thread(entered.wait, WAIT_S)
                    assert len(served.native.consent.outbox.rows()) == 0
                    pending.cancel()
                    turn = asyncio.Event()
                    asyncio.get_running_loop().call_soon(turn.set)
                    await turn.wait()
                    assert not pending.done()
                finally:
                    release.set()
                with pytest.raises(BaseExceptionGroup) as failed:
                    await pending
                assert failed.value.subgroup(asyncio.CancelledError) is not None
                assert failed.value.subgroup(RuntimeInputsUnavailableError) is not None
                result = bootstrap._audit_mail_result
                assert result is not None
                assert result.state is MailState.REFUSED
                assert result.queued_id is None
                assert served.opener.calls == 1
                assert len(served.native.consent.outbox.rows()) == 0
                assert served.native.transport.sent == []
                assert bootstrap._audit_emitted
                with pytest.raises(BaseExceptionGroup):
                    bootstrap.audit_tick(unsupported_fields)
                assert served.opener.calls == 1
                assert len(stream.getvalue().splitlines()) == 1
                assert failures == [failed.value]
            with pytest.raises(BaseExceptionGroup) as retirement:
                await _retire(bootstrap, store)
            retired = True
            assert retirement.value.subgroup(RuntimeInputsUnavailableError) is not None
            assert bootstrap.workers_retired
        finally:
            release.set()
            if pending is not None:
                await asyncio.gather(pending, return_exceptions=True)
            if not retired:
                await _retire(bootstrap, store)

    asyncio.run(scenario())
