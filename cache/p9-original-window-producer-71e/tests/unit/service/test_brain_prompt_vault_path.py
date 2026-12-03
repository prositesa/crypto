"""M59 through the real production factory's shared pre-debit prompt guard.

Installation/identity leaves, HUMAN actions and runner replies are declared unit
DATA. Actual Runtime/Admin/Journal/STATUS/context owners retain their normal
bindings; no CLI, paid request, native authentication or charter is claimed.
PROBE exercises this common guard without inventing an ordinary-entry charter.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import test_runtime as inputs
from tests.unit.brain.record_builders import MODEL
from tests.unit.config.support import row
from tests.unit.service.brain_status_fixture import StatusOwnerData
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Explicit actual-files DATA fixture dependency.
from tests.unit.service.test_brain_account_production import _factory_inputs
from tests.unit.service.test_brain_account_status import status_files as status_files  # noqa: PLC0414 -- Reuse the owned STATUS directory/category profile.
from tests.unit.service.test_brain_installation_factory import Log
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.config.brain_keys import MODEL_KEYS
from trader.config.settings import build_settings
from trader.sys.service import brain
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import BrainAdmin
from trader.sys.service.brain_installation import InstallationSnapshot
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_records import AiDispatchRecord, SecurityEventKind, SecurityEventRecord
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import BrainCallRequest, BrainInvocationV1, LinkVerb
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from tests.unit.service.brain_status_fixture import CompletedData
    from trader.agent.brain.runtime import BrainJob, BrainRuntime, CallReceipt
    from trader_domain.brain_specs import ProviderSpec
    from trader_domain.brain_wire import LinkFrame
    from trader_domain.clock import Clock, ManualClock

P = ProviderId.CLAUDE_CLI
VAULT_PATHS = ("/data/vault", "/data/vault/unit-entry")
CLEAN_TEXT = "public market context: /data/vault.toml /data/vault_analytics"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _job(
    connected: CompletedData, clock: ManualClock, index: int, field: str, text: str
) -> BrainJob:
    original = connected.probe(clock, index)
    fields = original.request.model_dump(mode="python")
    fields[field] = text
    return replace(
        original,
        request=BrainCallRequest.model_validate(fields, strict=True),
        invocation=InvocationIntent.probe(),
    )


def _complete(
    runtime: BrainRuntime, connected: CompletedData, clock: ManualClock, job: BrainJob
) -> None:
    receipt = runtime.receive(connected.session, connected.answer(clock, job))
    assert receipt is not None


@pytest.mark.parametrize("field", ["system_text", "user_text"])
@pytest.mark.parametrize("vault_path", VAULT_PATHS)
def test_production_prompt_refuses_vault_path_before_debit_after_clean_dispatch(  # noqa: PLR0915 -- One real factory lifetime retains its clean dispatch, original-source completion and refusal assertions.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    status_files: Path,
    field: str,
    vault_path: str,
) -> None:
    settings, clock, _measured = _factory_inputs(tmp_path, monkeypatch)
    settings = build_settings(
        settings.bootstrap, (row(MODEL_KEYS[P, "forecaster"], json.dumps(MODEL)),)
    )

    def observed(_clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
        del max_age_ms
        return {P: replace(SPECS[P], tree_sha256=inputs.TREE)}

    def observed_snapshot(owner_clock: Clock, *, max_age_ms: int) -> InstallationSnapshot:
        return InstallationSnapshot(
            b"M59-existing-test-release-DATA", observed(owner_clock, max_age_ms=max_age_ms)
        )

    # Same existing factory DATA seam; neither callback grants native authority.
    monkeypatch.setattr(brain, "installed_specs", observed)
    monkeypatch.setattr(brain, "installed_snapshot", observed_snapshot)

    async def scenario() -> None:  # noqa: PLR0915 -- The two original queue observations and cleanup share this one actual owner.
        service = brain.production_brain(settings, clock, Log())
        runtime = service.runtime
        submitted: list[asyncio.Future[CallReceipt]] = []
        try:
            assert type(service.admin) is BrainAdmin
            publisher = runtime._login_contexts
            assert type(publisher) is AccountContextPublisher
            owner = StatusOwnerData(runtime, status_files, publisher, service.admin)
            channel = inputs.Channel(runtime.journal)
            connected = await owner.connect(channel)
            await runtime.start()

            clean = _job(connected, clock, 0, field, CLEAN_TEXT)
            accepted = runtime.submit(clean)
            submitted.append(accepted)
            frame = await asyncio.wait_for(channel.sent.get(), WAIT_S)
            assert frame.verb is LinkVerb.CALL_INVOKE
            assert type(frame.body) is BrainInvocationV1
            assert frame.body.request == clean.request
            _complete(runtime, connected, clock, clean)
            await asyncio.wait_for(accepted, WAIT_S)
            assert any(
                type(entry.record) is AiDispatchRecord
                and entry.record.request_id == clean.request.request_id
                for entry in runtime.journal.replay()
            )

            clock.advance_ns(runtime.settings.budget(P).min_gap_s * NS_PER_S)
            poisoned = _job(connected, clock, 1, field, vault_path)
            before = len(runtime.journal.replay())
            denied = runtime.submit(poisoned)
            submitted.append(denied)
            sent = asyncio.create_task(channel.sent.get())
            waiters: tuple[asyncio.Future[CallReceipt] | asyncio.Task[LinkFrame], ...] = (
                denied,
                sent,
            )
            refusal = None
            try:
                done, _pending = await asyncio.wait(
                    waiters, timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
                )
                assert done, "the owned queue produced neither refusal nor dispatch"
                if sent in done:
                    actual = sent.result()
                    assert actual.verb is LinkVerb.CALL_INVOKE
                    assert type(actual.body) is BrainInvocationV1
                    assert actual.body.request == poisoned.request
                    # Original-source failure still consumes its actual unit result.
                    _complete(runtime, connected, clock, poisoned)
                try:
                    await asyncio.wait_for(asyncio.shield(denied), WAIT_S)
                except RuntimeRefusedError as error:
                    refusal = error.code
            finally:
                sent.cancel()
                await asyncio.gather(sent, return_exceptions=True)

            tail = runtime.journal.replay()[before:]
            assert refusal == "PROMPT_REFUSED", (
                "the original production guard admitted a vault path"
            )
            assert not any(
                type(entry.record) is AiDispatchRecord
                and entry.record.request_id == poisoned.request.request_id
                for entry in tail
            )
            events = [
                entry.record
                for entry in tail
                if type(entry.record) is SecurityEventRecord
                and entry.record.request_id == poisoned.request.request_id
            ]
            assert len(events) == 1
            assert events[0].event is SecurityEventKind.SECRET_IN_PROMPT
            assert channel.sent.empty()
        finally:
            try:
                await service.close()
            finally:
                for future in submitted:
                    if future.done() and not future.cancelled():
                        future.exception()

    asyncio.run(scenario())


URI_CLEAN_TEXT = (
    "public market context: file:///data/vault.toml file:///data/vault_analytics "
    "file:///data/vaults file:///tmp/data/vault /data/vaults /tmp/data/vault "
    "FiLe:///data/vault.toml FiLe:///data/vault_analytics file:///data/Vault /DATA/vault"
)


@pytest.mark.parametrize("field", ["system_text", "user_text"])
@pytest.mark.parametrize(
    "vault_uri",
    [
        "file:///data/vault",
        "file:///data/vault/unit-entry",
        "FiLe:///data/vault",
        "FiLe:///data/vault/unit-entry",
    ],
)
def test_production_vault_file_uri_reuses_the_same_causal_control(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    status_files: Path,
    field: str,
    vault_uri: str,
) -> None:
    # Change only declared prompt DATA; the same factory/STATUS/queue assertions
    # exercise URI siblings, longer/foreign roots and the measured refusal path.
    monkeypatch.setattr(f"{__name__}.CLEAN_TEXT", URI_CLEAN_TEXT)
    test_production_prompt_refuses_vault_path_before_debit_after_clean_dispatch(
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
        status_files=status_files,
        field=field,
        vault_path=vault_uri,
    )
