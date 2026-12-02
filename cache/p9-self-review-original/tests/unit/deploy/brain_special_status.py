# Existing deploy tests use namespace imports without a test package initializer.
# ruff: noqa: INP001
"""Original STATUS/admission consumers for the finite composed B6 fixture.

Binding, HELLO and code-identity inputs are explicit synthetic fixture DATA.
They prove no Core admission, installed vendor approval, account or sign-in.
The actual workers still use native UID/peer/FD/sealed-output/cleanup owners.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.cli_fixtures import expected_reason, load
from tests.unit.brain.fakecli import fixture_path
from tests.unit.deploy import brain_security_controls as security

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    AccountStatusReportV1,
    BrainReason,
    RunnerHello,
)
from trader_domain.clock import SystemClock
from trader_harness.supervisor.account_control import AccountStatusClient
from trader_harness.supervisor.attest_client import AttestCallClient, CallContext
from trader_harness.supervisor.attest_output import RunKind
from trader_harness.supervisor.invocation import _WorkPort
from trader_harness.supervisor.runner import AdmissionRefusal, BrainRunner, RunnerScope
from trader_safebox.attestd.helper_client import _encode
from trader_safebox.attestd.status_execution import HelperStatusExecution, StatusCodeIdentity
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    StatusBinding,
    encode_status_request,
    validate_status_binding,
)

if TYPE_CHECKING:
    from typing import Never

    from tests.unit.brain.cli_fixtures import Fixture

    from trader_domain.brain_wire import BrainCallRequest
    from trader_safebox import wire
    from trader_safebox.attestd.helper_client import HelperClient
    from trader_safebox.attestd.protocol import BoundCall
    from trader_safebox.attestd.slots import SlotPool
    from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileTable
    from trader_safebox.vault.clock import Clock

STATUS_SCENARIOS: Final = ("S11", "S25")
_NS_PER_MS: Final = 1_000_000
_SESSION: Final = "sgn_" + "1" * 26


def special_fixture(scenario: str) -> Fixture:
    """Load only the three original cells; never evaluate product output as oracle."""
    assert scenario in (*STATUS_SCENARIOS, "S16")
    fixture = load(fixture_path(ProviderId.CLAUDE_CLI, scenario))
    declared = expected_reason(scenario, ProviderId.CLAUDE_CLI)
    assert isinstance(declared, BrainReason)
    assert fixture.expect_reason == declared.value
    assert fixture.kind == ("model" if scenario == "S16" else "status")
    assert fixture.stop is None
    return fixture


@dataclass(frozen=True, slots=True)
class StatusCase:
    """Declared DATA only; native transport and IMAGE execution remain mandatory."""

    expected: Fixture
    profiles: ProfileTable
    home: Path
    check: AccountStatusCheckV1
    request: AccountStatusRequestV1
    binding: StatusBinding
    hello: RunnerHello
    public_canaries: dict[str, str] = field(default_factory=dict)
    probe_target: tuple[int, int] | None = None
    log_fd: int | None = None


def make_status_case(
    expected: Fixture,
    profiles: ProfileTable,
    home: Path,
    *,
    clock: Clock,
    boot_id: str,
    time_namespace: str,
) -> StatusCase:
    """Root supplies the actual fake profile/tree and actual native clock/domain.

    No authority-bearing Root/Core export or account file is fabricated here.
    These test DATA ports are never registered by production composition.
    """
    assert os.getresuid() == (0, 0, 0)
    assert expected.scenario in STATUS_SCENARIOS
    assert expected.kind == "status"
    profile = profiles.for_peer(1131)
    assert profile.provider == ProviderId.CLAUDE_CLI.value
    assert profile.tree_sha256 is not None
    assert profile.status_argv == ("auth", "status")
    assert home == Path("/home/ai/claude/accounts") / home.parent.name / "home"
    assert home.lstat().st_uid == profile.cli_uid
    assert home.lstat().st_mode & 0o777 == 0o700
    context = hashlib.sha256(
        b"B6-STATUS-explicit-fixture-DATA-v1\0"
        + expected.sha256.encode("ascii")
        + str(home).encode("utf-8")
    ).hexdigest()
    operation = hashlib.sha256(
        b"B6-STATUS-operation-DATA-v1\0" + context.encode("ascii")
    ).hexdigest()
    check = AccountStatusCheckV1(
        operation_version=1,
        account_id=home.parent.name,
        session_id=_SESSION,
        operation_id=operation,
        context_sha256=context,
    )
    request = AccountStatusRequestV1(
        check.account_id, check.session_id, check.operation_id, check.context_sha256
    )
    encode_status_request(request)
    issued = clock.monotonic_ns()
    nonce = expected.sha256[:32]
    binding = StatusBinding(
        profile.provider,
        profile.runner_uid,
        profile.cli_uid,
        request,
        issued,
        issued + FUNCTIONAL_JOURNAL_WAIT_MS * _NS_PER_MS,
        boot_id,
        time_namespace,
        nonce,
    )
    validate_status_binding(binding, profile, request)
    hello = RunnerHello(
        provider_id=ProviderId.CLAUDE_CLI,
        cli_version=profile.version,
        tree_sha256=profile.tree_sha256,
        start_nonce=nonce,
    )
    return StatusCase(expected, profiles, home, check, request, binding, hello)


def status_current(case: StatusCase, clock: Clock) -> None:
    """Only fixed synthetic input lifetime, never a production identity grant."""
    assert case.binding.issued_mono_ns <= clock.monotonic_ns() < case.binding.expires_mono_ns
    validate_status_binding(case.binding, case.profiles.for_peer(1131), case.request)


class FixtureStatusBindings:
    """Explicit fixture DATA supplied to the original STATUS account port."""

    def __init__(self, case: StatusCase, clock: Clock) -> None:
        self.case, self.clock = case, clock

    async def for_status(
        self,
        profile: LaunchProfile,
        account_id: str,
        core_signin_session_id: str,
        operation_id: str,
        context_sha256: str,
    ) -> StatusBinding:
        case = self.case
        status_current(case, self.clock)
        assert profile == case.profiles.for_peer(1131)
        assert (account_id, core_signin_session_id, operation_id, context_sha256) == (
            case.request.account_id,
            case.request.session_id,
            case.request.operation_id,
            case.request.context_sha256,
        )
        return case.binding

    async def revalidate_status(
        self, binding: StatusBinding, profile: LaunchProfile
    ) -> StatusBinding:
        status_current(self.case, self.clock)
        assert binding == self.case.binding
        assert profile == self.case.profiles.for_peer(1131)
        return binding


class FixtureStatusIdentity:
    """Synthetic measured-fake identity DATA; no authenticated Core HELLO claim."""

    def __init__(self, case: StatusCase, clock: Clock) -> None:
        self.case, self.clock = case, clock

    async def current(
        self, profile: LaunchProfile, request: AccountStatusRequestV1
    ) -> StatusCodeIdentity:
        status_current(self.case, self.clock)
        assert request == self.case.request
        assert profile == self.case.profiles.for_peer(1131)
        assert profile.tree_sha256 is not None
        return StatusCodeIdentity(
            profile.provider, profile.runner_uid, profile.version, profile.tree_sha256
        )

    async def revalidate(
        self, identity: StatusCodeIdentity, profile: LaunchProfile, request: AccountStatusRequestV1
    ) -> None:
        status_current(self.case, self.clock)
        assert request == self.case.request
        identity.check(profile)


class NoLegacyStatusCall:
    async def execute(self, _call: BoundCall) -> Never:
        raise AssertionError("correlated STATUS reached the legacy call.run backend")


class NoStatusAttestation:
    async def submit(self, _frame: wire.AttestFrame) -> bool:
        raise AssertionError("STATUS reached the SafeBox attestation receiver")


def status_backend(
    case: StatusCase, slots: SlotPool, helper: HelperClient, clock: Clock
) -> HelperStatusExecution:
    """UID1120 original execution owner; caller supplies its original pool/helper/clock."""
    assert os.getresuid() == (1120, 1120, 1120)
    return HelperStatusExecution(
        case.profiles,
        slots,
        helper,
        clock,
        accounts=FixtureStatusBindings(case, clock),
        identity=FixtureStatusIdentity(case, clock),
    )


async def status_runner(
    case: StatusCase, *, clock_reads: dict[str, int], ready: tuple[int, int, int] | None = None
) -> AccountStatusReportV1:
    """One original authenticated account.status exchange; never legacy call.run."""
    assert os.getresuid() == (1131, 1131, 1131)
    clock = SystemClock()
    spec = replace(CLAUDE_SPEC, tree_sha256=case.hello.tree_sha256)
    client = AccountStatusClient(
        case.hello,
        spec,
        clock,
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    await security.guarded_ready(ready)
    clock_reads["before_run_utc_ns"] = clock.now_utc_ns()
    report = await client.check(case.check)
    clock_reads["after_run_utc_ns"] = clock.now_utc_ns()
    assert (
        clock_reads["before_run_utc_ns"]
        <= report.observed_utc_ns
        <= clock_reads["after_run_utc_ns"]
    )
    assert report.reason == case.expected.expect_reason
    assert (report.signed_in, report.auth_method) == (
        (False, "none") if case.expected.scenario == "S11" else (True, "api_key")
    )
    return report


def status_helper_budget(case: StatusCase, raw: bytes, clock: Clock) -> int:
    """Validate the original start_status wire shape, then fresh remaining fixture time.

    Root retains its own real tree/HOME checks, actual IMAGE helper and STATUS
    post-run fence. This function supplies neither a Root policy nor authority.
    """
    status_current(case, clock)
    value: object = json.loads(raw)
    assert type(value) is dict
    expected = {
        "helper_mode": "CALL",
        "provider": "claude_cli",
        "kind": "STATUS",
        "system": "",
        "prompt": "",
        "schema_id": "",
        "schema": "",
        "helper_version": 2,
        "account_id": case.request.account_id,
        "context_ref": case.binding.context_ref,
        "context_sha256": case.request.context_sha256,
    }
    duration = value.get("timeout_ms")
    assert type(duration) is int
    assert value == {**expected, "timeout_ms": duration}
    assert raw == _encode({**expected, "timeout_ms": duration})
    profile = case.profiles.for_peer(1131)
    assert profile.outer_timeout_ms is not None
    assert profile.account_operation_timeout_ms is not None
    assert (
        0
        < duration
        <= min(
            profile.outer_timeout_ms,
            profile.account_operation_timeout_ms,
            FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    )
    return status_remaining_budget(case, clock, duration)


def status_remaining_budget(case: StatusCase, clock: Clock, ceiling_ms: int) -> int:
    """Fresh narrowing for Root's REQUIRED original status_timeout callback."""
    status_current(case, clock)
    profile = case.profiles.for_peer(1131)
    assert profile.outer_timeout_ms is not None
    assert profile.account_operation_timeout_ms is not None
    assert (
        0
        < ceiling_ms
        <= min(
            profile.outer_timeout_ms,
            profile.account_operation_timeout_ms,
            FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    )
    remaining = (case.binding.expires_mono_ns - clock.monotonic_ns()) // _NS_PER_MS
    assert remaining > 0
    return min(ceiling_ms, remaining)


async def run_model_refusal(
    request: BrainCallRequest,
    profile: LaunchProfile,
    home: Path,
    *,
    expected: Fixture,
    clock_reads: dict[str, int],
    execution_observation: dict[str, bool],
    ready: tuple[int, int, int] | None = None,
) -> AdmissionRefusal:
    """S16 reaches the original local admit gate with a real, unused native client.

    Root must additionally observe its listeners untouched and no CLI/IMAGE
    observation; this function never invents such kernel/process facts.
    """
    assert os.getresuid() == (1131, 1131, 1131)
    assert expected.scenario == "S16"
    assert expected.kind == "model"
    assert request.model_id == expected.model
    assert profile.provider == ProviderId.CLAUDE_CLI.value
    assert profile.tree_sha256 is not None
    clock = SystemClock()
    context = CallContext(
        ProviderId.CLAUDE_CLI,
        profile.runner_uid,
        "cal_" + "1" * 26,
        None,
        RunKind.FORECASTER,
        request,
        schema_json='{"type":"object"}',
    )
    client = AttestCallClient(
        context,
        clock,
        endpoint=Path("/run/brain/attestd.sock"),
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    runner = BrainRunner(
        RunnerScope(
            replace(CLAUDE_SPEC, tree_sha256=profile.tree_sha256), request.account_id, home
        ),
        clock,
        _WorkPort(client),
    )
    await security.guarded_ready(ready)
    clock_reads["before_run_utc_ns"] = clock.now_utc_ns()
    value = await runner.run(request, run_dir=Path("/run/brain/composed-b6"))
    clock_reads["after_run_utc_ns"] = clock.now_utc_ns()
    clock_reads["deadline_utc_ns"] = request.deadline_utc_ns
    execution_observation["client_execute_started"] = client._used
    assert not client._used
    assert not runner._in_flight
    assert isinstance(value, AdmissionRefusal)
    assert value.reason is BrainReason.MODEL_REJECTED
    assert value.reason == expected.expect_reason
    assert value.detail_code == "model_scope"
    return value
