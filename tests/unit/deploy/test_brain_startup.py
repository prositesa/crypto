# ruff: noqa: INP001
"""IMAGE parser/custody controls; no fabricated root or uid1120 positive evidence."""

import os
import socket
from pathlib import Path

import pytest

from deploy.router import brain_startup as image
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import spec_of


@pytest.mark.parametrize(
    ("provider", "observed", "version"),
    [
        ("claude_cli", b"2.1.292 (Claude Code)\n", "2.1.292"),
        ("agy_cli", b"1.3.5\n", "1.3.5"),
        ("codex_cli", b"codex-cli 0.162.1\n", "0.162.1"),
        ("grok_cli", b"grok 1.0.52 (abcdef)\n", "1.0.52"),
    ],
)
def test_version_is_extracted_from_actual_bytes_and_patterns_match_l0(
    provider: str, observed: bytes, version: str
) -> None:
    assert image.parse_version(provider, observed) == version
    assert image._VERSION_PATTERNS[provider] == spec_of(ProviderId(provider)).version_regex


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"2.1.292",
        b"99.0.0 (Other Tool)",
        b"2.1.292 (Claude Code)\nextra",
        b"\xff",
        b"x" * 65537,
    ],
)
def test_no_desired_version_is_invented_for_missing_wrong_or_extra_output(raw: bytes) -> None:
    with pytest.raises(image.StartupHeldError, match="CLI_VERSION_UNOBSERVED"):
        image.parse_version("claude_cli", raw)


def test_an_actual_different_version_stays_different_until_policy_rejects_it() -> None:
    assert image.parse_version("claude_cli", b"99.0.0 (Claude Code)") == "99.0.0"


def test_native_nonroot_peer_cannot_impersonate_the_helper_and_receives_no_request() -> None:
    assert os.geteuid() != 0
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        right.setblocking(False)
        with pytest.raises(image.StartupHeldError, match="HELPER_ROOT_PEER_REQUIRED"):
            image._authenticate(left)
        with pytest.raises(BlockingIOError):
            right.recv(1)
    finally:
        left.close()
        right.close()


def test_actual_root_and_uid1120_are_required_before_any_production_connection(
    tmp_path: Path,
) -> None:
    assert os.geteuid() not in {0, 1120}
    with pytest.raises(image.StartupHeldError, match="IMAGE_ROOT_REQUIRED"):
        image.observe(
            tmp_path, "claude_cli", "sonnet", timeout_ms=1, frame_timeout_ms=1, cleanup_timeout_ms=1
        )
    with pytest.raises(image.StartupHeldError, match="ACTUAL_ATTESTD_UID_REQUIRED"):
        image._helper_version(b"{}", 1, 1, 1)


@pytest.mark.parametrize("limit", [0, -1, True, 300001])
def test_missing_or_unbounded_native_probe_limits_stay_held(limit: int) -> None:
    with pytest.raises(image.StartupHeldError, match="FINITE_STARTUP_LIMIT_REQUIRED"):
        image._limit(limit)
