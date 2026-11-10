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
    report = {"format": "si9b.trader-directory-bootstrap.v1", "status": "HOLD",
              "data_before": None, "data_after": None, "created": [], "partial_debt": []}
    descriptors = []
    captured_data_id = None
    try:
        header()
        data = os.open("/data", DIRECTORY)
        descriptors.append(data)
        before = identity(os.fstat(data))
        captured_data_id = before
        report["data_before"] = data_current(data, before)
        absent(data, "si9b")
        absent(data, "si9b-xfer")
        # Intent is retained even if interruption precedes the returned identity.
        first = {"name": "/data/si9b-xfer", "state": "ATTEMPTED_ID_UNKNOWN", "identity": None}
        report["created"].append(first)
        os.mkdir("si9b-xfer", 0o755, dir_fd=data)
        xfer = os.open("si9b-xfer", DIRECTORY, dir_fd=data)
        descriptors.append(xfer)
        first["identity"] = directory(xfer)
        first["state"] = "CREATED"
        with os.scandir(xfer) as contents:
            if next(contents, None) is not None:
                raise ValueError("SI9B_NEW_XFER_NOT_EMPTY")
        data_current(data, before)
        if identity(os.stat("si9b-xfer", dir_fd=data, follow_symlinks=False)) != first["identity"]:
            raise ValueError("SI9B_CREATED_DIRECTORY_CHANGED")
        second = {"name": "/data/si9b-xfer/kit", "state": "ATTEMPTED_ID_UNKNOWN", "identity": None}
        report["created"].append(second)
        os.mkdir("kit", 0o755, dir_fd=xfer)
        kit = os.open("kit", DIRECTORY, dir_fd=xfer)
        descriptors.append(kit)
        second["identity"] = directory(kit)
        second["state"] = "CREATED"
        with os.scandir(kit) as contents:
            if next(contents, None) is not None:
                raise ValueError("SI9B_NEW_KIT_NOT_EMPTY")
        if (identity(os.stat("si9b-xfer", dir_fd=data, follow_symlinks=False)) != first["identity"]
            or identity(os.stat("kit", dir_fd=xfer, follow_symlinks=False)) != second["identity"]):
            raise ValueError("SI9B_CREATED_DIRECTORY_CHANGED")
        report["data_after"] = data_current(data, before)
        report["status"] = "DIRECTORIES_CREATED_DATA_ONLY"
    except BaseException as failure:
        report["failure_type"] = type(failure).__name__
        report["partial_debt"] = [row["name"] for row in report["created"]]
        report["status"] = "PARTIAL_HOLD" if report["created"] else "HOLD"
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
    return 0 if report["status"] == "DIRECTORIES_CREATED_DATA_ONLY" else 1


raise SystemExit(main())
