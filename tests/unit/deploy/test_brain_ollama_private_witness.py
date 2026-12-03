# ruff: noqa: INP001 -- Same standalone test namespace as the original native owner tests.
"""Private prebirth/source-binding controls; no vendor, readiness or public lease."""

import pytest
from deploy.router import brain_cli_install as install
from deploy.router import brain_ollama_private_witness as witness
from deploy.router import brain_runtime_policy as runtime_policy
from deploy.router import supervisor as kernel
from scripts import linux_cli_install_control as original


def _factory() -> witness.PrivateCpuWitness:
    return witness.PrivateCpuWitness(
        install._Run(), kernel.NativeClock(), runtime_policy.defaults()
    )


def test_prebirth_retains_actual_run_clock_and_policy_without_io() -> None:
    state = install._Run()
    clock = kernel.NativeClock()
    policy = runtime_policy.defaults()
    factory = witness.PrivateCpuWitness(state, clock, policy)
    assert factory.state is state
    assert factory.clock is clock
    assert factory.policy is policy
    assert state.stage is None
    assert state.retained_ollama_stage_fd is None
    assert state.held == []
    assert state.ollama_descriptor is None
    assert factory.namespace_fds == []
    assert factory.mounts == []
    assert factory.verified is None
    assert factory.descriptor is None
    assert factory.child is None
    assert factory.owner is None
    assert factory.completed == {}
    assert factory.error is None
    assert factory.manager is None
    assert not factory.prepare_attempted


def test_unmeasured_source_is_held_before_native_io() -> None:
    factory = _factory()
    manager = witness.PrivateWitnessManager(factory)
    with pytest.raises(
        witness.PrivateWitnessHeldError, match="PRIVATE_WITNESS_MEASUREMENT_REQUIRED"
    ):
        manager.recheck()
    assert factory.namespace_fds == []
    assert factory.completed == {}
    assert not factory.prepare_attempted


def test_missing_real_graph_is_held_without_constructing_descriptor_or_process() -> None:
    factory = _factory()
    manager = witness.PrivateWitnessManager(factory)
    with pytest.raises(
        witness.PrivateWitnessHeldError, match="PRIVATE_WITNESS_ORIGINAL_GRAPH_REQUIRED"
    ):
        manager.measure(original, -1)
    assert factory.namespace_fds == []
    assert factory.state.ollama_descriptor is None
    assert factory.version_run.child is None


def test_empty_anchor_retirement_is_repeatable_without_io_or_fd_retry() -> None:
    factory = _factory()
    assert factory.close_namespace_anchors() == []
    assert factory.namespace_close_attempted
    assert factory.close_namespace_anchors() == []
    assert factory.namespace_fds == []
    assert factory.namespace_close_error is None
