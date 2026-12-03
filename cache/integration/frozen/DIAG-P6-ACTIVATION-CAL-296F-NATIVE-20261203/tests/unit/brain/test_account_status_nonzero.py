"""STATUS projection DATA regression; never native peer, account or execution proof."""

from __future__ import annotations

import hashlib
from dataclasses import replace

import pytest

from tests.unit.brain.cli_fixtures import load
from tests.unit.brain.fakecli import fixture_path
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    AccountStatusCheckV2,
    BrainReason,
    RunnerHello,
)
from trader_domain.clock import ManualClock
from trader_harness.supervisor.account_control import AccountStatusClient

_ACCOUNT = "acc_" + "0" * 26
_TREE = hashlib.sha256(b"synthetic STATUS projection DATA").hexdigest()


def _project(
    scenario: str, *, current: bool, wait_status: int, output_stop: str | None = None
) -> tuple[BrainReason | None, bool | None, str | None]:
    fixture = load(fixture_path(ProviderId.CLAUDE_CLI, scenario))
    hello = RunnerHello(
        provider_id=ProviderId.CLAUDE_CLI,
        cli_version=CLAUDE_SPEC.version_pin,
        tree_sha256=_TREE,
        start_nonce="a" * 32,
    )
    client = AccountStatusClient(
        hello,
        replace(CLAUDE_SPEC, tree_sha256=_TREE),
        ManualClock(1_800_000_000_000_000_000),
        frame_timeout_ms=1000,
        cancel_timeout_ms=1000,
    )
    row: dict[str, object] = {
        "type": "account.status.output",
        "terminal": {"reason": "EXITED", "wait_status": wait_status},
        "output_stop": output_stop,
    }
    # A private projection unit consumes declared DATA; only check() can prove
    # peer/FD/digest/terminal/EOF. No native report is claimed by this helper.
    if current:
        current_check = AccountStatusCheckV2(
            operation_version=2,
            account_id=_ACCOUNT,
            operation_id="2" * 64,
            context_sha256="3" * 64,
        )
        current_result = client._current_report(
            row, fixture.stdout.encode("utf-8"), fixture.stderr.encode("utf-8"), current_check
        )
        return current_result.reason, current_result.signed_in, current_result.auth_method
    check = AccountStatusCheckV1(
        operation_version=1,
        account_id=_ACCOUNT,
        session_id="sgn_" + "1" * 26,
        operation_id="2" * 64,
        context_sha256="3" * 64,
    )
    result = client._report(
        row, fixture.stdout.encode("utf-8"), fixture.stderr.encode("utf-8"), check
    )
    return result.reason, result.signed_in, result.auth_method


@pytest.mark.parametrize("current", [False, True])
def test_captured_signed_out_status_exit1_retains_its_negative_state(current: bool) -> None:
    assert _project("S11", current=current, wait_status=1 << 8) == (
        BrainReason.NOT_SIGNED_IN,
        False,
        "none",
    )


@pytest.mark.parametrize("current", [False, True])
def test_nonzero_status_cannot_promote_signed_in_success(current: bool) -> None:
    assert _project("K01", current=current, wait_status=1 << 8) == (
        BrainReason.CLI_ERROR,
        None,
        None,
    )


@pytest.mark.parametrize("wait_status", [4, 15, 127])
@pytest.mark.parametrize("current", [False, True])
def test_signal_or_stopped_status_output_cannot_be_a_signed_out_observation(
    wait_status: int,
    current: bool,
) -> None:
    assert _project("S11", current=current, wait_status=wait_status) == (
        BrainReason.CLI_ERROR,
        None,
        None,
    )


@pytest.mark.parametrize("output_stop", ["CANCELLED", "TIMEOUT", "OUTPUT_LIMIT"])
@pytest.mark.parametrize("current", [False, True])
def test_stopped_owner_result_does_not_project_account_state(
    output_stop: str, current: bool
) -> None:
    assert _project("S11", current=current, wait_status=1 << 8, output_stop=output_stop) == (
        BrainReason.CLI_ERROR,
        None,
        None,
    )


@pytest.mark.parametrize("current", [False, True])
def test_api_method_refusal_remains_a_denial(current: bool) -> None:
    assert _project("S25", current=current, wait_status=0) == (
        BrainReason.AUTH_METHOD_REFUSED,
        True,
        "api_key",
    )
