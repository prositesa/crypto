"""UNRUN Linux controls for the actual proposed closed helper; never Node qualification DATA."""

from __future__ import annotations

import copy
import json
import sys

import pytest
from scripts import linux_portal_node_control as subject

from tests.conftest import PROJECT_ROOT
from tests.support.owned_subprocess import WAIT_S, DescendantOwner, run_owned


@pytest.fixture
def profile() -> dict:
    return json.loads((PROJECT_ROOT / "deps/profiles/portal-v2-node-amd64.json").read_bytes())


def tap(count: int, failed: int = 0) -> str:
    return (
        f"TAP version 13\n1..{count}\n# tests {count}\n# suites 0\n"
        f"# pass {count - failed}\n# fail {failed}\n# cancelled 0\n# skipped 0\n# todo 0\n"
    )


def report(profile: dict) -> dict:
    """Explicit simulated controller telemetry only; no real Node/image result is inferred."""
    result = {
        "case": "portal-v2-contracts",
        "machine": "x86_64",
        "sessions_closed": True,
        "container_removed": True,
        "auto_remove_requested": True,
        "timed_out": False,
        "container_exit": 0,
        "source_inputs_sha256": profile["source_inputs_sha256"],
        "rebuilt": {
            "exact_bytes": True,
            "manifest_sha256": profile["source_inputs_sha256"][
                "frontend/portal/dist/assets.manifest.json"
            ],
            "catalog_sha256": profile["source_inputs_sha256"]["src/trader_dash/portal_bundle.py"],
        },
        "steps": {
            name: {"argv": list(argv), "exit": 0, "output_sha256": "a" * 64, "output_bytes": 128}
            for name, argv in subject.commands(profile).items()
        },
    }
    for name, count in (("contracts", 1), ("untrusted-text", 95)):
        result["steps"][name]["tap"] = subject.tap(tap(count), 0)
    return result


def test_fixed_commands_include_every_actual_package_test_once_and_remain_offline(
    profile: dict,
) -> None:
    commands = subject.commands(profile)
    assert tuple(commands) == (
        "node-version",
        "npm-version",
        "cache-add",
        "npm-ci",
        "typecheck",
        "build",
        "build-checks",
        "contracts",
        "untrusted-text",
    )
    node = "/opt/portal-node/node-v26.5.1-linux-x64/bin/node"
    npm = "/opt/portal-node/node-v26.5.1-linux-x64/lib/node_modules/npm/bin/npm-cli.js"
    assert commands["npm-ci"] == (
        node,
        npm,
        "ci",
        "--offline",
        "--ignore-scripts",
        "--include=optional",
        "--no-audit",
        "--no-fund",
    )
    assert commands["contracts"] == (
        node,
        "--test",
        "--test-reporter=tap",
        "tests/contracts.test.mjs",
    )
    assert commands["untrusted-text"] == (
        node,
        "--test",
        "--test-reporter=tap",
        "tests/untrusted_text.test.mjs",
    )
    assert len(profile["npm"]) == 12
    assert "frontend/portal/tests/entry.ts" in profile["source_inputs_sha256"]
    assert profile["environment"]["npm_config_userconfig"] == "/dev/null"
    assert profile["environment"]["npm_config_globalconfig"] == "/dev/null"


@pytest.mark.parametrize(
    "malformed",
    [
        tap(95) + "# tests 95\n",
        tap(0),
        tap(95).replace("# skipped 0", "# skipped 1"),
        tap(95).replace("1..95", "1..94"),
        tap(95).replace("# cancelled 0\n", ""),
    ],
)
def test_missing_duplicate_skip_partial_and_disagreeing_tap_counts_refuse(malformed: str) -> None:
    with pytest.raises(subject.NodeInfraError):
        subject.tap(malformed, 0)


def test_actual_tap_failure_is_red_data_and_does_not_become_pass() -> None:
    assert subject.tap(tap(95, 1), 1)["fail"] == 1
    with pytest.raises(subject.NodeInfraError):
        subject.tap(tap(95, 1), 0)


@pytest.mark.parametrize(
    "fault",
    [
        "command",
        "source",
        "step",
        "sessions",
        "container",
        "timeout",
        "manifest",
        "catalog",
        "skip",
        "untrusted94",
        "duplicatecounts",
        "exit",
    ],
)
def test_terminal_controller_refuses_every_unproved_boundary(profile: dict, fault: str) -> None:
    original = report(profile)
    assert subject.terminal(original, profile)
    broken = copy.deepcopy(original)
    if fault == "command":
        broken["steps"]["npm-ci"]["argv"].remove("--offline")
    elif fault == "source":
        del broken["source_inputs_sha256"]["frontend/portal/tests/entry.ts"]
    elif fault == "step":
        del broken["steps"]["contracts"]
    elif fault == "sessions":
        broken["sessions_closed"] = False
    elif fault == "container":
        broken["container_removed"] = False
    elif fault == "timeout":
        broken["timed_out"] = True
    elif fault == "manifest":
        broken["rebuilt"]["manifest_sha256"] = "b" * 64
    elif fault == "catalog":
        broken["rebuilt"]["catalog_sha256"] = "b" * 64
    elif fault == "skip":
        broken["steps"]["untrusted-text"]["tap"]["skipped"] = 1
    elif fault == "untrusted94":
        broken["steps"]["untrusted-text"]["tap"] = subject.tap(tap(94), 0)
    elif fault == "duplicatecounts":
        broken["steps"]["contracts"]["tap"]["unrecognised"] = 1
    else:
        broken["container_exit"] = 1
    assert not subject.terminal(broken, profile)
    assert subject.terminal(original, profile)


def test_real_session_relay_bounds_output_and_reaps_original_owner() -> None:
    """Linux-only executable control, not run by this Windows preparation task."""
    payload = "import sys;sys.stdout.buffer.write(b'x'*(4*1024*1024+1))"
    compile(payload, "closed-relay-output-control", "exec")
    owner = DescendantOwner()
    try:
        done = run_owned(
            [sys.executable, "-I", "-c", subject.RELAY, sys.executable, "-I", "-c", payload],
            timeout_s=WAIT_S,
            owner=owner,
        )
        assert done.returncode == 73
        assert 4_194_304 <= len(done.stdout.encode()) <= 4_194_400
        assert done.stdout.endswith("PORTAL_NODE_OUTPUT_LIMIT\n")
    finally:
        owner.close()
    assert owner.closed


def test_relay_syntax_is_compiled_before_any_future_child() -> None:
    assert compile(subject.RELAY, "closed-relay-control", "exec")
