"""Existing sign-in cleanup survives another provider's real retirement failure.

Runtime, Session, journal and relay effects are real component owners. Installed
specs, HELLO UID arguments, channels and the failing retirement port are explicit
synthetic DATA; none proves a kernel peer, account HOME, login or production UID.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.pack_builders import ACCOUNT
from tests.unit.brain.test_admin_accounts import CODE, event
from tests.unit.brain.test_budget import policy
from tests.unit.brain.test_runtime import TREE, Channel
from trader.agent.brain.accounts import account_id_of, signin_session_id_of
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.config.secret_scan import brain_output_has_secret
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_records import GENESIS_HASH
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import (
    LinkFrame,
    LinkVerb,
    RunnerHello,
    SignInCancel,
    SignInStart,
    SignInState,
)
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.runtime import Session
    from trader_domain.clock import Clock

_A = ProviderId.AGY_CLI
_B = ProviderId.CLAUDE_CLI
_ACCOUNT_A = account_id_of(_A, GENESIS_HASH)


class SelectiveRetirer:
    """Declared backend fault for A only; B has no retirement error to hide."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.calls: list[tuple[ProviderId, str]] = []

    def retire_login(self, provider: ProviderId, core_signin_session_id: str) -> None:
        self.calls.append((provider, core_signin_session_id))
        if provider is _A:
            raise OSError("synthetic provider-A retirement failure")


def make_runtime(
    journal: BrainJournal, clock: ManualClock
) -> tuple[BrainRuntime, SelectiveRetirer, dict[ProviderId, Channel], dict[ProviderId, Session]]:
    specs = {provider: replace(SPECS[provider], tree_sha256=TREE) for provider in (_A, _B)}
    runtime = BrainRuntime(
        journal,
        clock,
        policy(),
        specs,
        {(_B, "forecaster"): old.MODEL},
        prompt_guard=lambda _text: False,
        charter_hash=None,
        output_guard=brain_output_has_secret,
    )
    retirer = SelectiveRetirer(clock)
    runtime.bind_login_contexts(retirer)
    channels = {provider: Channel(journal) for provider in (_A, _B)}
    sessions = {
        provider: runtime.attach(
            UID_OF[provider] + 30,
            RunnerHello(
                provider_id=provider,
                cli_version=specs[provider].version_pin,
                tree_sha256=TREE,
                start_nonce=("0" if provider is _A else "1") * 32,
            ),
            channels[provider],
        )
        for provider in (_A, _B)
    }
    return runtime, retirer, channels, sessions


def assert_admission_held(runtime: BrainRuntime, sid_b: str) -> None:
    assert not runtime.available
    with pytest.raises(RuntimeRefusedError, match=r"^LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED$"):
        runtime.check_context_retirement()
    with pytest.raises(RuntimeRefusedError, match=r"^RUNNER_UNAVAILABLE$"):
        runtime.check_signin_start(_B)
    with pytest.raises(RuntimeRefusedError, match=r"^SIGNIN_REFUSED$"):
        runtime.check_signin_code(_B, sid_b, CODE)


def assert_foreign_cleanup_refused(runtime: BrainRuntime, sid_b: str) -> None:
    for provider, sid in ((_A, sid_b), (_B, "f" * 64)):
        with pytest.raises(RuntimeRefusedError, match=r"^SIGNIN_REFUSED$"):
            runtime.signin_account(provider, sid)
        with pytest.raises(RuntimeRefusedError, match=r"^SIGNIN_REFUSED$"):
            runtime.signin_cancel(provider, sid)


async def cleanup_b(
    runtime: BrainRuntime, channel: Channel, sid_b: str
) -> tuple[str | None, str | None, str | None, list[LinkFrame]]:
    # Attempt both effects before the positive assertion, so the baseline
    # records both blocked lookup and absent real CANCEL.
    account: str | None = None
    lookup_refusal: str | None = None
    cancel_refusal: str | None = None
    try:
        account = runtime.signin_account(_B, sid_b)
    except RuntimeRefusedError as error:
        lookup_refusal = str(error)
    try:
        runtime.signin_cancel(_B, sid_b)
    except RuntimeRefusedError as error:
        cancel_refusal = str(error)
    await runtime._flush()
    delivered: list[LinkFrame] = []
    while not channel.sent.empty():
        delivered.append(channel.sent.get_nowait())
    return lookup_refusal, cancel_refusal, account, delivered


async def scenario(tmp_path: Path) -> None:
    async with asyncio.timeout(2):
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            runtime, retirer, channels, sessions = make_runtime(journal, clock)
            sid_a = signin_session_id_of(_A, _ACCOUNT_A, journal.tip)
            sid_b = signin_session_id_of(_B, ACCOUNT, journal.tip)
            debt_latched = False
            try:
                runtime.signin_start(sid_a, _A, _ACCOUNT_A)
                runtime.signin_start(sid_b, _B, ACCOUNT)
                await runtime._flush()
                for provider, sid, account in ((_A, sid_a, _ACCOUNT_A), (_B, sid_b, ACCOUNT)):
                    assert channels[provider].sent.get_nowait() == LinkFrame(
                        LinkVerb.SIGNIN_START, SignInStart(session_id=sid, account_id=account)
                    )
                    assert channels[provider].sent.empty()
                runtime.signin_event(sessions[_B], event(sid_b, ACCOUNT))
                assert runtime.check_signin_code(_B, sid_b, CODE) == ACCOUNT

                # Real owner callback failure latches admission; no flag is patched.
                runtime.signin_cancel(_A, sid_a)
                debt_latched = True
                await runtime._flush()
                assert retirer.calls == [(_A, sid_a)]
                assert channels[_A].sent.get_nowait() == LinkFrame(
                    LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=sid_a)
                )
                assert_admission_held(runtime, sid_b)
                assert_foreign_cleanup_refused(runtime, sid_b)
                assert retirer.calls == [(_A, sid_a)]
                assert channels[_B].sent.empty()
                before = runtime.signin_view(sid_b)
                assert before is not None
                assert before.state is SignInState.WAITING_USER

                assert await cleanup_b(runtime, channels[_B], sid_b) == (
                    None,
                    None,
                    ACCOUNT,
                    [LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=sid_b))],
                ), "existing B cleanup was blocked by A's admission debt"
                after = runtime.signin_view(sid_b)
                assert after is not None
                assert after.state is SignInState.CANCELLED
                assert retirer.calls == [(_A, sid_a), (_B, sid_b)]
                assert_admission_held(runtime, sid_b)
                with pytest.raises(RuntimeRefusedError, match=r"^SIGNIN_REFUSED$"):
                    runtime.signin_cancel(_B, sid_b)
            finally:
                if debt_latched:
                    with pytest.raises(
                        RuntimeRefusedError, match=r"^LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED$"
                    ):
                        await runtime.close()
                else:
                    await runtime.close()
                assert not runtime.available


def test_existing_provider_cleanup_survives_another_provider_retirement_debt(
    tmp_path: Path,
) -> None:
    asyncio.run(scenario(tmp_path))
