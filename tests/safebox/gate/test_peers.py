"""The accepted SI1 DATA is fixed, immutable and has no import-time loader."""

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import MutableMapping

import pytest

from trader_safebox.gate.peers import PeerPolicy, PolicyError, socket_policy


def test_socket_matrix_is_the_accepted_si1_data() -> None:
    path = Path(__file__).resolve().parents[3] / "src/trader_safebox/data/peers.toml"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        "168ebf787d7b992b2a74c5e48068191b83cfa43f876730845d79c22a96264579"
    )
    policy = socket_policy("sbox.sock")
    assert policy.path == "/run/trader-sbox/sbox.sock"
    assert (policy.max_frame_bytes, policy.frame_deadline_ms, policy.idle_close_s) == (
        65536,
        1000,
        300,
    )
    assert policy.total_connections == 12
    assert {uid: row.max_connections for uid, row in policy.peers.items()} == {
        1001: 6,
        1002: 2,
        1007: 2,
        1003: 1,
        0: 1,
    }
    assert {uid for uid, row in policy.peers.items() if "gate.write" in row.verbs} == {1001}
    assert all("key.activate" not in row.verbs for row in policy.peers.values())


def test_other_socket_quotas_and_local_pid_requirement_are_preserved() -> None:
    assert socket_policy("sbgk.sock").total_connections == 2
    assert set(socket_policy("sbgk.sock").peers) == {1003, 1007}
    assert socket_policy("attest.sock").peers[1120].max_connections == 2
    assert socket_policy("web.sock").total_connections == 0
    assert socket_policy("web.sock").peers[1012].pid_in_namespace
    assert socket_policy("root.sock").peers[0].pid_in_namespace
    assert socket_policy("root.sock").total_connections == 1


def test_unknown_socket_is_refused_without_a_fallback() -> None:
    with pytest.raises(PolicyError, match="unknown matrix socket"):
        socket_policy("caller.sock")


def test_policy_is_an_immutable_copy_of_data() -> None:
    policy = socket_policy("sbox.sock")
    with pytest.raises(TypeError):
        cast("MutableMapping[int, PeerPolicy]", policy.peers)[1000] = policy.peers[1001]


def test_release_health_export_and_explicit_key_init_stay_on_the_admitted_root_peer() -> None:
    added = {"release.health", "release.export", "approval.initialize", "charter.confirm"}
    assert added <= socket_policy("root.sock").peers[0].verbs
    for name in ("sbox.sock", "sbgk.sock", "attest.sock", "web.sock"):
        assert all(
            not added.intersection(peer.verbs) for peer in socket_policy(name).peers.values()
        )
