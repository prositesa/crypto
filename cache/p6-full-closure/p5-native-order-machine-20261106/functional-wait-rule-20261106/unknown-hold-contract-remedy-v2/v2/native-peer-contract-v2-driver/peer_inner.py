"""Fixed five-case native peer DATA witness; no Guard or factory approval."""

import hashlib
import json
import os
import platform
import stat
import sys
from pathlib import Path

TEST = "tests/unit/adapters/test_gate_face_send_window.py"
TEST_PIN = "328468401ebfc44eebf69fc4170832f75a27aad10cf755d5cf365f79372432d7"
CASES = ("ack", "terminal_late", "unknown_hold", "foreign", "corrupt")
FALSE_FIELDS = (
    "actual_safebox_guard",
    "actual_core_uid1001",
    "clock_epoch_proof",
    "factory_accepted",
    "live_accepted",
    "phase_accepted",
)
assert sys.argv[1:] == []
assert os.getresuid() == (0, 0, 0) and os.getpid() > 0
assert platform.machine() == "x86_64" and sys.version_info[:3] == (3, 14, 8)
assert hashlib.sha256((Path("/work") / TEST).read_bytes()).hexdigest() == TEST_PIN
assert not os.path.lexists("/run/trader-sbox")
scratch = Path("/scratch/native-order-machine-peer-data")
assert not os.path.lexists(scratch)
os.umask(63)
scratch.mkdir(mode=448)
info = scratch.lstat()
assert stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0
assert stat.S_IMODE(info.st_mode) == 448
identity = (info.st_dev, info.st_ino)
sys.path.insert(0, "/work")
from tests.unit.adapters.test_gate_face_send_window import _root_native_gate_data_cases

result = _root_native_gate_data_cases(scratch)
assert set(result) == {
    "format",
    "results",
    "accepted",
    "phase_accepted",
    "guard_or_factory_accepted",
}
assert result["format"] == "native-order-machine-peer-contract-data.v2"
assert all(
    (result[key] is False for key in ("accepted", "phase_accepted", "guard_or_factory_accepted"))
)
assert [row["case"] for row in result["results"]] == list(CASES)
for row in result["results"]:
    assert set(row) == {
        "case",
        "passed",
        "native_peer_uid",
        "request_sha256",
        "child_reaped",
        "socket_directory_removed",
        *FALSE_FIELDS,
    }
    assert row["passed"] is True and row["child_reaped"] is True
    assert row["socket_directory_removed"] is True
    assert type(row["native_peer_uid"]) is int and row["native_peer_uid"] == 1010
    digest = row["request_sha256"]
    assert (
        type(digest) is str and len(digest) == 64 and all((c in "0123456789abcdef" for c in digest))
    )
    assert all((row[key] is False for key in FALSE_FIELDS))
assert not os.path.lexists("/run/trader-sbox")
assert not list(scratch.iterdir())
after = scratch.lstat()
assert (after.st_dev, after.st_ino) == identity
assert stat.S_IMODE(after.st_mode) == 448 and after.st_uid == after.st_gid == 0
scratch.rmdir()
assert not os.path.lexists(scratch)
assert hashlib.sha256((Path("/work") / TEST).read_bytes()).hexdigest() == TEST_PIN
print(
    json.dumps(
        {
            "status": "NATIVE_ORDER_MACHINE_PEER_CONTRACT_V2_DATA_ONLY_PASS",
            "test_sha256": TEST_PIN,
            "source_result": result,
            "scratch_removed": True,
            "arm_accepted": False,
            "image_accepted": False,
            "phase_accepted": False,
        },
        separators=(",", ":"),
    ),
    flush=True,
)
