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

EXPECTED_SIZE = 15257
NAME = '01-setup.rsc'
import hashlib
EXPECTED_SHA = 'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb'


def main():
    descriptors = []
    captured_data_id = None
    report = {"format": "si9b.transfer-file-observation.v1", "status": "HOLD"}
    try:
        header()
        data = os.open("/data", DIRECTORY)
        descriptors.append(data)
        data_id = identity(os.fstat(data))
        captured_data_id = data_id
        report["data_before"] = data_current(data, data_id)
        xfer = os.open("si9b-xfer", DIRECTORY, dir_fd=data)
        descriptors.append(xfer)
        report["xfer"] = directory(xfer)
        parent = os.open("kit", DIRECTORY, dir_fd=xfer)
        descriptors.append(parent)
        report["kit"] = directory(parent)
        fd = os.open(NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
        descriptors.append(fd)
        value = os.fstat(fd)
        if (not stat.S_ISREG(value.st_mode) or value.st_nlink != 1
            or (value.st_uid, value.st_gid) != (1000, 1000)
            or value.st_size != EXPECTED_SIZE or stat.S_IMODE(value.st_mode) != 0o644):
            raise ValueError("SI9B_TRANSFER_FILE_METADATA_REQUIRED")
        before = (identity(value), value.st_size, value.st_nlink, value.st_mtime_ns, value.st_ctime_ns)
        with os.fdopen(os.dup(fd), "rb") as stream:
            content = stream.read(EXPECTED_SIZE + 1)
        if len(content) != EXPECTED_SIZE or hashlib.sha256(content).hexdigest() != EXPECTED_SHA:
            raise ValueError("SI9B_SMALL_RSC_HASH_REQUIRED")
        report["small_rsc_sha256"] = EXPECTED_SHA
        current = os.fstat(fd)
        if ((identity(current), current.st_size, current.st_nlink, current.st_mtime_ns, current.st_ctime_ns)
            != before or identity(os.stat(NAME, dir_fd=parent, follow_symlinks=False)) != before[0]):
            raise ValueError("SI9B_TRANSFER_FILE_CHANGED")
        report["file"] = {"name": NAME, "identity": before[0], "size": EXPECTED_SIZE, "nlink": 1}
        report["data_after"] = data_current(data, data_id)
        report["status"] = "METADATA_OBSERVED_DATA_ONLY"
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
    return 0 if report["status"] == "METADATA_OBSERVED_DATA_ONLY" else 1


raise SystemExit(main())
