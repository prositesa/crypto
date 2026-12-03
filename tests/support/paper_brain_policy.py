"""SERVICE POLICY TEST ONLY: deterministic external-brain functional composition.

The real Runtime/Admin/account/status-context/canary/journal/health fold runs.
RunnerChannel, peer UID, CLI status and lockdown report are modeled transport
inputs, NOT kernel, installation, SAFE_BOX, official-vendor or login evidence.
The release pin identifies this frozen fixture artifact only. Independent native
AF_UNIX/UID/installation/SAFE_BOX controls remain required by the full gate.
No production source, health fact, ProviderBook state or journal row is replaced.
"""

from __future__ import annotations

import asyncio
import hashlib
import secrets
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import brain_status_fixture as status_data
from trader.agent.brain.health import BrainJournalHealth
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import RUNNER_UID_OF, BrainJob, BrainRuntime
from trader.config.keys import AI_AAL_RECOVER_HOLD_S, AI_HEALTH_EVIDENCE_MAX_AGE_S
from trader.config.secret_scan import brain_output_has_secret
from trader.sys.service import brain_admin as admin
from trader_domain import brain_adminwire as aw
from trader_domain.ai_health import BoundAiHealth
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, request_id_of
from trader_domain.brain_records import AdminVerb, AiCallRecord, AiDispatchRecord, ProviderBookState
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    CallOutcome,
    CallPurpose,
    CallUsage,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    SignInEvent,
    SignInStart,
    SignInState,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, SystemClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    import pytest

    from trader.agent.brain.runtime import Session
    from trader.config.settings import Settings

_P = ProviderId.CLAUDE_CLI
_MODEL = "claude-sonnet-4-5"
_VERSION = "1.0.0-paper-policy"
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class _EchoBackend:
    """Existing trusted RunnerChannel seam, with an explicit deterministic canary.

    It neither emulates an OS process nor returns AI-health facts. Every result
    is a strict wire-model input consumed by the unchanged Runtime.
    """

    def __init__(self, runtime: BrainRuntime, clock: ManualClock) -> None:
        self.runtime, self.clock = runtime, clock
        self.sent: asyncio.Queue[LinkFrame] = asyncio.Queue()
        self.session: Session | None = None

    async def send(self, frame: LinkFrame) -> None:
        if frame.verb is not LinkVerb.PROBE_CANARY:
            self.sent.put_nowait(frame)
            return
        request = frame.body
        assert isinstance(request, BrainCallRequest)
        assert request.purpose is CallPurpose.PROBE
        assert request.output_schema_id == "brain.canary.v1"
        # Core already durably recorded dispatch before delivering to this seam.
        assert any(
            isinstance(entry.record, AiDispatchRecord)
            and entry.record.request_id == request.request_id
            for entry in self.runtime.journal.replay()
        )
        value = loads_strict(request.user_text.encode("ascii"))
        assert isinstance(value, dict)
        assert set(value) == {"echo"}
        assert isinstance(value["echo"], str)
        output = canonical_bytes({"ok": True, "echo": value["echo"]}).decode("ascii")
        now = self.clock.now_utc_ns()
        result = BrainCallResult(
            request_id=request.request_id,
            outcome=CallOutcome.OK,
            reason=None,
            detail_code=None,
            provider_id=_P,
            account_id=request.account_id,
            model=request.model_id,
            model_reported=request.model_id,
            cli_version=_VERSION,
            output_json=output,
            output_sha256=hashlib.sha256(output.encode("ascii")).hexdigest(),
            started_utc_ns=now,
            received_utc_ns=now,
            latency_ms=0,
            usage=CallUsage(
                input_tokens=None,
                cached_input_tokens=None,
                output_tokens=None,
                reasoning_tokens=None,
                cost_usd_estimate=None,
            ),
            exit_code=0,
            signal=None,
            stderr_sha256=hashlib.sha256(b"").hexdigest(),
            quota_until_utc_ns=None,
            lockdown_ok=True,  # Modeled POLICY input; explicitly NOT native OS evidence.
        )
        # Exercise strict wire parsing and the original canary/state/journal path.
        parsed = BrainCallResult.model_validate_json(result.model_dump_json(), strict=True)
        session = self.session
        assert session is not None
        receipt = self.runtime.receive(session, parsed)
        assert receipt is not None


async def _canary(backend: _EchoBackend, account: str) -> None:
    clock, runtime = backend.clock, backend.runtime
    cycle = cycle_id_of(clock.now_utc_ns() // NS_PER_MS)
    echo = "paper-service-policy-" + secrets.token_hex(8)
    request = BrainCallRequest(
        request_id=request_id_of(cycle, Role.FORECASTER, _P, 0),
        cycle_id=cycle,
        role=Role.FORECASTER,
        purpose=CallPurpose.PROBE,
        output_schema_id="brain.canary.v1",
        pack_sha256=None,
        pack_ref=None,
        system_text="",
        user_text=canonical_bytes({"echo": echo}).decode("ascii"),
        model_id=_MODEL,
        account_id=account,
        deadline_utc_ns=clock.now_utc_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
    )
    job = BrainJob(_P, request, None, None, 0, 0, None, echo)
    async with asyncio.timeout(_WAIT_S):
        receipt = await runtime.submit(job)
    assert receipt.result.outcome is CallOutcome.OK
    assert receipt.result.output_json is not None
    assert loads_strict(receipt.result.output_json.encode("ascii")) == {"ok": True, "echo": echo}
    assert any(
        isinstance(entry.record, AiCallRecord) and entry.record.request_id == request.request_id
        for entry in runtime.journal.replay()
    )
    state = runtime.book.state_record(_P, account)
    assert state is not None
    assert state.state is ProviderBookState.OK


async def _account(
    owner: status_data.StatusOwnerData, backend: _EchoBackend, artifact_sha256: str
) -> str:
    runtime = owner.runtime
    # The UID is modeled at this composition seam, not read from SO_PEERCRED.
    session = runtime.attach(
        RUNNER_UID_OF[_P],
        RunnerHello(
            provider_id=_P,
            cli_version=_VERSION,
            tree_sha256=artifact_sha256,
            start_nonce=secrets.token_hex(16),
        ),
        backend,
    )
    backend.session = session
    account = status_data._applied(
        owner.controller.handle(status_data._action(AdminVerb.ACCOUNT_ADD))
    ).account_id
    assert account is not None
    status_data._applied(
        owner.controller.handle(status_data._action(AdminVerb.ACCOUNT_ACTIVATE, account=account))
    )
    enabled = owner.controller.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="paper-policy-enable",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="paper-policy-functional-fixture",
            provider_id=_P,
            if_settings_sha256=owner.controller._files.current_digest,
            changes=(),
        )
    )
    assert isinstance(enabled, aw.AdminStateV2)
    assert enabled.state == "APPLIED"
    started = status_data._applied(
        owner.controller.handle(status_data._action(AdminVerb.SIGNIN_START, account=account))
    )
    sid = started.session_id
    assert sid is not None
    await runtime._flush()
    async with asyncio.timeout(_WAIT_S):
        frame = await backend.sent.get()
    assert frame.verb is LinkVerb.SIGNIN_START
    assert isinstance(frame.body, SignInStart)
    assert (frame.body.session_id, frame.body.account_id) == (sid, account)
    # Existing actual file/status-receipt transaction over modeled runner input.
    await owner.report_current(session, sid, account, backend)
    runtime.signin_event(
        session,
        SignInEvent(
            session_id=sid,
            provider_id=_P,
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
    return account


@contextmanager
def _fixture_files(parent: Path) -> Iterator[tuple[Path, str]]:
    """Synchronous fixture setup/cleanup, outside any service operation deadline."""
    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="paper-brain-policy-", dir=parent) as temporary:
        root = Path(temporary)
        (root / "journal").mkdir(mode=0o700)
        yield root, hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


@asynccontextmanager
async def healthy_external_brain(
    parent: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[BoundAiHealth]:
    """Actual canary/health policy; ManualClock belongs ONLY to this modeled brain.

    Advance its configured recover hold after the real canary. Its original
    evidence age still applies. Service/public-market clocks and limits remain
    unchanged. No journal, provider-success or AiHealthPort.facts is patched.
    """
    with _fixture_files(parent) as (root, artifact_sha256):
        directory = root / "journal"
        clock = ManualClock(SystemClock().now_utc_ns())
        policy, models = admin.snapshot(settings)
        models[_P, "forecaster"] = _MODEL
        spec = replace(CLAUDE_SPEC, version_pin=_VERSION, tree_sha256=artifact_sha256)
        with (
            monkeypatch.context() as patch,
            BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal,
        ):
            context_root = status_data.provision_owned_status_files(root, patch)
            runtime = BrainRuntime(
                journal,
                clock,
                policy,
                {_P: spec},
                models,
                prompt_guard=lambda _text: False,
                output_guard=brain_output_has_secret,
                charter_hash=None,
            )
            async with status_data.owned_runtime(runtime, context_root, root) as owner:
                backend = _EchoBackend(runtime, clock)
                account = await _account(owner, backend, artifact_sha256)
                health = BrainJournalHealth(
                    journal,
                    clock,
                    evidence_max_age_ns=settings.get(AI_HEALTH_EVIDENCE_MAX_AGE_S) * NS_PER_S,
                    recover_hold_ns=settings.get(AI_AAL_RECOVER_HOLD_S) * NS_PER_S,
                )
                assert health.facts().ai_available is False
                await runtime.start()
                await _canary(backend, account)
                hold = settings.get(AI_AAL_RECOVER_HOLD_S) * NS_PER_S
                if hold:
                    assert health.facts().ai_available is False
                clock.advance_ns(hold)
                facts = health.facts()
                assert facts.ai_available is True
                assert facts.malformed_ai_response is False
                bound = BoundAiHealth()
                bound.bind(health)
                yield bound
