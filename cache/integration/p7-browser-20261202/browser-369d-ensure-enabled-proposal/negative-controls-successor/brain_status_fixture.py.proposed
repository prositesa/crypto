"""Opt-in real Core STATUS prerequisite over actual tester-owned files.

Only explicit fixture users get the synthetic directory-custody/kernel/peer DATA
profile. No getuid/stat/fsync is forged, no completed receipt or journal row is
injected, and shared legacy connect/owner helpers keep their defaults. Reports
are typed Runner-input DATA; they do not claim a CLI execution, Root terminal or
native Core1001/mount/P0 proof. Existing result builders remain ordinary DATA.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import pytest

from tests.unit.config.support import HUMAN, row, valid_bootstrap
from trader.agent.brain.accounts import AccountBook
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    AI_MAX_CONCURRENT_CALLS,
    CALL_CAP_KEYS,
    MIN_GAP_KEYS,
    MODEL_KEYS,
    PARALLEL_KEYS,
    RAMP_KEYS,
)
from trader.config.keys import PROVIDER_ENABLED_KEYS
from trader.config.settings import Settings, build_settings
from trader.sys.service import brain_account_context as context
from trader.sys.service import brain_admin as admin
from trader_domain import brain_adminwire as aw
from trader_domain import brain_wire as bw
from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_records import AdminVerb, SwitchReason

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.runtime import BrainJob, BrainRuntime, Session
    from trader.config.registry import AnyKey
    from trader_domain.brain_wire import BrainCallResult
    from trader_domain.clock import ManualClock


class ChannelData(Protocol):
    sent: asyncio.Queue[bw.LinkFrame]

    async def send(self, frame: bw.LinkFrame) -> None: ...


P = ProviderId.CLAUDE_CLI


class _DirectoriesData(context._Directories):
    """Measured tester ownership, exact actual directory/FD identity; not Root."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        self.stamp = context._directory_identity(os.fstat(self.fd))
        try:
            self.check()
        except BaseException:
            os.close(self.fd)
            raise

    def check(self) -> None:
        held, current = os.fstat(self.fd), self.path.lstat()
        context._directory(held, os.geteuid(), exact=True)
        assert held.st_gid == os.getegid() == os.geteuid()
        context._require(
            condition=context._directory_identity(held)
            == context._directory_identity(current)
            == self.stamp
        )

    def close(self) -> None:
        os.close(self.fd)


@pytest.fixture
def owned_status_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "owned-status-context-DATA"
    root.mkdir(mode=0o755)
    root.chmod(0o755)
    for category in ("calls", "login", "status"):
        (root / category).mkdir(mode=0o755)
        (root / category).chmod(0o755)
    monkeypatch.setattr(context, "_CORE_UID", os.geteuid())
    monkeypatch.setattr(context, "_Directories", lambda category: _DirectoriesData(root / category))
    return root


class _IdentityData:
    def measure(self) -> context.ContextIdentity:
        return context.ContextIdentity("01234567-0123-4567-89ab-0123456789ab", "kernel-global")


def _action(verb: AdminVerb, *, account: str | None = None) -> aw.AdminActionV2:
    return aw.AdminActionV2(
        v=2,
        request_id="owned-status-DATA",
        verb=verb,
        device_id="synthetic-portal-device",
        provider_id=P,
        account_id=account,
        plan=VendorPlan.CLAUDE_TEAM if verb is AdminVerb.ACCOUNT_ADD else None,
        switch_reason=SwitchReason.OTHER if verb is AdminVerb.ACCOUNT_ACTIVATE else None,
        session_id=None,
    )


def _applied(reply: aw.AdminReply) -> aw.AdminActionStateV2:
    assert type(reply) is aw.AdminActionStateV2, (
        reply.code if isinstance(reply, aw.AdminRefusedV2) else "unexpected reply family"
    )
    assert reply.state == "APPLIED"
    return reply


def _base_for(runtime: BrainRuntime) -> Settings:
    """Reify existing test policy/model values as validated HUMAN config DATA."""
    budget = runtime.settings.budget(P)
    pairs: list[tuple[AnyKey, object]] = [
        (CALL_CAP_KEYS[P, name], getattr(budget, name))
        for name in ("max_calls_hour", "max_calls_5h", "max_calls_day", "max_calls_week")
    ]
    pairs += [
        (MIN_GAP_KEYS[P], budget.min_gap_s),
        (RAMP_KEYS[P], budget.ramp),
        (PARALLEL_KEYS[P], budget.max_parallel),
        (AI_EARLY_CADENCE_S, runtime.settings.configured_cadence_s),
        (AI_MAX_CONCURRENT_CALLS, runtime.settings.max_concurrent_calls),
    ]
    # Provider enable below is an actual Admin transaction, not an invented row.
    pairs += [(PROVIDER_ENABLED_KEYS[list(ProviderId).index(P)], False)]
    return build_settings(
        valid_bootstrap(),
        tuple(row(key, json.dumps(value), actor=HUMAN) for key, value in pairs)
        + tuple(
            row(MODEL_KEYS[provider, group], json.dumps(model), actor=HUMAN)
            for (provider, group), model in runtime._models.items()
        ),
    )


@dataclass
class CompletedData:
    session: Session
    account: str

    def probe(self, clock: ManualClock, index: int = 0) -> BrainJob:
        from tests.unit.brain import test_runtime as inputs  # noqa: PLC0415 -- Lazy DATA-builder reuse avoids a module-import cycle; no default helper mutation.

        return inputs.probe(clock, index, account=self.account)

    def answer(self, clock: ManualClock, job: BrainJob, **changes: object) -> BrainCallResult:
        from tests.unit.brain import test_runtime as inputs  # noqa: PLC0415 -- Same untouched result builder, only current generated account input is retargeted.

        fields = {"account_id": self.account, **changes}
        return inputs.answer(clock, job, **fields)


@dataclass
class StatusOwnerData:
    runtime: BrainRuntime
    root: Path
    publisher: context.AccountContextPublisher
    controller: admin.BrainAdmin

    async def report_current(
        self, session: Session, sid: str, account: str, channel: ChannelData
    ) -> None:
        self.runtime.signin_event(
            session,
            bw.SignInEvent(
                session_id=sid,
                provider_id=P,
                account_id=account,
                state=bw.SignInState.VERIFYING,
                url=None,
                user_code=None,
                needs_paste=False,
                expires_utc_ns=None,
                reason=None,
            ),
        )
        intent = self.runtime.pending_status(session, sid)
        assert intent is not None
        path = self.root / "status" / f"{P.value}.json"
        raw = path.read_bytes()
        assert path.stat().st_nlink == 1
        assert hashlib.sha256(raw).hexdigest() == intent.context_sha256
        assert session.channel is channel
        if self.runtime._task is None:
            await self.runtime._flush()
        async with asyncio.timeout(2):
            frame = await channel.sent.get()
        assert frame.verb is bw.LinkVerb.ACCOUNT_CHECK
        assert type(frame.body) is bw.AccountStatusCheckV1
        assert frame.body.model_dump(mode="python") == {
            "operation_version": 1,
            "account_id": account,
            "session_id": sid,
            "operation_id": intent.operation_id,
            "context_sha256": intent.context_sha256,
        }
        assert path.read_bytes() == raw
        self.publisher.check_status(intent)
        self.runtime.account_status(
            session,
            bw.AccountStatusReportV1(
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
                auth_method="oauth",
                reason=None,
                observed_utc_ns=self.runtime.clock.now_utc_ns(),
            ),
        )

    async def connect(self, channel: ChannelData, *, account: str | None = None) -> CompletedData:
        from tests.unit.brain import test_runtime as inputs  # noqa: PLC0415 -- Reuse unchanged HELLO DATA, not the legacy positive report helper.

        session = self.runtime.attach(1131, inputs.hello(), channel)
        if account is None:
            account = _applied(self.controller.handle(_action(AdminVerb.ACCOUNT_ADD))).account_id
        assert account is not None
        book = AccountBook.of(self.runtime.journal)
        now = self.runtime.clock.now_utc_ns()
        current = book.current(P, now)
        if current is None or current.account_id != account or book.waiting(P, now) is not None:
            _applied(self.controller.handle(_action(AdminVerb.ACCOUNT_ACTIVATE, account=account)))
        was_enabled = P in self.runtime.settings.enabled
        enabled = self.controller.handle(
            aw.AdminWriteV2(
                v=2,
                request_id="enable-owned-status-DATA",
                verb=AdminVerb.PROVIDER_ENABLE,
                device_id="synthetic-portal-device",
                provider_id=P,
                if_settings_sha256=self.controller._files.current_digest,
                changes=(),
            )
        )
        assert type(enabled) is aw.AdminStateV2
        assert enabled.state == ("CURRENT" if was_enabled else "APPLIED")
        assert enabled.settings_sha256 == self.controller._files.current_digest
        enabled_key = PROVIDER_ENABLED_KEYS[list(ProviderId).index(P)]
        assert any(row.key == enabled_key.name and row.value is True for row in enabled.values)
        assert P in self.runtime.settings.enabled
        reply = _applied(self.controller.handle(_action(AdminVerb.SIGNIN_START, account=account)))
        sid = reply.session_id
        assert sid is not None
        await self.runtime._flush()
        async with asyncio.timeout(2):
            start = await channel.sent.get()
        assert start.verb is bw.LinkVerb.SIGNIN_START
        assert type(start.body) is bw.SignInStart
        assert (start.body.session_id, start.body.account_id) == (sid, account)
        await self.report_current(session, sid, account, channel)
        self.runtime.signin_event(
            session,
            bw.SignInEvent(
                session_id=sid,
                provider_id=P,
                account_id=account,
                state=bw.SignInState.DONE_OK,
                url=None,
                user_code=None,
                needs_paste=False,
                expires_utc_ns=None,
                reason=None,
            ),
        )
        self.runtime.check_context_retirement()
        assert not (self.root / "status" / f"{P.value}.json").exists()
        assert not (self.root / "login" / f"{P.value}.json").exists()
        return CompletedData(session, account)


def bind_owner(
    runtime: BrainRuntime, base: Settings, files: admin.SettingsFile, root: Path
) -> tuple[StatusOwnerData, admin.BrainAdmin]:
    publisher = context.AccountContextPublisher(runtime.journal, runtime.clock, _IdentityData())
    runtime.bind_login_contexts(publisher)
    runtime.bind_status_contexts(publisher)
    controller = admin.BrainAdmin(base, runtime, files, contexts=publisher)
    return StatusOwnerData(runtime, root, publisher, controller), controller


@asynccontextmanager
async def owned_runtime(
    runtime: BrainRuntime, root: Path, tmp_path: Path
) -> AsyncIterator[StatusOwnerData]:
    original = runtime.settings
    models = dict(runtime._models)
    directory = tmp_path / "owned-status-settings-DATA"
    directory.mkdir(mode=0o700)
    base = _base_for(runtime)
    files = admin.SettingsFile(directory, runtime.journal, base)
    try:
        owner, _controller = bind_owner(runtime, base, files, root)
        assert runtime.settings.budget(P) == original.budget(P)
        assert runtime.settings.max_concurrent_calls == original.max_concurrent_calls
        assert runtime.settings.configured_cadence_s == original.configured_cadence_s
        assert runtime.settings.frame_timeout_ms == original.frame_timeout_ms
        assert runtime._models == models
        yield owner
    finally:
        try:
            if not runtime._closed:
                await runtime.close()
        finally:
            files.close()


def provision_owned_status_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Explicit opt-in DATA setup; the existing pytest fixture/defaults stay exact.

    Caller keeps this context root, settings and journal in separate siblings.
    Native UID/GID/stat/fsync are measured; this is not Core1001/Root/CLI proof.
    """
    root = tmp_path / "owned-status-context-DATA"
    root.mkdir(mode=0o755)
    root.chmod(0o755)
    for category in ("calls", "login", "status"):
        (root / category).mkdir(mode=0o755)
        (root / category).chmod(0o755)
    monkeypatch.setattr(context, "_CORE_UID", os.geteuid())
    monkeypatch.setattr(context, "_Directories", lambda category: _DirectoriesData(root / category))
    return root
