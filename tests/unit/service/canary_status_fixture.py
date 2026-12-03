"""Explicit Codex/ChatGPT runner-input DATA over real Core journal and protected files.

No fixture supplies a completed STATUS receipt, canary flag, kernel peer result
or production installation approval. The actual owners create and retire them;
the synthetic HELLO/report/channel do not prove a CLI or Core1001/Root runtime.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_runtime import Channel
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.service import brain_status_fixture as status_data
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, CoreInvocationProducer
from trader.config.brain_keys import MIN_GAP_KEYS, MODEL_KEYS, RAMP_KEYS
from trader.config.secret_scan import looks_like_secret
from trader.config.settings import build_settings
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, snapshot
from trader.sys.service.brain_canary import HumanCanaryOwner
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_records import AdminVerb, SwitchReason
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    AccountStatusReportV1,
    BrainCallResult,
    BrainInvocationV1,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    SignInEvent,
    SignInState,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.runtime import Session
    from trader.config.settings import Settings

P = ProviderId.CODEX_CLI
MODEL = "gpt-5-codex"
TREE = hashlib.sha256(b"Codex offline installation metadata DATA, never a release").hexdigest()


@dataclass
class CodexRig:
    clock: ManualClock
    journal: BrainJournal
    runtime: BrainRuntime
    files: SettingsFile
    admin: BrainAdmin
    contexts: AccountContextPublisher
    producer: CoreInvocationProducer
    owner: HumanCanaryOwner
    channel: Channel
    account: str
    session: Session


def action(verb: AdminVerb, *, account: str | None = None) -> aw.AdminActionV2:
    return aw.AdminActionV2(
        v=2,
        request_id="human-canary-setup-DATA",
        verb=verb,
        device_id="synthetic-human-device",
        provider_id=P,
        account_id=account,
        plan=VendorPlan.CHATGPT_PLUS if verb is AdminVerb.ACCOUNT_ADD else None,
        switch_reason=SwitchReason.OTHER if verb is AdminVerb.ACCOUNT_ACTIVATE else None,
        session_id=None,
    )


def applied(reply: aw.AdminReply) -> aw.AdminActionStateV2:
    assert type(reply) is aw.AdminActionStateV2
    assert reply.state == "APPLIED"
    return reply


def canary_request(rig: CodexRig, *, digest: str | None = None) -> aw.AdminWriteV2:
    return aw.AdminWriteV2(
        v=2,
        request_id="human-canary-request-DATA",
        verb=AdminVerb.TEST,
        device_id="synthetic-human-device",
        provider_id=P,
        if_settings_sha256=rig.files.current_digest if digest is None else digest,
        changes=(),
    )


def _base(*, model_set: bool) -> Settings:
    rows = [row(MIN_GAP_KEYS[P], "0", actor=HUMAN), row(RAMP_KEYS[P], "false", actor=HUMAN)]
    if model_set:
        rows.append(row(MODEL_KEYS[P, "forecaster"], json.dumps(MODEL), actor=HUMAN))
    return build_settings(valid_bootstrap(), rows)


async def _status(
    runtime: BrainRuntime,
    publisher: AccountContextPublisher,
    channel: Channel,
    root: Path,
    session: Session,
    sid: str,
    account: str,
) -> None:
    runtime.signin_event(
        session,
        SignInEvent(
            session_id=sid,
            provider_id=P,
            account_id=account,
            state=SignInState.VERIFYING,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )
    intent = runtime.pending_status(session, sid)
    assert intent is not None
    path = root / "status" / f"{P.value}.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == intent.context_sha256
    publisher.check_status(intent)
    await runtime._flush()
    async with asyncio.timeout(2):
        check = await channel.sent.get()
    assert check.verb is LinkVerb.ACCOUNT_CHECK
    assert type(check.body) is AccountStatusCheckV1
    assert (check.body.session_id, check.body.operation_id, check.body.context_sha256) == (
        sid,
        intent.operation_id,
        intent.context_sha256,
    )
    assert path.read_bytes() == raw
    runtime.account_status(
        session,
        AccountStatusReportV1(
            operation_version=1,
            session_id=sid,
            operation_id=intent.operation_id,
            context_sha256=intent.context_sha256,
            provider_id=P,
            account_id=account,
            installed=True,
            cli_version=session.hello.cli_version,
            tree_sha256=session.hello.tree_sha256,
            version_ok=True,
            signed_in=True,
            auth_method="chatgpt",
            reason=None,
            observed_utc_ns=runtime.clock.now_utc_ns(),
        ),
    )


async def _connect(
    runtime: BrainRuntime,
    controller: BrainAdmin,
    files: SettingsFile,
    publisher: AccountContextPublisher,
    channel: Channel,
    root: Path,
    *,
    model_set: bool,
) -> tuple[Session, str]:
    session = runtime.attach(
        1133,
        RunnerHello(
            provider_id=P,
            cli_version=CODEX_SPEC.version_pin,
            tree_sha256=TREE,
            start_nonce="0123456789abcdef0123456789abcdef",
        ),
        channel,
    )
    account = applied(controller.handle(action(AdminVerb.ACCOUNT_ADD))).account_id
    assert account is not None
    applied(controller.handle(action(AdminVerb.ACCOUNT_ACTIVATE, account=account)))
    enabled = controller.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="enable-codex-HUMAN-DATA",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="synthetic-human-device",
            provider_id=P,
            if_settings_sha256=files.current_digest,
            changes=(),
        )
    )
    if model_set:
        assert type(enabled) is aw.AdminStateV2
        assert enabled.state == "APPLIED"
    else:
        assert type(enabled) is aw.AdminRefusedV2
        assert enabled.code == "MODEL_REQUIRED"
    sid = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account))).session_id
    assert sid is not None
    await runtime._flush()
    async with asyncio.timeout(2):
        start = await channel.sent.get()
    assert start.verb is LinkVerb.SIGNIN_START
    await _status(runtime, publisher, channel, root, session, sid, account)
    runtime.signin_event(
        session,
        SignInEvent(
            session_id=sid,
            provider_id=P,
            account_id=account,
            state=SignInState.DONE_OK,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )
    runtime.check_context_retirement()
    assert not (root / "status" / f"{P.value}.json").exists()
    assert not (root / "login" / f"{P.value}.json").exists()
    return session, account


@asynccontextmanager
async def rig(
    tmp_path: Path,
    owned_status_files: Path,
    *,
    model_set: bool = True,
    bind_owner: bool = True,
    start_owners: bool = True,
) -> AsyncIterator[CodexRig]:
    clock = ManualClock(old.AT_NS)
    journal_dir = tmp_path / "journal"
    settings_dir = tmp_path / "settings"
    journal_dir.mkdir(mode=0o700)
    settings_dir.mkdir(mode=0o700)
    base = _base(model_set=model_set)
    policy, models = snapshot(base)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {P: replace(CODEX_SPEC, tree_sha256=TREE)},
            models,
            prompt_guard=looks_like_secret,
            charter_hash=None,
        )
        contexts = AccountContextPublisher(journal, clock, status_data._IdentityData())
        runtime.bind_login_contexts(contexts)
        runtime.bind_status_contexts(contexts)
        producer = CoreInvocationProducer(journal, clock, publisher=contexts)
        runtime.bind_invocations(producer)
        files = SettingsFile(settings_dir, journal, base)
        controller = BrainAdmin(base, runtime, files, contexts=contexts)
        owner = HumanCanaryOwner(runtime, files, contexts, producer)
        if bind_owner:
            controller.bind_canary(owner)
        channel = Channel(journal)
        try:
            session, account = await _connect(
                runtime,
                controller,
                files,
                contexts,
                channel,
                owned_status_files,
                model_set=model_set,
            )
            if start_owners:
                await runtime.start()
                owner.start()
            yield CodexRig(
                clock,
                journal,
                runtime,
                files,
                controller,
                contexts,
                producer,
                owner,
                channel,
                account,
                session,
            )
        finally:
            owner.close()
            try:
                await runtime.close()
            finally:
                files.close()


def answer(rig: CodexRig, frame: LinkFrame, *, correct: bool = True) -> BrainCallResult:
    assert type(frame.body) is BrainInvocationV1
    job = rig.owner._calls[P].job
    echo = job.probe_echo if correct else "not-the-original-echo"
    text = canonical_bytes({"ok": True, "echo": echo}).decode("ascii")
    return old.call_result(
        request_id=frame.body.request.request_id,
        provider_id=P,
        account_id=rig.account,
        model=MODEL,
        model_reported=MODEL,
        cli_version=CODEX_SPEC.version_pin,
        output_json=text,
        output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        started_utc_ns=rig.clock.now_utc_ns(),
        received_utc_ns=rig.clock.now_utc_ns(),
        latency_ms=0,
    )


# This helper module is not collected by pytest: its subject pin runs at import time instead.
assert ProviderId.CODEX_CLI.value == "codex_cli"
