"""Explicit target-only P0: run with the official router runner and -m probes.

The setup is a human RouterOS act. Missing receipts are not skips or a pass.
PID visibility is a separate measurement: UID acceptance never proves B6 PID access.
"""

import hashlib
import json
import os
import socket
import stat
import sys
from pathlib import Path

import pytest
from deploy.router import p0_probe as probe

pytestmark = pytest.mark.probes


def test_router_p0_cross_container_identity_receipts() -> None:
    assert socket.gethostname() == "trader-test"
    assert os.geteuid() == os.getegid() == 1000
    # trader-test mounts nvme1/test/data at /data; the kit shares nvme1/test/data/p0-<run8>.
    directory = probe._run_directory(Path("/data") / f"p0-{probe.RUN_ID[:8]}")
    server_raw, server_info = probe.read_receipt(directory / "server.json", owner=(0, 0))
    client_raw, client_info = probe.read_receipt(directory / "client.json", owner=(1000, 1000))
    complete_raw, complete_info = probe.read_receipt(directory / "complete.json", owner=(0, 0))
    server, client, complete = (probe.decode(raw) for raw in (server_raw, client_raw, complete_raw))
    probe.check_server(server)
    probe.check_complete(complete, server_raw, client_raw)
    for receipt in (server, client, complete):
        assert type(receipt["v"]) is int
        assert receipt["v"] == probe.VERSION
        assert receipt["run_id"] == probe.RUN_ID
    for info in (server_info, complete_info):
        assert info.st_uid == info.st_gid == 0
    assert client_info.st_uid == client_info.st_gid == 1000
    assert all(
        stat.S_IMODE(info.st_mode) == 0o444 and info.st_nlink == 1
        for info in (server_info, client_info, complete_info)
    )
    assert complete["server_sha256"] == hashlib.sha256(server_raw).hexdigest()
    assert complete["client_sha256"] == hashlib.sha256(client_raw).hexdigest()
    assert client["server_sha256"] == hashlib.sha256(server_raw).hexdigest()
    assert complete["client_file_uid"] == complete["client_file_gid"] == 1000
    a, b = probe.check_facts(server["server"]), probe.check_facts(server["client"])
    probe.check_client(client, b, hashlib.sha256(server_raw).hexdigest())
    assert client["facts"] == b
    assert probe.mapping(a["uid_map"]) == probe.mapping(
        Path("/proc/self/uid_map").read_text(encoding="utf-8")
    )
    assert probe.mapping(a["gid_map"]) == probe.mapping(
        Path("/proc/self/gid_map").read_text(encoding="utf-8")
    )
    expected = hashlib.sha256(Path(probe.__file__).read_bytes()).hexdigest()
    assert a["source_sha256"] == b["source_sha256"] == expected
    current_boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
    assert a["boot_id"] == b["boot_id"] == current_boot
    assert a["hostname"] == "p0a"
    assert b["hostname"] == "p0b"
    assert probe.identity_pass(a, b, server["native_peer"])
    assert server["identity_pass"] is complete["identity_pass"] is True
    root_peer = client["server_peer"]
    assert type(root_peer) is dict
    assert root_peer["uid"] == root_peer["gid"] == 0
    visibility = server["pid_observation"]
    assert type(visibility) is dict
    assert type(visibility["visible"]) is bool
    sys.stdout.write(
        "P0-HARDWARE "
        + json.dumps(
            {
                "run_id": probe.RUN_ID,
                "identity_pass": True,
                "pid_visibility": visibility,
                "server_pid_ns": a["pid_ns"],
                "client_pid_ns": b["pid_ns"],
                "source_sha256": expected,
                "boot_id": current_boot,
            },
            sort_keys=True,
            allow_nan=False,
        )
        + "\n"
    )
    sys.stdout.flush()
