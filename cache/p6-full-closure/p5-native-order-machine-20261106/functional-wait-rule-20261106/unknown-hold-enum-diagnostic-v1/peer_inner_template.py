"""Fixed unknown_hold diagnostic only; no case or Guard approval."""

import hashlib
import json
import os
import platform
import stat
import sys
from pathlib import Path

TEST = "tests/unit/adapters/test_gate_face_send_window.py"
TEST_PIN = "673e49be48a0abedf10289229102192175e4413c022ce49553ef3fd25bf0d229"
CASES = ("unknown_hold",)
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
import asyncio
from tempfile import TemporaryDirectory
from tests.unit.adapters.test_gate_face_send_window import _root_native_gate_data_case
from tests.unit.store.test_order_machine import native_machine_risk

try:
    with TemporaryDirectory(prefix="native-gate-data-", dir=scratch) as temporary:
        directory = Path(temporary)
        data = directory / "native"
        data.mkdir(mode=0o700)
        with native_machine_risk(data, requested_leverage=1) as risk:
            asyncio.run(_root_native_gate_data_case(scratch, "unknown_hold", directory, risk))
    raise RuntimeError("DIAGNOSTIC_REFUSAL_NOT_REPRODUCED")
finally:
    assert not os.path.lexists("/run/trader-sbox")
    assert not list(scratch.iterdir())
    after = scratch.lstat()
    assert (after.st_dev, after.st_ino) == identity
    assert stat.S_IMODE(after.st_mode) == 448 and after.st_uid == after.st_gid == 0
    scratch.rmdir()
    assert not os.path.lexists(scratch)
    assert hashlib.sha256((Path("/work") / TEST).read_bytes()).hexdigest() == TEST_PIN
    print(json.dumps({"status":"UNKNOWN_HOLD_DIAGNOSTIC_RETIREMENT_ONLY","test_sha256":TEST_PIN,
        "scratch_removed":True,"accepted":False,"arm_accepted":False,
        "image_accepted":False,"phase_accepted":False}),flush=True)
