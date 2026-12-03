"""Closed Core Trade component courier; no selector, command, UID or path API.

Only linux_gate's protected Root-role dispatcher calls run(). The same ten
existing SCENARIOS execute with native=True under actual kernel UID0, which is
already allowed by CoreServer. This is component evidence, not Hub/Portal E2E.
"""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import errno
import hashlib
import importlib
import io
import json
import os
import re
import signal
import stat
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, cast

CASE = "core-trade"
FORMAT = "linux-gate.root-control.core-trade.v1"
PAYLOAD_FORMAT = "linux-gate.core-trade-payload.v1"
FIXTURE = "tests/unit/service/trade_core_native_controls.py"
FIXTURE_SHA256 = "9bdd0135d628176c6373a390d9d37d8e90e2cafb59ca1acc9a6b9696fcdd1933"
NATIVE = "core-trade-native"
REPORT_FD = 4
MAX_REPORT = 32768
MAX_WHEEL = 32 * 1024 * 1024
MAX_EXPANDED = 128 * 1024 * 1024
MAX_ENTRIES = 20000
ELF_HEADER_BYTES = 64
ELF_AARCH64 = 183
TEMP_MODE = 0o700
SCENARIOS = (
    "scalar_pages_and_detail",
    "exact_page_revision_refusal",
    "legacy_stream_is_unchanged",
    "selected_details_all_tickers_and_global_listing",
    "two_feed_loss_counts_and_contiguous_sequence",
    "selected_listing_change_is_not_duplicated",
    "selected_print_candle_interest_and_unavailable",
    "partial_admission_retires_actual_acquired_resources",
    "service_cancel_joins_feeds_and_borrows",
    "blocked_native_writer_stops_pulling_and_retires",
)
# Generated from the actual core.lock import closure plus the existing five
# Native55 pytest wheels. No install hooks, .pth files or existing user venv.
WHEELS: dict[str, str] = {
    "annotated_types-0.8.0-py3-none-any.whl": (
        "f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0"
    ),
    "anyio-4.16.0-py3-none-any.whl": (
        "c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026"
    ),
    "cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl": (
        "58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1"
    ),
    "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl": (
        "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04"
    ),
    "h11-0.16.0-py3-none-any.whl": (
        "63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86"
    ),
    "httpcore2-2.13.1-py3-none-any.whl": (
        "e1e05d4f25f7d7d496bfb96748f6f4b67657b03da069b3a68c36069f3db73d0a"
    ),
    "httpx2-2.13.1-py3-none-any.whl": (
        "6dff50fabc270ee5fd25d845d0b078ed20564579744d6d962850975996d2f9a4"
    ),
    "idna-3.20-py3-none-any.whl": (
        "ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c"
    ),
    "iniconfig-2.3.0-py3-none-any.whl": (
        "f631c04d2c48c52b84d0d0549c99ff3859c98df65b3101406327ecc7d53fbf12"
    ),
    "packaging-26.3-py3-none-any.whl": (
        "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c"
    ),
    "pluggy-1.6.0-py3-none-any.whl": (
        "e920276dd6813095e9377c0bc5566d94c932c33b27a3e3945d8389c374dd4746"
    ),
    "pycparser-3.0-py3-none-any.whl": (
        "b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992"
    ),
    "pydantic-2.13.5-py3-none-any.whl": (
        "346a034f080da3755d8e9cb5e00e8b07de1d39e4f6e2c87d8ab7cafa0b269a73"
    ),
    ("pydantic_core-2.46.5-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"): (
        "5086029a57366b8cf81b130a43908738095c270c21a8d7f0e8bdfdb89718e2f3"
    ),
    "pygments-2.21.0-py3-none-any.whl": (
        "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9"
    ),
    "pytest-9.1.1-py3-none-any.whl": (
        "37a86b45efb9a47a61a36449063e8e18d0cab3161329fc099eb21783169c4f0c"
    ),
    "truststore-0.10.4-py3-none-any.whl": (
        "adaeaecf1cbb5f4de3b1959b42d41f6fab57b2b1666adb59e89cb0b53361d981"
    ),
    "typing_extensions-4.16.0-py3-none-any.whl": (
        "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"
    ),
    "typing_inspection-0.4.4-py3-none-any.whl": (
        "65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147"
    ),
    (
        "websockets-17.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylin"
        "ux_2_28_aarch64.whl"
    ): ("c63ff5a21f26bd0e6a8464b53fadbe174825c8718ac14180df45665eaacdb6af"),
}


def require(condition: object) -> None:
    if not condition:
        raise RuntimeError("CORE_TRADE_NATIVE_REFUSED")


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in rows:
        require(key not in result)
        result[key] = value
    return result


def validate_source(source: dict[str, bytes]) -> None:
    require(hashlib.sha256(source.get(FIXTURE, b"")).hexdigest() == FIXTURE_SHA256)
    for name in (
        "tests/support/journal_wait.py",
        "tests/unit/service/test_trade_wire.py",
        "tests/unit/service/test_trade_wire_page_capacity.py",
        "tests/unit/domain/data/exchange_rows_fapi.json",
        "tests/unit/domain/data/exchange_rows_dapi.json",
        "src/trader/sys/service/server.py",
        "src/trader_domain/trade_display.py",
        "src/trader_domain/trade_page_budget.py",
    ):
        require(name in source)


def payload_document(raw: bytes) -> dict[str, Any]:
    require(0 < len(raw) <= 2 * 1024 * 1024)
    document = json.loads(raw, object_pairs_hook=_pairs)
    require(
        type(document) is dict
        and set(document)
        == {"format", "head", "source_archive_sha256", "source_files", "source_sha256", "artifacts"}
    )
    require(document["format"] == PAYLOAD_FORMAT and raw == canonical(document))
    for name, width in (("head", 40), ("source_archive_sha256", 64), ("source_sha256", 64)):
        require(
            type(document[name]) is str
            and re.fullmatch("[0-9a-f]{" + str(width) + "}", document[name])
        )
    sources = document["source_files"]
    require(type(sources) is dict and 0 < len(sources) <= MAX_ENTRIES)
    for name, pin in sources.items():
        require(type(name) is str and name.isascii() and "\\" not in name)
        require(
            not name.startswith("/")
            and all(part not in {"", ".", ".."} for part in name.split("/"))
        )
        require(type(pin) is str and re.fullmatch(r"[0-9a-f]{64}", pin))
    require(hashlib.sha256(canonical(sources)).hexdigest() == document["source_sha256"])
    artifacts = document["artifacts"]
    require(type(artifacts) is dict and set(artifacts) == set(WHEELS))
    for name, row in artifacts.items():
        require(type(row) is dict and set(row) == {"sha256", "size"})
        require(
            row["sha256"] == WHEELS[name]
            and type(row["size"]) is int
            and 0 < row["size"] <= MAX_WHEEL
        )
    return cast("dict[str, Any]", document)


def wheel_files(name: str, data: bytes) -> dict[str, bytes]:
    """Validate pinned wheels as DATA; permit real ARM ELF instead of pure-wheel fiction."""
    require(name in WHEELS and hashlib.sha256(data).hexdigest() == WHEELS[name])
    require(0 < len(data) <= MAX_WHEEL)
    result: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        rows = archive.infolist()
        require(0 < len(rows) <= MAX_ENTRIES and len({row.filename for row in rows}) == len(rows))
        require(sum(row.file_size for row in rows) <= MAX_EXPANDED)
        for row in rows:
            name_in_wheel = row.filename
            path = PurePosixPath(name_in_wheel)
            require(
                name_in_wheel.isascii() and "\\" not in name_in_wheel and not path.is_absolute()
            )
            require(
                all(part not in {"", ".", ".."} for part in name_in_wheel.rstrip("/").split("/"))
            )
            kind = stat.S_IFMT(row.external_attr >> 16)
            require(kind in {0, stat.S_IFREG, stat.S_IFDIR})
            require(not (row.external_attr >> 16) & (stat.S_ISUID | stat.S_ISGID | stat.S_ISVTX))
            require(not row.flag_bits & 1 and row.file_size <= MAX_WHEEL)
            require(path.suffix.lower() not in {".pth", ".pyc", ".pyo", ".pyd", ".dll", ".exe"})
            require(not any(part.endswith(".data") for part in path.parts))
            if row.is_dir():
                continue
            value = archive.read(row)
            require(len(value) == row.file_size)
            if path.suffix == ".so":
                require("aarch64" in name and value[:6] == b"\x7fELF\x02\x01")
                require(
                    len(value) >= ELF_HEADER_BYTES
                    and int.from_bytes(value[18:20], "little") == ELF_AARCH64
                )
            result[name_in_wheel] = value
    return result


def fresh_artifacts(source: dict[str, bytes], cache: Path) -> dict[str, bytes]:
    validate_source(source)
    directory = cache / "integration/p6-core-trade-native-01a20b61/wheels"
    result = {}
    for name in WHEELS:
        path = directory / name
        before = path.lstat()
        require(
            stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= MAX_WHEEL
        )
        data = path.read_bytes()
        wheel_files(name, data)
        after = path.lstat()
        fields = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_uid",
            "st_gid",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        require(all(getattr(before, key) == getattr(after, key) for key in fields))
        result[name] = data
    return result


def _identity(meta: os.stat_result) -> tuple[int, int, int, int, int]:
    return meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid


def _directory(fd: int, path: Path) -> tuple[int, int, int, int, int]:
    meta = os.fstat(fd)
    require(stat.S_ISDIR(meta.st_mode) and (meta.st_uid, meta.st_gid) == (0, 0))
    require(stat.S_IMODE(meta.st_mode) == TEMP_MODE and _identity(meta) == _identity(path.lstat()))
    return _identity(meta)


def _retire_tree(parent: int, name: str, directory: int, device: int) -> None:
    """No child survives this point; unlink only the held, private owned subtree."""
    expected = _identity(os.fstat(directory))
    require(expected == _identity(os.stat(name, dir_fd=parent, follow_symlinks=False)))
    require(expected[0] == device and expected[3:] == (0, 0))
    os.fchmod(directory, 0o700)
    for entry in os.listdir(directory):
        meta = os.stat(entry, dir_fd=directory, follow_symlinks=False)
        require(meta.st_dev == device and (meta.st_uid, meta.st_gid) == (0, 0))
        if stat.S_ISDIR(meta.st_mode):
            child = os.open(
                entry, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
            )
            try:
                _retire_tree(directory, entry, child, device)
            finally:
                os.close(child)
        else:
            require(stat.S_ISREG(meta.st_mode) or stat.S_ISSOCK(meta.st_mode))
            os.unlink(entry, dir_fd=directory)
    current = os.fstat(directory)
    require((current.st_dev, current.st_ino) == expected[:2])
    require(
        (current.st_dev, current.st_ino)
        == (
            os.stat(name, dir_fd=parent, follow_symlinks=False).st_dev,
            os.stat(name, dir_fd=parent, follow_symlinks=False).st_ino,
        )
    )
    os.rmdir(name, dir_fd=parent)
    os.fsync(parent)


def prove_removed(directory: int) -> None:
    try:
        os.stat(NATIVE, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise RuntimeError("CORE_TRADE_NATIVE_RETIREMENT_UNCONFIRMED")


def _caps() -> dict[str, int]:
    rows = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines()
        if ":" in line
    )
    result = {
        key: int(rows[key].strip(), 16)
        for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
    }
    require(all(value == 0 for value in result.values()) and rows["NoNewPrivs"].strip() == "1")
    return result


def _drop_caps(parent: int) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    require(libc.prctl(1, signal.SIGKILL, 0, 0, 0) == 0)
    require(os.getppid() == parent)
    os.setsid()
    for capability in range(64):
        require(libc.prctl(24, capability, 0, 0, 0) == 0 or ctypes.get_errno() == errno.EINVAL)
    require(libc.prctl(47, 4, 0, 0, 0) == 0)
    os.setgroups([])
    header = (ctypes.c_uint32 * 2)(0x20080522, 0)
    values = (ctypes.c_uint32 * 6)()
    require(libc.capset(header, values) == 0)
    require(libc.prctl(38, 1, 0, 0, 0) == 0)
    _caps()


def _child() -> None:
    require(sys.platform == "linux" and os.getresuid() == os.getresgid() == (0, 0, 0))
    require(sys.version_info[:3] == (3, 14, 8) and os.uname().machine == "aarch64")
    require(
        sys.flags.isolated
        and sys.flags.no_site
        and sys.dont_write_bytecode
        and not sys.flags.optimize
    )
    require(os.getgroups() == [] and os.getsid(0) == os.getpgrp() == os.getpid())
    caps = _caps()
    work = Path(__file__).absolute().parent.parent
    base = work.parent.parent
    owner = json.loads((base / "bootstrap-owner.json").read_bytes())
    require(os.getppid() == owner["pid"])
    status = Path(f"/proc/{os.getppid()}/stat").read_bytes().rsplit(b") ", 1)[1].split()
    require(int(status[19]) == owner["start_ticks"])
    require({int(name) for name in os.listdir("/proc/self/fd")} - {0, 1, 2, REPORT_FD} <= {3})  # noqa: PTH208 - held descriptor or closed transient proc descriptor
    # The transient /proc directory enumerator is already closed. FD3 must really be absent.
    try:
        os.fstat(3)
    except OSError as error:
        require(error.errno == errno.EBADF)
    else:
        raise RuntimeError("CORE_TRADE_CHILD_FD_REFUSED")
    packages = base / NATIVE / "packages"
    sys.path[:0] = [str(packages), str(work / "src"), str(work)]
    fixture = importlib.import_module("tests.unit.service.trade_core_native_controls")
    require(tuple(scenario.__name__ for scenario in fixture.SCENARIOS) == SCENARIOS)
    baseline = set(os.listdir("/proc/self/fd"))  # noqa: PTH208 - held descriptor or closed transient proc descriptor
    passed = []
    for scenario in fixture.SCENARIOS:
        with tempfile.TemporaryDirectory(
            prefix="scenario-", dir=base / NATIVE / "run"
        ) as temporary:
            asyncio.run(scenario(Path(temporary), native=True))
        require(set(os.listdir("/proc/self/fd")) == baseline)  # noqa: PTH208 - held descriptor or closed transient proc descriptor
        require(os.getresuid() == os.getresgid() == (0, 0, 0) and _caps() == caps)
        passed.append(scenario.__name__)
    require(not list((base / NATIVE / "run").iterdir()))
    report = {
        "scenarios": passed,
        "native": True,
        "uid": list(os.getresuid()),
        "gid": list(os.getresgid()),
        "caps": caps,
        "nnp": 1,
        "session_owned": True,
        "fd_cleanup": True,
    }
    raw = canonical(report)
    require(len(raw) <= MAX_REPORT)
    while raw:
        size = os.write(REPORT_FD, raw)
        require(size > 0)
        raw = raw[size:]


def run() -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 - one bounded custody/retirement lifetime
    """One existing Root custody scope and one fixed child; no caller arguments."""
    custody = importlib.import_module("_governed_installed_role_control")
    require(sys.platform == "linux" and os.getresuid() == os.getresgid() == (0, 0, 0))
    require(sys.version_info[:3] == (3, 14, 8) and os.uname().machine == "aarch64")
    require(str(Path("/proc/self/fd/3").readlink()) == "anon_inode:[timerfd]")
    custody._role_active(3)  # noqa: SLF001 - existing protected native custody helper
    work = Path(__file__).absolute().parent.parent
    base = work.parent.parent
    require(work == Path.cwd() / "work" and work == base / "source/work")
    require(base.parent == Path("/scratch/linux-gate-installed-role"))
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", base.name))
    directory = payload = native = reader = writer = cleanup = -1
    signals = owner = None
    created = False
    try:
        signals = custody._RoleSignals()  # noqa: SLF001 - existing protected native custody helper
        directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        payload = os.open(
            "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        directory_identity = _directory(directory, base)
        payload_identity = _directory(payload, base / "payload")
        raw_document = custody._role_file_bytes(  # noqa: SLF001 - existing protected native custody helper
            directory, "role-payload.json", custody.ROLE_MANIFEST_LIMIT
        )
        document = payload_document(raw_document)
        source = custody._role_source_census(work, document, 3)  # noqa: SLF001 - existing protected native custody helper
        validate_source(source)
        require(set(os.listdir(payload)) == set(WHEELS))  # noqa: PTH208 - held descriptor or closed transient proc descriptor
        artifacts = {}
        files: dict[str, bytes] = {}
        for name, wheel_pin in WHEELS.items():
            data = custody._role_file_bytes(payload, name, MAX_WHEEL)  # noqa: SLF001 - existing protected native custody helper
            members = wheel_files(name, data)
            require(not set(members) & files.keys())
            files.update(members)
            require(sum(map(len, files.values())) <= MAX_EXPANDED)
            require(document["artifacts"][name] == {"sha256": wheel_pin, "size": len(data)})
            artifacts[name] = data
        owner = custody._RoleChildren()  # noqa: SLF001 - existing protected native custody helper
        os.mkdir(NATIVE, mode=0o700, dir_fd=directory)
        created = True
        native = os.open(
            NATIVE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        native_identity = _directory(native, base / NATIVE)
        (base / NATIVE / "packages").mkdir(mode=0o700)
        (base / NATIVE / "run").mkdir(mode=0o700)
        packages = base / NATIVE / "packages"
        for relative, data in files.items():
            custody._role_active(3)  # noqa: SLF001 - existing protected native custody helper
            target = packages / relative
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with target.open("xb") as stream:
                require(stream.write(data) == len(data))
            target.chmod(0o444)
        for path, children, _files in packages.walk(top_down=False):
            for name in children:
                (path / name).chmod(0o555)
        packages.chmod(0o555)
        reader, writer = os.pipe2(os.O_CLOEXEC)
        parent = os.getpid()
        child = os.fork()
        if child == 0:
            try:
                os.close(reader)
                output = os.dup(writer)
                os.dup2(output, REPORT_FD, inheritable=True)
                for entry in Path("/proc/self/fd").iterdir():
                    fd = int(entry.name)
                    if fd > REPORT_FD:
                        with contextlib.suppress(OSError):
                            os.close(fd)
                os.close(3)
                _drop_caps(parent)
                os.execve(  # noqa: S606 - fixed isolated system Python and closed child arguments
                    sys.executable,
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        "-B",
                        str(Path(__file__).absolute()),
                        "--closed-child",
                    ],
                    {
                        "PATH": "/usr/bin:/bin",
                        "LANG": "C.UTF-8",
                        "LC_ALL": "C.UTF-8",
                        "HOME": "/",
                        "PYTHONHASHSEED": "0",
                    },
                )
            finally:
                os._exit(1)
        os.close(writer)
        writer = -1
        chunks = []
        size = 0
        while True:
            custody._ready(reader, 3)  # noqa: SLF001 - existing protected native custody helper
            block = os.read(reader, 4096)
            if not block:
                break
            size += len(block)
            require(size <= MAX_REPORT)
            chunks.append(block)
        require(custody._wait(child, 3) == 0)  # noqa: SLF001 - existing protected native custody helper
        report = json.loads(b"".join(chunks), object_pairs_hook=_pairs)
        expected = {
            "scenarios": list(SCENARIOS),
            "native": True,
            "uid": [0, 0, 0],
            "gid": [0, 0, 0],
            "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
            "nnp": 1,
            "session_owned": True,
            "fd_cleanup": True,
        }
        require(report == expected and b"".join(chunks) == canonical(expected))
        require(custody._role_source_census(work, document, 3) == source)  # noqa: SLF001 - existing protected native custody helper
        require(
            all(
                custody._role_file_bytes(payload, name, MAX_WHEEL) == data  # noqa: SLF001 - existing protected native custody helper
                for name, data in artifacts.items()
            )
        )
        require(
            custody._role_file_bytes(directory, "role-payload.json", custody.ROLE_MANIFEST_LIMIT)  # noqa: SLF001 - existing protected native custody helper
            == raw_document
        )
        require(_directory(directory, base) == directory_identity)
        require(_directory(payload, base / "payload") == payload_identity)
        require(_directory(native, base / NATIVE) == native_identity)
    finally:
        primary = sys.exception()
        failures = []
        if signals is not None:
            signals.retiring = True
        try:
            cleanup = custody._timer(2)  # noqa: SLF001 - existing protected native custody helper
        except BaseException as error:  # noqa: BLE001 - retain every retirement failure and the primary failure
            failures.append(error)
        if owner is not None:
            try:
                owner.retire(cleanup)
            except BaseException as error:  # noqa: BLE001 - retain every retirement failure and the primary failure
                failures.append(error)
        # Never unlink a namespace while descendant retirement is uncertain.
        if created and not failures:
            try:
                require(native >= 0)
                _retire_tree(directory, NATIVE, native, os.fstat(native).st_dev)
                prove_removed(directory)
            except BaseException as error:  # noqa: BLE001 - retain every retirement failure and the primary failure
                failures.append(error)
        for fd in (reader, writer, native, payload, directory, cleanup):
            if fd >= 0:
                try:
                    os.close(fd)
                except BaseException as error:  # noqa: BLE001 - retain every retirement failure and the primary failure
                    failures.append(error)
        if signals is not None:
            try:
                signals.close()
            except BaseException as error:  # noqa: BLE001 - retain every retirement failure and the primary failure
                failures.append(error)
        if failures:
            if primary is None:
                raise RuntimeError(
                    "CORE_TRADE_NATIVE_RETIREMENT_UNCONFIRMED"
                ) from BaseExceptionGroup("retirement", failures)
            primary.add_note("CORE_TRADE_NATIVE_RETIREMENT_UNCONFIRMED")
            for cleanup_failure in failures:
                primary.add_note("cleanup failure: " + type(cleanup_failure).__name__)
    require(signals is not None and not signals.interrupted)
    custody._role_active(3)  # noqa: SLF001 - existing protected native custody helper
    return {
        "format": FORMAT,
        "case": CASE,
        "root_uid": list(os.getresuid()),
        "root_gid": list(os.getresgid()),
        "root_pid": os.getpid(),
        "machine": os.uname().machine,
        "python_version": ".".join(str(v) for v in sys.version_info[:3]),
        "source_head": document["head"],
        "source_sha256": document["source_sha256"],
        "source_files": len(source),
        "payload_files": len(WHEELS),
        "fixture_sha256": FIXTURE_SHA256,
        "child": report,
        "oracle_wait_status": 0,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "production_release_accepted": False,
        "hub_accepted": False,
        "portal_accepted": False,
        "phase_accepted": False,
    }


def findings(  # noqa: PLR0911 - fail-fast closed evidence grammar
    result: dict[str, Any], inputs: dict[str, Any], pins: dict[str, str]
) -> list[str]:
    """Host verdict accepts actual closed report only; count is not a synthetic pass."""
    failure = ["closed native Core Trade component evidence incomplete or mismatched"]
    report = result.get("root_control")
    if type(report) is not dict or result.get("complete") is not True:
        return failure
    pid = report.get("root_pid")
    if type(pid) is not int or pid <= 0:
        return failure
    child = {
        "scenarios": list(SCENARIOS),
        "native": True,
        "uid": [0, 0, 0],
        "gid": [0, 0, 0],
        "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
        "nnp": 1,
        "session_owned": True,
        "fd_cleanup": True,
    }
    expected = {
        "format": FORMAT,
        "case": CASE,
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": pid,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs.get("head"),
        "source_sha256": inputs.get("source_sha256"),
        "source_files": inputs.get("source_files"),
        "payload_files": len(WHEELS),
        "fixture_sha256": FIXTURE_SHA256,
        "child": child,
        "oracle_wait_status": 0,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "production_release_accepted": False,
        "hub_accepted": False,
        "portal_accepted": False,
        "phase_accepted": False,
    }
    if (
        canonical(report) != canonical(expected)
        or result.get("root_control_source") != pins
        or result.get("machine") != "aarch64"
    ):
        return failure
    steps = result.get("steps")
    if type(steps) is not dict or set(steps) != {"snapshot", "root-control", "snapshot-after"}:
        return failure
    if any(
        type(row) is not dict or type(row.get("exit")) is not int or row["exit"] != 0
        for row in steps.values()
    ):
        return failure
    if type(inputs.get("source_files")) is not int or inputs["source_files"] <= 0:
        return failure
    for name, width in (("head", 40), ("source_sha256", 64)):
        if (
            type(inputs.get(name)) is not str
            or re.fullmatch("[0-9a-f]{" + str(width) + "}", inputs[name]) is None
        ):
            return failure
    return []


if __name__ == "__main__":
    require(sys.argv == [__file__, "--closed-child"])
    _child()
