"""B6 coordinator controls with an explicit fake port, not a CLI/attestd runtime claim."""

import ast
import asyncio
import dataclasses
from collections.abc import Mapping
from pathlib import Path
from typing import Final, cast

import pytest
from pydantic import ValidationError

from tests.unit.brain.test_wire import ACCOUNT, STARTED_NS, call_request, ok_result
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CLAUDE_SPEC, GROK_SPEC, ProviderSpec
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    ManagementCallRequest,
)
from trader_domain.clock import ManualClock
from trader_harness.supervisor import runner
from trader_harness.supervisor.runner import AdmissionRefusal, BrainRunner, RunnerScope

RUN: Final = Path("/runs/one")
HOME: Final = Path("/accounts/one")
PINNED: Final = dataclasses.replace(CLAUDE_SPEC, tree_sha256="a" * 64)
OTHER_ACCOUNT: Final = "acc_" + "0" * 26
FOUR_SECONDS: Final = 4_000_000_000


class FakePort:
    """Only unit-test data; its typed result proves no observed CLI or attestation."""

    def __init__(self, clock: ManualClock, changes: Mapping[str, object] | None = None) -> None:
        self.clock = clock
        self.changes = dict(changes or {})
        self.calls: list[BrainCallRequest | ManagementCallRequest] = []

    async def execute(self, request: BrainCallRequest | ManagementCallRequest) -> BrainCallResult:
        self.calls.append(request)
        self.clock.advance_ns(FOUR_SECONDS)
        fields: dict[str, object] = {
            "request_id": request.request_id,
            "account_id": request.account_id,
            "model": request.model_id,
            "started_utc_ns": STARTED_NS,
            "received_utc_ns": self.clock.now_utc_ns(),
        }
        fields.update(self.changes)
        return ok_result(**fields)


def _coordinator(
    clock: ManualClock, port: FakePort | None, spec: ProviderSpec = PINNED
) -> BrainRunner:
    return BrainRunner(RunnerScope(spec, ACCOUNT, HOME), clock, port)


def _reason(value: BrainCallResult | AdmissionRefusal, reason: BrainReason, code: str) -> None:
    assert isinstance(value, AdmissionRefusal)
    assert (value.reason, value.detail_code) == (reason, code)


def test_one_native_request_reaches_the_port_once_without_execution_overrides() -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    request = call_request()
    result = asyncio.run(_coordinator(clock, port).run(request, run_dir=RUN))
    assert isinstance(result, BrainCallResult)
    assert result.outcome is CallOutcome.OK
    assert result.request_id == request.request_id
    assert port.calls == [request]
    assert port.calls[0] is not request  # independently validated snapshot


def test_missing_backend_refuses_instead_of_simulating_a_result() -> None:
    clock = ManualClock(STARTED_NS)
    _reason(
        asyncio.run(_coordinator(clock, None).run(call_request(), run_dir=RUN)),
        BrainReason.DISABLED,
        "execution_unavailable",
    )


@pytest.mark.parametrize("tree", [None, "", "g" * 64, "a" * 63])
def test_no_call_without_an_explicit_tree_pin(tree: str | None) -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    spec = dataclasses.replace(PINNED, tree_sha256=tree)
    _reason(
        asyncio.run(_coordinator(clock, port, spec).run(call_request(), run_dir=RUN)),
        BrainReason.DISABLED,
        "tree_unpinned",
    )
    assert port.calls == []


@pytest.mark.parametrize(
    ("changes", "reason", "code"),
    [
        ({"account_id": OTHER_ACCOUNT}, BrainReason.DISABLED, "account_scope"),
        ({"model_id": "grok-4.7"}, BrainReason.MODEL_REJECTED, "model_scope"),
        ({"deadline_utc_ns": STARTED_NS}, BrainReason.DEADLINE_TOO_SHORT, "deadline"),
        ({"deadline_utc_ns": STARTED_NS - 1}, BrainReason.DEADLINE_TOO_SHORT, "deadline"),
        (
            {"deadline_utc_ns": STARTED_NS + 10_000_000_000},
            BrainReason.DEADLINE_TOO_SHORT,
            "api_timeout_margin",
        ),
    ],
)
def test_admission_refuses_without_calling_the_port(
    changes: dict[str, object], reason: BrainReason, code: str
) -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    _reason(
        asyncio.run(_coordinator(clock, port).run(call_request(**changes), run_dir=RUN)),
        reason,
        code,
    )
    assert port.calls == []


@pytest.mark.parametrize(
    "text", ["tvk1:not-a-key", "-----BEGIN PRIVATE KEY-----", "a" * 64, "A+/=" * 16]
)
@pytest.mark.parametrize("field", ["system_text", "user_text"])
def test_secret_shaped_prompt_is_never_sent(text: str, field: str) -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    _reason(
        asyncio.run(_coordinator(clock, port).run(call_request(**{field: text}), run_dir=RUN)),
        BrainReason.SECRET_IN_PROMPT,
        "secret_in_prompt",
    )
    assert port.calls == []


def test_preflight_counts_utf8_and_both_known_prompt_operands() -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    spec = dataclasses.replace(PINNED, prompt_max_bytes=10)
    request = call_request(system_text="é" * 3, user_text="é" * 3)
    _reason(
        asyncio.run(_coordinator(clock, port, spec).run(request, run_dir=RUN)),
        BrainReason.PROMPT_TOO_LARGE,
        "known_prompt_limit",
    )
    assert port.calls == []


@pytest.mark.parametrize("known_bytes", [126_976, 126_977])
def test_argv_preflight_refuses_the_known_lower_bound_at_pc2_limit(known_bytes: int) -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    spec = dataclasses.replace(GROK_SPEC, tree_sha256="a" * 64)
    request = call_request(
        model_id="grok-4.7",
        system_text="x " * 16_000,
        user_text="y " * ((known_bytes - 32_000) // 2) + ("y" if known_bytes % 2 else ""),
    )
    _reason(
        asyncio.run(_coordinator(clock, port, spec).run(request, run_dir=RUN)),
        BrainReason.PROMPT_TOO_LARGE,
        "known_prompt_limit",
    )
    assert port.calls == []


def test_bad_environment_refuses_before_the_port() -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    spec = dataclasses.replace(PINNED, env_required=(*PINNED.env_required, ("XAI_API_KEY", "x")))
    _reason(
        asyncio.run(_coordinator(clock, port, spec).run(call_request(), run_dir=RUN)),
        BrainReason.DISABLED,
        "environment",
    )
    assert port.calls == []


@pytest.mark.parametrize(
    ("changes", "reason", "code"),
    [
        ({"request_id": "req_" + "0" * 26}, BrainReason.INVALID_OUTPUT, "response_scope"),
        ({"account_id": OTHER_ACCOUNT}, BrainReason.INVALID_OUTPUT, "response_scope"),
        ({"provider_id": ProviderId.GROK_CLI}, BrainReason.INVALID_OUTPUT, "response_scope"),
        ({"model": "claude-opus-5-5"}, BrainReason.INVALID_OUTPUT, "response_scope"),
        ({"cli_version": "2.1.300"}, BrainReason.VERSION_MISMATCH, "response_version"),
        ({"model_reported": "grok-4.7"}, BrainReason.MODEL_REJECTED, "reported_model_scope"),
        ({"started_utc_ns": STARTED_NS - 1}, BrainReason.STALE_RESPONSE, "response_time"),
        (
            {"received_utc_ns": STARTED_NS + FOUR_SECONDS + 1},
            BrainReason.STALE_RESPONSE,
            "response_time",
        ),
        ({"received_utc_ns": STARTED_NS + 151_000_000_000}, BrainReason.LATE, "response_late"),
    ],
)
def test_a_valid_wire_result_still_has_to_correlate_to_this_call(
    changes: dict[str, object], reason: BrainReason, code: str
) -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock, changes)
    _reason(asyncio.run(_coordinator(clock, port).run(call_request(), run_dir=RUN)), reason, code)
    assert len(port.calls) == 1


def test_an_invalid_constructed_wire_result_is_revalidated() -> None:
    class CorruptPort(FakePort):
        async def execute(
            self, request: BrainCallRequest | ManagementCallRequest
        ) -> BrainCallResult:
            valid = await super().execute(request)
            fields = valid.model_dump()
            fields["lockdown_ok"] = False
            return BrainCallResult.model_construct(**fields)

    clock = ManualClock(STARTED_NS)
    port = CorruptPort(clock)
    _reason(
        asyncio.run(_coordinator(clock, port).run(call_request(), run_dir=RUN)),
        BrainReason.INVALID_OUTPUT,
        "result_invalid",
    )
    assert len(port.calls) == 1


def test_invalid_native_request_is_revalidated_before_the_port() -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    fields = call_request().model_dump()
    fields["user_text"] = "bad\x00prompt"
    request = BrainCallRequest.model_construct(**fields)
    _reason(
        asyncio.run(_coordinator(clock, port).run(request, run_dir=RUN)),
        BrainReason.INVALID_OUTPUT,
        "request_invalid",
    )
    assert port.calls == []


def test_foreign_request_objects_are_not_accepted_by_shape() -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    _reason(
        asyncio.run(_coordinator(clock, port).run(cast("BrainCallRequest", object()), run_dir=RUN)),
        BrainReason.INVALID_OUTPUT,
        "request_type",
    )
    assert port.calls == []


def test_port_failure_has_no_retry_or_exception_text() -> None:
    class FailingPort(FakePort):
        async def execute(
            self, request: BrainCallRequest | ManagementCallRequest
        ) -> BrainCallResult:
            self.calls.append(request)
            raise RuntimeError("sensitive fake failure text")

    clock = ManualClock(STARTED_NS)
    port = FailingPort(clock)
    result = asyncio.run(_coordinator(clock, port).run(call_request(), run_dir=RUN))
    _reason(result, BrainReason.CLI_ERROR, "execution_failed")
    assert "sensitive" not in repr(result)
    assert len(port.calls) == 1


@pytest.mark.parametrize(
    "reason",
    [
        BrainReason.QUOTA_EXHAUSTED,
        BrainReason.NOT_SIGNED_IN,
        BrainReason.ACCOUNT_BLOCKED,
        BrainReason.LOCKDOWN_VIOLATION,
    ],
)
def test_typed_abstentions_are_preserved_without_retry_or_account_switch(
    reason: BrainReason,
) -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(
        clock,
        {
            "outcome": CallOutcome.ABSTAIN,
            "reason": reason,
            "output_json": None,
            "output_sha256": None,
            "lockdown_ok": reason is not BrainReason.LOCKDOWN_VIOLATION,
        },
    )
    coordinator = _coordinator(clock, port)
    result = asyncio.run(coordinator.run(call_request(), run_dir=RUN))
    assert isinstance(result, BrainCallResult)
    assert result.reason is reason
    assert result.account_id == coordinator.scope.account_id == ACCOUNT
    assert result.lockdown_ok is (reason is not BrainReason.LOCKDOWN_VIOLATION)
    assert len(port.calls) == 1


def test_monotonic_elapsed_time_cannot_be_hidden_by_a_wall_clock_step() -> None:
    class SlowPort(FakePort):
        async def execute(
            self, request: BrainCallRequest | ManagementCallRequest
        ) -> BrainCallResult:
            self.calls.append(request)
            self.clock.advance_ns(160_000_000_000)
            self.clock.step_utc_ns(-156_000_000_000)
            return ok_result()

    clock = ManualClock(STARTED_NS)
    port = SlowPort(clock)
    _reason(
        asyncio.run(_coordinator(clock, port).run(call_request(), run_dir=RUN)),
        BrainReason.LATE,
        "response_late",
    )
    assert len(port.calls) == 1


def test_local_in_flight_refusal_does_not_switch_accounts_and_releases_afterwards() -> None:
    async def exercise() -> None:
        clock = ManualClock(STARTED_NS)
        entered = asyncio.Event()
        release = asyncio.Event()

        class WaitingPort(FakePort):
            async def execute(
                self, request: BrainCallRequest | ManagementCallRequest
            ) -> BrainCallResult:
                entered.set()
                await release.wait()
                return await super().execute(request)

        port = WaitingPort(clock)
        coordinator = _coordinator(clock, port)
        request = call_request()
        pending = asyncio.create_task(coordinator.run(request, run_dir=RUN))
        await entered.wait()
        _reason(
            await coordinator.run(request, run_dir=RUN), BrainReason.SLOT_BUSY, "local_in_flight"
        )
        release.set()
        assert isinstance(await pending, BrainCallResult)
        assert coordinator.scope.account_id == ACCOUNT
        _reason(
            await coordinator.run(call_request(account_id=OTHER_ACCOUNT), run_dir=RUN),
            BrainReason.DISABLED,
            "account_scope",
        )
        assert len(port.calls) == 1

    asyncio.run(exercise())


def test_scope_is_frozen_and_the_component_installs_no_process_or_network_backend() -> None:
    scope = RunnerScope(PINNED, ACCOUNT, HOME)
    with pytest.raises(dataclasses.FrozenInstanceError):
        scope.account_id = OTHER_ACCOUNT  # type: ignore[misc]
    with pytest.raises(ValidationError):
        RunnerScope(PINNED, "invalid", HOME)
    tree = ast.parse(Path(runner.__file__).read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            modules.add(node.module)
    assert not modules & {"subprocess", "multiprocessing", "socket", "ssl", "pty", "asyncio"}
