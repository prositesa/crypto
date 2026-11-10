import json
import os
import socket
import stat
import sys


def identity(value):
    return [value.st_dev, value.st_ino, value.st_uid, value.st_gid, stat.S_IMODE(value.st_mode)]


def header():
    if (sys.platform != "linux" or os.uname().machine != "aarch64"
        or sys.version_info[:3] != (3, 14, 8)
        or socket.gethostname() != "trader-test"
        or os.getresuid() != (1000, 1000, 1000)
        or os.getresgid() != (1000, 1000, 1000)):
        raise ValueError("SI9B_TRADER_TARGET_REQUIRED")


def data_current(fd, before):
    current = os.fstat(fd)
    named = os.stat("/data", follow_symlinks=False)
    if (not stat.S_ISDIR(current.st_mode) or identity(current) != before
        or identity(named) != before or current.st_uid != 1000
        or current.st_gid != 1000 or stat.S_IMODE(current.st_mode) != 0o750):
        raise ValueError("SI9B_ORIGINAL_DATA_FD_CHANGED")
    return identity(current)


def directory(fd):
    value = os.fstat(fd)
    if not stat.S_ISDIR(value.st_mode) or (value.st_uid, value.st_gid) != (1000, 1000):
        raise ValueError("SI9B_TRADER_DIRECTORY_REQUIRED")
    return identity(value)


def absent(fd, name):
    try:
        os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise ValueError("SI9B_FRESH_ABSENCE_REQUIRED")


DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def main():
    descriptors = []
    captured_data_id = None
    report = {"format": "si9b.trader-pre-transfer-observation.v1", "status": "HOLD"}
    try:
        header()
        if len(sys.argv) != 2:
            raise ValueError("SI9B_ORIGINAL_BOOTSTRAP_IDS_REQUIRED")
        expected = json.loads(sys.argv[1])
        if (type(expected) is not dict or set(expected) != {"data", "xfer", "kit"}
            or any(type(row) is not list or len(row) != 5
                   or any(type(value) is not int for value in row) for row in expected.values())):
            raise ValueError("SI9B_ORIGINAL_BOOTSTRAP_IDS_REQUIRED")
        data = os.open("/data", DIRECTORY)
        descriptors.append(data)
        captured_data_id = expected["data"]
        report["data_before"] = data_current(data, captured_data_id)
        absent(data, "si9b")
        xfer = os.open("si9b-xfer", DIRECTORY, dir_fd=data)
        descriptors.append(xfer)
        kit = os.open("kit", DIRECTORY, dir_fd=xfer)
        descriptors.append(kit)
        if directory(xfer) != expected["xfer"] or directory(kit) != expected["kit"]:
            raise ValueError("SI9B_ORIGINAL_BOOTSTRAP_IDS_CHANGED")
        for name in ("trader-vps-si9b-arm64.tar", "trader-vps-si9b-arm64.tar.sync-new",
                     "trader-vps-si9b-arm64.tar.sync-prev"):
            absent(xfer, name)
        for name in ("01-setup.rsc", "01-setup.rsc.sync-new", "01-setup.rsc.sync-prev"):
            absent(kit, name)
        with os.scandir(xfer) as contents:
            first, second = next(contents, None), next(contents, None)
            if first is None or first.name != "kit" or second is not None:
                raise ValueError("SI9B_FRESH_NAMESPACE_REQUIRED")
        with os.scandir(kit) as contents:
            if next(contents, None) is not None:
                raise ValueError("SI9B_FRESH_NAMESPACE_REQUIRED")
        if (identity(os.stat("si9b-xfer", dir_fd=data, follow_symlinks=False)) != expected["xfer"]
            or identity(os.stat("kit", dir_fd=xfer, follow_symlinks=False)) != expected["kit"]):
            raise ValueError("SI9B_ORIGINAL_BOOTSTRAP_IDS_CHANGED")
        report["data_after"] = data_current(data, expected["data"])
        report["observed"] = expected
        report["status"] = "FRESH_ABSENCE_OBSERVED_DATA_ONLY"
    except BaseException as failure:
        report["failure_type"] = type(failure).__name__
    finally:
        if descriptors and captured_data_id is not None:
            try:
                report["data_after"] = data_current(descriptors[0], captured_data_id)
            except BaseException as failure:
                report["data_after_failure_type"] = type(failure).__name__
                report["status"] = "PARTIAL_HOLD" if report.get("created") else "HOLD"
        for fd in reversed(descriptors):
            try:
                os.close(fd)
            except OSError as failure:
                report["close_failure_type"] = type(failure).__name__
                report["status"] = "PARTIAL_HOLD" if report.get("created") else "HOLD"
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "FRESH_ABSENCE_OBSERVED_DATA_ONLY" else 1


raise SystemExit(main())
