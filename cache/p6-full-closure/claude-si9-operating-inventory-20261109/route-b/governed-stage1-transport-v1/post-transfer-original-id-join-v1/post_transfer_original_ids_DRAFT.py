import hashlib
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
FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
TAR_NAME = "trader-vps-si9b-arm64.tar"
RSC_NAME = "01-setup.rsc"
TAR_SIZE = 168741376
RSC_SIZE = 15257
RSC_SHA = "c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb"


def original_directories(data, xfer, kit, expected):
    observed = {"data": data_current(data, expected["data"]),
                "xfer": directory(xfer), "kit": directory(kit)}
    for key, parent, name in (("xfer", data, "si9b-xfer"), ("kit", xfer, "kit")):
        named = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if (not stat.S_ISDIR(named.st_mode) or identity(named) != expected[key]
            or observed[key] != expected[key]):
            raise ValueError("SI9B_ORIGINAL_BOOTSTRAP_IDS_CHANGED")
    absent(data, "si9b")
    return observed


def exact_names(fd, expected):
    # Read at most expected+1 directory entries, never a recursive inventory.
    with os.scandir(fd) as contents:
        found = []
        for _ in range(len(expected) + 1):
            entry = next(contents, None)
            if entry is None:
                break
            found.append(entry.name)
    if len(found) != len(expected) or set(found) != set(expected):
        raise ValueError("SI9B_EXACT_TRANSFER_NAMESPACE_REQUIRED")


def namespace_current(xfer, kit):
    exact_names(xfer, (TAR_NAME, "kit"))
    exact_names(kit, (RSC_NAME,))
    for parent, name in ((xfer, TAR_NAME), (kit, RSC_NAME)):
        absent(parent, name + ".sync-new")
        absent(parent, name + ".sync-prev")


def snapshot(value):
    return [identity(value), value.st_size, value.st_nlink,
            value.st_mtime_ns, value.st_ctime_ns]


def regular(value, size):
    if (not stat.S_ISREG(value.st_mode) or value.st_nlink != 1
        or (value.st_uid, value.st_gid) != (1000, 1000)
        or value.st_size != size or stat.S_IMODE(value.st_mode) != 0o644):
        raise ValueError("SI9B_TRANSFER_FILE_METADATA_REQUIRED")
    return snapshot(value)


def open_original_file(parent, name, size, descriptors):
    named = regular(os.stat(name, dir_fd=parent, follow_symlinks=False), size)
    fd = os.open(name, FILE, dir_fd=parent)
    descriptors.append(fd)
    if regular(os.fstat(fd), size) != named:
        raise ValueError("SI9B_TRANSFER_FILE_CHANGED")
    return fd, named


def file_current(parent, name, fd, before, size):
    if (regular(os.fstat(fd), size) != before
        or regular(os.stat(name, dir_fd=parent, follow_symlinks=False), size) != before):
        raise ValueError("SI9B_TRANSFER_FILE_CHANGED")


def small_rsc_digest(fd):
    # The ONLY file-content read: one bounded 15258-byte read from the small RSC.
    with os.fdopen(os.dup(fd), "rb") as stream:
        content = stream.read(RSC_SIZE + 1)
    if len(content) != RSC_SIZE:
        raise ValueError("SI9B_SMALL_RSC_SIZE_REQUIRED")
    return hashlib.sha256(content).hexdigest()


def main():
    descriptors = []
    expected = None
    report = {"format": "si9b.post-transfer-original-id-join.v1", "status": "HOLD"}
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
        report["data_before"] = data_current(data, expected["data"])
        xfer = os.open("si9b-xfer", DIRECTORY, dir_fd=data)
        descriptors.append(xfer)
        kit = os.open("kit", DIRECTORY, dir_fd=xfer)
        descriptors.append(kit)
        report["directories_before"] = original_directories(data, xfer, kit, expected)
        namespace_current(xfer, kit)
        tar, tar_before = open_original_file(xfer, TAR_NAME, TAR_SIZE, descriptors)
        rsc, rsc_before = open_original_file(kit, RSC_NAME, RSC_SIZE, descriptors)
        digest = small_rsc_digest(rsc)
        if digest != RSC_SHA:
            raise ValueError("SI9B_SMALL_RSC_HASH_REQUIRED")
        file_current(xfer, TAR_NAME, tar, tar_before, TAR_SIZE)
        file_current(kit, RSC_NAME, rsc, rsc_before, RSC_SIZE)
        namespace_current(xfer, kit)
        report["directories_after"] = original_directories(data, xfer, kit, expected)
        report["data_after"] = report["directories_after"]["data"]
        report["tar"] = {"name": TAR_NAME, "identity": tar_before[0], "bytes": TAR_SIZE,
                         "nlink": 1, "mode": 0o644, "content_read": False,
                         "sha256_status": "NOT_READ_OR_HASHED_METADATA_ONLY"}
        report["rsc"] = {"name": RSC_NAME, "identity": rsc_before[0], "bytes": RSC_SIZE,
                         "nlink": 1, "mode": 0o644, "sha256": digest,
                         "body_emitted": False}
        report["sidecars"] = "ALL_FOUR_SYNC_NEW_PREV_ABSENT"
        report["status"] = "ORIGINAL_IDS_FILES_JOINED_DATA_ONLY"
    except BaseException as failure:
        report["failure_type"] = type(failure).__name__
    finally:
        if descriptors and expected is not None:
            try:
                report["data_after"] = data_current(descriptors[0], expected["data"])
                if len(descriptors) >= 3:
                    report["directories_after"] = original_directories(
                        descriptors[0], descriptors[1], descriptors[2], expected)
            except BaseException as failure:
                report["directory_after_failure_type"] = type(failure).__name__
                report["status"] = "HOLD"
        for fd in reversed(descriptors):
            try:
                os.close(fd)
            except OSError as failure:
                report["close_failure_type"] = type(failure).__name__
                report["status"] = "HOLD"
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "ORIGINAL_IDS_FILES_JOINED_DATA_ONLY" else 1


raise SystemExit(main())
