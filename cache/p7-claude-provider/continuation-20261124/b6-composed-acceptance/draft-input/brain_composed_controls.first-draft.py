"""Original B6 lower-chain fixture for an already owned IMAGE role namespace.

This file has no Root entry, process launcher, endpoint creation or cleanup owner.
The original closed role/courier must retain those responsibilities. Its workers
call the three functions below as actual UID1131, UID1120 and Root respectively.
The account/charter are explicitly fixture DATA; no Core/SF1/vendor approval,
attested answer, provider sign-in or whole B6 acceptance follows from this case.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from deploy.router import brain_root_policy as image_policy
from deploy.router import brain_spawn_helper as image

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.cli_fixtures import load
from tests.unit.brain.fakecli import fixture_path, read_observation, write_fake
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CLAUDE_SPEC, render_argv, render_env
from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainReason, CallOutcome
from trader_domain.clock import SystemClock
from trader_harness.supervisor.attest_client import AttestCallClient, CallContext, encode_call_payload
from trader_harness.supervisor.attest_output import RunKind
from trader_harness.supervisor.runner import AdmissionRefusal, BrainRunner, RunnerScope
from trader_safebox.attestd.execution import AccountBinding, HelperExecution
from trader_safebox.attestd.helper_client import HELPER_SOCKET, HelperClient, _request
from trader_safebox.attestd.protocol import BoundCall, bind_call, decode_call, encode_call
from trader_safebox.attestd.render import RenderedPrompt, render_prompt
from trader_safebox.attestd.runtime import LISTEN_PATH, relisten
from trader_safebox.attestd.server import AttestServer
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.vault.clock import SystemClock as SafeBoxClock

if TYPE_CHECKING:
    import socket

    from trader_safebox import wire
    from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileTable


@dataclass(frozen=True, slots=True)
class CorpusCase:
    """Exact first two call cells; no arbitrary execution or mutable request knobs."""

    scenario: str
    request: BrainCallRequest
    context: CallContext
    call: BoundCall
    profiles: ProfileTable
    binding: AccountBinding
    rendered: RenderedPrompt
    observation: Path
    tree: Path


def prepare_case(
    scenario: str,
    request: BrainCallRequest,
    profiles: ProfileTable,
    home: Path,
    observation: Path,
    *,
    charter: bytes,
) -> CorpusCase:
    """Root stages only the original fake in its ALREADY owned fixed test namespace.

    The role owner supplies a native request with a fresh real-clock deadline and
    synthetic account metadata. No default deadline or all-zero authority hash is
    manufactured here. Its source archive must contain the original driver/corpus.
    """
    assert os.getresuid() == (0, 0, 0)
    assert scenario in {"S01", "S09"}
    account = request.account_id
    expected_home = Path("/home/ai/claude/accounts") / account / "home"
    assert home == expected_home
    assert home.is_dir() and home.lstat().st_uid == 1101
    assert home.lstat().st_mode & 0o777 == 0o700
    assert not observation.exists()
    assert observation.parent.is_dir() and observation.parent.lstat().st_uid == 1101
    base = profiles.listed_peer(1131)
    tree = Path("/data/bin/claude_cli") / base.version
    binary_dir = tree / "bin"
    assert binary_dir.is_dir() and not any(binary_dir.iterdir())
    launcher = write_fake(binary_dir, ProviderId.CLAUDE_CLI, scenario, observe=observation)
    # The genuine immutable-tree algorithm measures the fixture's actual bytes;
    # this pin is local test DATA and never enters the vendor approval table.
    for path in binary_dir.iterdir():
        path.chmod(0o555 if path == launcher else 0o444)
    pin = image_policy.tree_sha256(tree)
    profile = replace(base, binary=str(launcher), tree_sha256=pin)
    table = replace(
        profiles,
        profiles=tuple(profile if row.provider == base.provider else row for row in profiles.profiles),
    )
    table.__post_init__()
    assert profile.outer_timeout_ms is not None
    assert request.deadline_utc_ns > SystemClock().now_utc_ns()
    context = CallContext(
        ProviderId.CLAUDE_CLI,
        profile.runner_uid,
        "cal_" + "1" * 26,
        None,
        RunKind.FORECASTER,
        request,
        schema_json='{"type":"object"}',
    )
    call = bind_call(
        decode_call(encode_call_payload(context, request)), peer_uid=1131, profiles=table
    )
    rendered = render_prompt(call, charter.decode("utf-8"))
    payload_hash = hashlib.sha256(encode_call(call.request)).hexdigest()
    # This is the hash of exact synthetic fixture DATA, not a Core journal claim.
    context_hash = hashlib.sha256(
        b"B6-composed-synthetic-account-context-v1\0" + payload_hash.encode("ascii")
    ).hexdigest()
    binding = AccountBinding(
        account,
        profile.provider,
        profile.cli_uid,
        str(home),
        f"calls/{call.request.call_id}.{payload_hash}.json",
        context_hash,
    )
    # Reuse the actual external-wire validator before workers are started.
    _request(call, rendered, binding)
    return CorpusCase(scenario, request, context, call, table, binding, rendered, observation, tree)


class FixtureAccounts:
    """Explicit test DATA boundary; it is never installed as the production Core reader."""

    def __init__(self, case: CorpusCase) -> None:
        self.case = case

    async def bind(self, _profile: LaunchProfile, _account_id: str) -> AccountBinding:
        raise AssertionError("this case must never sign in or select an account")

    async def for_call(self, call: BoundCall) -> AccountBinding:
        assert call == self.case.call
        return self.case.binding

    async def revalidate(
        self, binding: AccountBinding, profile: LaunchProfile, *, call: BoundCall | None = None
    ) -> AccountBinding:
        assert call == self.case.call and profile == self.case.call.profile
        assert binding == self.case.binding
        return binding


class FixtureCharter:
    def __init__(self, case: CorpusCase) -> None:
        self.case = case

    async def charter_core(self) -> bytes:
        return self.case.rendered.charter_core


class NoAttestation:
    """A FORECASTER cell must never manufacture a successful SafeBox ACK."""

    async def submit(self, _frame: wire.AttestFrame) -> bool:
        raise AssertionError("non-attested case reached the attestation receiver")


async def attestd_worker(
    case: CorpusCase, listener: socket.socket, *, ready: asyncio.Event, finished: asyncio.Event
) -> None:
    """Original UID1120 worker; real peer, pool, drain, sealed output and helper client.

    The original role owns worker launch/stop and both Events. No start_call,
    receive-descriptor, drainer, classifier, clock or peer check is replaced.
    """
    assert os.getresuid() == (1120, 1120, 1120)
    assert listener.getsockname() == str(LISTEN_PATH)
    listener.setblocking(False)
    await relisten(listener, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    clock = SafeBoxClock()
    helper = HelperClient(
        clock,
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        cleanup_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    slots = SlotPool(case.profiles)
    execution = HelperExecution(
        case.profiles,
        helper,
        clock,
        charter=FixtureCharter(case),
        accounts=FixtureAccounts(case),
    )
    server = AttestServer(
        case.profiles,
        slots,
        execution=execution,
        attestation=NoAttestation(),
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    endpoint = await server.start(listener)
    try:
        ready.set()
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await finished.wait()
        # Owner signals only AFTER the runner exchange and helper receipt finish.
        assert slots.snapshot().total == 0
    finally:
        endpoint.close()
        await endpoint.wait_closed()
        helper.close_identity()


async def runner_worker(case: CorpusCase) -> BrainCallResult | AdmissionRefusal:
    """Original UID1131 BrainRunner with its real one-use authenticated client."""
    assert os.getresuid() == (1131, 1131, 1131)
    spec = replace(CLAUDE_SPEC, tree_sha256=case.call.profile.tree_sha256)
    clock = SystemClock()
    client = AttestCallClient(
        case.context,
        clock,
        endpoint=LISTEN_PATH,
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    runner = BrainRunner(RunnerScope(spec, case.request.account_id, Path(case.binding.home)), clock, client)
    result = await runner.run(case.request, run_dir=Path("/run/brain/composed-b6"))
    expected = load(fixture_path(ProviderId.CLAUDE_CLI, case.scenario))
    assert isinstance(result, BrainCallResult)
    if case.scenario == "S01":
        assert result.outcome is CallOutcome.OK
        assert result.output_json == expected.expect_output_json
        assert result.exit_code == expected.exit_code == 0
        assert result.reason is None and result.lockdown_ok
    else:
        assert result.outcome is CallOutcome.ABSTAIN
        assert result.reason is BrainReason.LOCKDOWN_VIOLATION
        assert result.output_json is None and not result.lockdown_ok
    assert not runner._in_flight
    return result


@dataclass(frozen=True, slots=True)
class CorpusPolicy:
    """Original IMAGE synthetic-kernel fixture policy, never SF1 or vendor approval.

    This reuses the existing root-fixture policy seam. The only accepted request
    is the actual helper-client encoding of this exact non-attested corpus call.
    """

    case: CorpusCase
    protocol_version: int = 1

    def resolve(self, data: bytes) -> image.Launch:
        case = self.case
        assert data == _request(case.call, case.rendered, case.binding)
        profile = case.call.profile
        return image.Launch(
            profile.provider,
            profile.cli_uid,
            Path(profile.binary),
            Path(case.binding.home),
            profile.tree_sha256,
            profile.outer_timeout_ms,
            kind=case.call.request.kind.value,
            model=case.call.request.model,
            system=case.rendered.system,
            prompt=case.rendered.prompt,
            schema=case.rendered.schema or b"",
            protocol_version=1,
        )

    def verify_tree(self, launch: image.Launch) -> None:
        assert image_policy.tree_sha256(self.case.tree) == launch.tree_sha256

    def render(self, launch: image.Launch, paths: image.RunPaths) -> image.Invocation:
        assert launch.timeout_ms is not None
        arguments = render_argv(
            CLAUDE_SPEC,
            {
                "schema_json": launch.schema.decode("ascii"),
                "model": launch.model,
                "system_file": str(paths.inputs / "system.txt"),
            },
        )
        environment = render_env(
            CLAUDE_SPEC,
            {
                "home": str(launch.home),
                "tmp": str(paths.temporary),
                "api_timeout_ms": str(max(1, launch.timeout_ms - 2000)),
            },
        )
        return image.Invocation(arguments, environment, launch.system, launch.prompt, launch.schema)


def helper_connection(case: CorpusCase, connection: socket.socket, *, run_root: Path) -> image.Exit:
    """One connection on the original role-owned helper listener; no new Root entry."""
    assert os.getresuid() == (0, 0, 0)
    assert connection.getsockname() == str(HELPER_SOCKET)
    result = image.serve_connection(
        connection,
        policy=CorpusPolicy(case),
        clock=SystemClock(),
        run_root=run_root,
        request_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert isinstance(result, image.Exit)
    assert result.cleanup == "COMPLETE" and result.protocol_version == 1
    assert not any(run_root.iterdir())
    seen = read_observation(case.observation)
    assert seen["scenario"] == case.scenario
    assert seen["fds"] == [0, 1, 2]
    assert seen["cwd_empty"] is True
    assert seen["pid"] == seen["pgid"] == seen["sid"]
    assert seen["env_names"] == sorted(dict(render_env(CLAUDE_SPEC, {
        "home": case.binding.home,
        "tmp": "unused-name-only",
        "api_timeout_ms": "unused-name-only",
    })))
    return result
