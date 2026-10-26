"""ROOT official-image positive0 wrapper for the SAME frozen recorded-market helper.

Only public captured data. No auth/helper patch, fake health/READY, account,
Core1001, cross-container, freshness, LIVE or complete-L8 acceptance.
"""

from __future__ import annotations
import asyncio
import dataclasses
import enum
import hashlib
import json
import logging
import os
import stat
import sys
import traceback
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

SOURCE = Path("/work")
BASE = Path("/run/brain")
OUTPUT = Path("/positive-output")
sys.dont_write_bytecode = True


class Infra(RuntimeError):
    pass


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def inventory():
    values = {}
    for path in sorted(SOURCE.rglob("*")):
        if path.is_symlink():
            raise Infra("private source link unsupported")
        if path.is_file():
            values[path.relative_to(SOURCE).as_posix()] = sha(path)
    return values


def fds():
    values = {}
    for path in Path("/proc/self/fd").iterdir():
        try:
            values[path.name] = os.readlink(path)
        except FileNotFoundError:
            pass
    return values


def normalize(value):
    if isinstance(value, enum.Enum):
        return ["enum", type(value).__module__, type(value).__name__, normalize(value.value)]
    if isinstance(value, Decimal):
        return ["decimal", str(value), str(value.as_tuple())]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return [
            "dataclass",
            type(value).__module__,
            type(value).__name__,
            [[f.name, normalize(getattr(value, f.name))] for f in dataclasses.fields(value)],
        ]
    if isinstance(value, Mapping):
        pairs = [[normalize(k), normalize(v)] for k, v in value.items()]
        return ["mapping", sorted(pairs, key=lambda row: json.dumps(row[0], sort_keys=True))]
    if isinstance(value, (tuple, list)):
        return [type(value).__name__, [normalize(v) for v in value]]
    if isinstance(value, (set, frozenset)):
        return [
            type(value).__name__,
            sorted([normalize(v) for v in value], key=lambda v: json.dumps(v, sort_keys=True)),
        ]
    if value is None or type(value) in (str, int, bool, float):
        return value
    raise Infra("unsupported public recording fingerprint type")


def digest_recording(recording):
    data = json.dumps(
        normalize(recording),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("ascii")
    return hashlib.sha256(data).hexdigest()


def origin(module, name, plan):
    path = Path(module.__file__).resolve(strict=True)
    assert path == (SOURCE / name).resolve(strict=True)
    assert sha(path) == plan["source_files"][name]
    return {"path": str(path), "sha256": sha(path)}


class Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.messages = []
        self.errors = []

    def emit(self, record):
        if record.levelno >= logging.ERROR:
            self.errors.append({"logger": record.name, "level": record.levelname})
        prefix = "CORE-RECORDED-TCP-UNIX "
        text = record.getMessage()
        if record.name == "tests.integration.service.test_market_loopback" and text.startswith(
            prefix
        ):
            self.messages.append(json.loads(text[len(prefix) :]))


async def exercise(helper, socket_dir, observations):
    initial_uid = os.geteuid()
    assert initial_uid == 0 and os.getresuid() == (0, 0, 0)
    current = asyncio.current_task()
    baseline_tasks = set(asyncio.all_tasks())
    baseline_fds = fds()
    loop = asyncio.get_running_loop()
    old_exception_handler = loop.get_exception_handler()
    loop_errors = []

    def error_handler(event_loop, context):
        error = context.get("exception")
        loop_errors.append({"exception": None if error is None else type(error).__name__})
        event_loop.default_exception_handler(context)

    expected_code = helper._assert_captured_top.__code__
    caller_codes = {
        helper._first_top.__code__: "HUB_FIRST",
        helper._positive.__code__: "SOCKET_SNAPSHOT",
        helper._stream_top.__code__: "SOCKET_STREAM",
    }
    snapshot_calls = 0
    observer_errors = []

    def observe(frame, event, arg):
        nonlocal snapshot_calls
        if event != "return" or frame.f_code is not expected_code:
            return
        caller = frame.f_back
        if caller is None or caller.f_code not in caller_codes:
            return
        phase = caller_codes[caller.f_code]
        if phase == "SOCKET_SNAPSHOT":
            snapshot_calls += 1
            if snapshot_calls == 2:
                phase = "SOCKET_SNAPSHOT_IMMUTABLE"
        try:
            top = frame.f_locals["top"]
            second = frame.f_locals["second"]
            observations.append(
                {
                    "phase": phase,
                    "second": second,
                    "symbol": top.symbol,
                    "source": top.source.value,
                    "update_id": top.update_id,
                    "event_ms": top.event_ms,
                    "tx_ms": top.tx_ms,
                    "bid": str(top.bid),
                    "ask": str(top.ask),
                    "bid_qty": str(top.bid_qty),
                    "ask_qty": str(top.ask_qty),
                    "venue_tag": top.venue_tag,
                }
            )
        except BaseException as error:
            # Observation must not replace the helper's first assertion/operation failure.
            observer_errors.append(type(error).__name__)

    old_profile = sys.getprofile()
    if old_profile is not None:
        raise Infra("unexpected pre-existing profiler")
    loop.set_exception_handler(error_handler)
    sys.setprofile(observe)
    try:
        assert sys.getprofile() is observe
        await helper._run_recorded_market_loopback(socket_dir)
        assert sys.getprofile() is observe
        assert os.geteuid() == initial_uid == 0
        assert os.getresuid() == (0, 0, 0)
        extra_tasks = [
            task.get_name()
            for task in asyncio.all_tasks()
            if task not in baseline_tasks and task is not current and not task.done()
        ]
        assert extra_tasks == []
        assert loop_errors == []
        assert observer_errors == []
        after = fds()
        extra_fds = {fd: target for fd, target in after.items() if baseline_fds.get(fd) != target}
        assert extra_fds == {}, ("ownedFD leak", extra_fds)
        assert not (socket_dir / "core.sock").exists()
        return {
            "uid_before": initial_uid,
            "uid_after": os.geteuid(),
            "helper_calls": 1,
            "extra_pending_tasks": extra_tasks,
            "extra_owned_fds": extra_fds,
            "loop_errors": loop_errors,
            "observer_errors": observer_errors,
            "socket_absent": True,
            "passive_profile_installed": True,
            "observer_bytecode_sha256": hashlib.sha256(observe.__code__.co_code).hexdigest(),
        }
    finally:
        sys.setprofile(old_profile)
        loop.set_exception_handler(old_exception_handler)


def main(plan_path):
    if sys.platform != "linux" or os.geteuid() != 0:
        raise Infra("actual isolated Linux root required")
    if sys.flags.optimize != 0 or sys.flags.isolated != 1:
        raise Infra("assertions/isolated interpreter required")
    if sys.version_info[:3] != (3, 14, 8):
        raise Infra("pinned Python differs")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if sha(Path(__file__)) != plan["fixture_sha256"]:
        raise Infra("wrapper pin differs")
    status = BASE.lstat()
    assert (status.st_uid, status.st_gid, stat.S_IMODE(status.st_mode)) == (0, 0, 0o700)
    assert any(
        line.split()[4] == str(BASE) and line.partition(" - ")[2].split()[0] == "tmpfs"
        for line in Path("/proc/self/mountinfo").read_text(encoding="ascii").splitlines()
    )
    for name, pin in plan["lock_pins"].items():
        assert sha(Path("/opt/locks") / name) == pin
    before = inventory()
    write(OUTPUT / "private-before.json", before)
    for name, pin in plan["manifest_files"].items():
        assert before.get(name) == pin
    sys.path[:0] = [str(SOURCE), str(SOURCE / "src")]
    from tests.integration.service import test_market_loopback as helper
    from tests.integration.marketdata import recording as recording_module
    from trader.sys.service import server
    from trader.admin.ctl import market_real_wiring as wiring
    from trader.marketdata import session

    origins = {
        name: origin(module, path, plan)
        for name, module, path in [
            ("helper", helper, "tests/integration/service/test_market_loopback.py"),
            ("recording", recording_module, "tests/integration/marketdata/recording.py"),
            ("server", server, "src/trader/sys/service/server.py"),
            ("wiring", wiring, "src/trader/admin/ctl/market_real_wiring.py"),
            ("session", session, "src/trader/marketdata/session.py"),
        ]
    }
    recording = recording_module.load_recording("weekend")
    recording_before = digest_recording(recording)
    capture_file = SOURCE / "tests/integration/marketdata/data/weekend.json.gz"
    capture_sha = sha(capture_file)
    assert capture_sha == plan["recording_sha256"]
    baseline_fds = fds()
    socket_dir = BASE / "recorded-positive0"
    socket_dir.mkdir(mode=0o700)
    observed = []
    capture = Capture()
    logger = logging.getLogger(helper.__name__)
    old_level, old_propagate = logger.level, logger.propagate
    logger.addHandler(capture)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    root_logger = logging.getLogger()
    root_logger.addHandler(capture)
    status_code = 3
    result = {
        "status": "L8_RECORDED_UID0_INFRA",
        "positive_count": 0,
        "native_uid_before": os.geteuid(),
        "native_observations": observed,
        "ordinary1000_replayed": False,
        "actual_Core1001_or_L8_P6_router_accepted": False,
    }
    try:
        control = asyncio.run(exercise(helper, socket_dir, observed))
        assert os.geteuid() == 0 and os.getresuid() == (0, 0, 0)
        assert [row["phase"] for row in observed] == [
            "HUB_FIRST",
            "SOCKET_SNAPSHOT",
            "SOCKET_STREAM",
            "SOCKET_SNAPSHOT_IMMUTABLE",
        ]
        assert [row["update_id"] for row in observed] == [
            11781076673682,
            11781076673682,
            11781077016503,
            11781076673682,
        ]
        assert len(capture.messages) == 1
        assert capture.messages[0] == {
            "actual_uid": 0,
            "unix_positive_proven": True,
            "captured_frames_sent_over_tcp": 2,
            "timestamps_unchanged": [1791619656426, 1791619661438],
        }
        assert capture.errors == []
        first, immutable = observed[1], observed[3]
        assert {k: v for k, v in first.items() if k != "phase"} == {
            k: v for k, v in immutable.items() if k != "phase"
        }
        assert digest_recording(recording) == recording_before
        assert sha(capture_file) == capture_sha
        after_fds = fds()
        extra_fds = {
            fd: target for fd, target in after_fds.items() if baseline_fds.get(fd) != target
        }
        assert extra_fds == {}
        assert not (socket_dir / "core.sock").exists()
        socket_dir.rmdir()
        result.update(
            {
                "status": "L8_RECORDED_UID0_POSITIVE_PASS",
                "positive_count": 1,
                "control": control,
                "native_uid_after": os.geteuid(),
                "helper_log": capture.messages[0],
                "error_logs": capture.errors,
                "recording_file_sha256_before": capture_sha,
                "recording_file_sha256_after": sha(capture_file),
                "recording_semantic_sha256_before": recording_before,
                "recording_semantic_sha256_after": digest_recording(recording),
                "outer_extra_owned_fds": extra_fds,
                "origins": origins,
                "fixture_sha256": sha(Path(__file__)),
                "python": sys.version,
                "pid": os.getpid(),
                "pidns": Path("/proc/self/ns/pid").stat().st_ino,
                "same_container_only": True,
                "timestamps_are_original_October10_not_freshness_proof": True,
                "market_loopback_only_not_production_Core1001": True,
            }
        )
        status_code = 0
    except BaseException as error:
        traceback.print_exc(limit=15)
        result.update({"status": "L8_RECORDED_UID0_FAILURE", "exception": type(error).__name__})
        status_code = 1 if isinstance(error, AssertionError) else 3
    finally:
        logger.removeHandler(capture)
        logger.setLevel(old_level)
        logger.propagate = old_propagate
        root_logger.removeHandler(capture)
        after = inventory()
        write(OUTPUT / "private-after.json", after)
        same = before == after
        write(OUTPUT / "private-inventory-result.json", {"unchanged": same, "files": len(after)})
        if not same:
            result["status"] = "L8_RECORDED_UID0_PRIVATE_SOURCE_CHANGED"
            result["positive_count"] = 0
            status_code = 3
        result["exit"] = status_code
        write(OUTPUT / "witness.json", result)
        print(json.dumps(result, sort_keys=True), flush=True)
    return status_code


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(3)
    raise SystemExit(main(Path(sys.argv[1])))
