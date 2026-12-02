"""Closed supplemental ARM/root installer fixture; no pytest runner or product action.

Called only by the protected linux_gate courier. This module has no arbitrary
command, source, selector, path, or environment argument. Missing pinned wheels
are refusal. The native fixture and its import closure remain their exact bytes.
"""

from __future__ import annotations

import ast
import contextlib
import ctypes
import dataclasses
import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import secrets
import select
import stat
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType
    from typing import Any

CASE = "cli-installed"
FORMAT = "linux-gate.root-control.cli-installed.v1"
PAYLOAD_FORMAT = "linux-gate.cli-installed-payload.v1"
INTENT = "cli-native-intent.json"
CREATED = "cli-native-created.json"
CREATED_FORMAT = "linux-gate.cli-native-created.v1"
FIXTURE = "tests/unit/deploy/test_brain_cli_install.py"
SOURCE_PINS = {
    "tests/unit/deploy/test_brain_cli_install.py": (
        "24721c392310c68045b03c97bad1455ff55e7062650da7b7d0cfea6cd1e2237f"
    ),
    "deploy/router/brain_cli_install.py": (
        "58893c81cb6eb009550379f5075e2e0b194aa6c40ed4b47461845dadab88a5da"
    ),
    "deploy/router/brain_root_policy.py": (
        "9165fdd4b10a1556f7e014ac5683c02d719319d95ce663a7bb171beb7be32302"
    ),
    "deploy/router/brain_spawn_helper.py": (
        "8379e05f82b986ddf31c46d3088aab3afd5b42122cbb556e3787829233e552db"
    ),
    "deploy/router/trader_release.py": (
        "afb5555b2070dcd58c91a1072931a44142350df3453719068aa0afe5155b37bd"
    ),
    "deploy/router/brain_account_homes.py": (
        "1764b7a80251c7f4c377bcf7128c2201ee29dfbf349fc2fe5c4cd714a9aac9e8"
    ),
    "deploy/router/release_manifest.py": (
        "6cda1dd2ead52f852dfda20119e8307bddb205f0b1cdda5cb6bfc227be4d10bb"
    ),
    "scripts/deploy/build_claude_bundle.py": (
        "bc758690a3ecc75e810e8436bd288501e59a83c6d6b0ec2ebd7d86a269d318ef"
    ),
    "scripts/deploy/verify_claude_bundle.py": (
        "7df1eac3f6ffe53c398053ec51b0b9a34b5bc867dbaef2b442d4edb8a41a5a1a"
    ),
    "scripts/__init__.py": ("b708347552eaa646de67072dc9a3eaf1a09eb0e7c0126f6df12729bc02fcca67"),
    "scripts/deploy/__init__.py": (
        "892eddaa42539ae499ab91404b3048b823b2a1a1262fbd6ea768072b1c51ad85"
    ),
}
WHEELS = {
    "pytest-9.1.1-py3-none-any.whl": (
        "37a86b45efb9a47a61a36449063e8e18d0cab3161329fc099eb21783169c4f0c"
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
    "pygments-2.21.0-py3-none-any.whl": (
        "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9"
    ),
}
CONTROLS = (
    "actual_bin_root_0711_refused_for_install_and_list",
    "actual_provider_directory_0711_refused",
    "actual_intermediate_ancestor_0775_refused_for_install_and_list",
    "actual_intermediate_ancestor_uid1000_refused_for_install_and_list",
    "actual_intermediate_ancestor_symlink_refused_for_install_and_list",
    "actual_intermediate_ancestor_0711_admitted_for_list",
    "actual_bin_root_regular_file_refused_for_install_and_list",
    "actual_provider_regular_file_refused",
    "actual_bin_root_0775_refused",
    "actual_bin_root_symlink_refused_for_install_and_list",
    "actual_bin_root_missing_refused",
    "actual_provider_directory_foreign_owner_refused",
    "actual_provider_directory_symlink_refused",
    "actual_root_install_positive",
    "actual_installed_modes_owners_single_link",
    "actual_tree_sha256_equals_builder_candidate_pin",
    "actual_no_staging_residue",
    "actual_listing_absent_then_installed",
    "actual_rerun_equal_digest_idempotent_same_inodes",
    "actual_changed_target_never_overwritten",
    "actual_foreign_owned_target_never_overwritten",
    "actual_listing_differs_and_refused",
    "actual_concurrent_installer_busy_without_effect",
    "actual_staged_digest_mismatch_cleans_staging",
    "actual_staged_tree_measured_once_before_rename",
    "actual_planted_empty_target_never_replaced",
    "actual_partial_provider_creation_removed_again",
    "actual_unremovable_partial_provider_reported_as_residue",
    "actual_io_failure_removes_own_staging_and_keeps_created_provider",
    "actual_foreign_staging_entry_never_removed_and_reported_as_residue",
    "actual_cancellation_identity_preserved",
    "actual_cancellation_cleanup_debt_visible",
    "actual_postrename_cancellation_keeps_published_tree",
    "actual_unrelated_final_preserved",
    "actual_failed_close_keeps_original_and_retires_all_descriptors",
    "actual_clean_reinstall_after_refusals",
    "actual_intake_intermediate_ancestor_0775_refused",
    "actual_intake_releases_foreign_owner_refused",
    "actual_intake_version_directory_0755_refused",
    "actual_intake_directory_symlink_refused",
    "actual_intake_version_missing_refused",
    "actual_intake_bundle_mode_0644_refused",
    "actual_intake_bundle_second_link_refused",
    "actual_intake_bundle_symlink_refused",
    "actual_intake_bundle_fifo_refused_without_blocking",
    "actual_intake_record_missing_refused",
    "actual_intake_bundle_over_bound_refused",
    "actual_intake_bundle_changed_bytes_refused",
    "actual_intake_record_other_state_refused",
    "actual_intake_bundle_changed_while_read_refused",
    "actual_intake_read_failure_refused",
    "actual_intake_record_over_bound_refused",
    "actual_intake_producer_bytes_installed_and_measured",
    "actual_intake_never_written_by_the_reader",
    "actual_intake_rerun_idempotent",
)
MAX_REPORT = 32768
MAX_WHEEL = 32 * 1024 * 1024
MAX_WHEEL_ENTRIES = 5000
MAX_SOURCE_FILES = 10000
FILE_MODE = 0o444
TEMP_MODE = 0o700
RECORD_LIMIT = 4096
REPORT_FD = 4
IDENTITY_FIELDS = 2


def require(value: object) -> None:
    if not value:
        raise RuntimeError("CLI_NATIVE_CONTROL_REFUSED")


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _close_owned(fd: int, primary: BaseException | None) -> None:
    """One close attempt; never replace the operation error with retirement failure."""
    try:
        os.close(fd)
    except BaseException as error:  # Preserve original cancellation/error identity.
        if primary is None:
            raise
        primary.add_note("CLI_NATIVE_DESCRIPTOR_CLOSE_UNCONFIRMED")
        primary.add_note("cleanup failure: " + type(error).__name__)


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    body = {}
    for key, value in pairs:
        require(key not in body)
        body[key] = value
    return body


def payload_document(raw: bytes) -> dict[str, object]:
    require(type(raw) is bytes and 0 < len(raw) <= 4 * 1024 * 1024)
    document = json.loads(raw, object_pairs_hook=_pairs)
    require(
        type(document) is dict
        and set(document)
        == {"format", "head", "source_archive_sha256", "source_files", "source_sha256", "artifacts"}
    )
    require(document["format"] == PAYLOAD_FORMAT)
    for key, width in (("head", 40), ("source_archive_sha256", 64), ("source_sha256", 64)):
        require(
            type(document[key]) is str
            and re.fullmatch("[0-9a-f]{" + str(width) + "}", document[key]) is not None
        )
    sources = document["source_files"]
    require(type(sources) is dict and 0 < len(sources) <= MAX_SOURCE_FILES)
    require(set(sources) >= set(SOURCE_PINS))
    for name, pin in sources.items():
        require(type(name) is str and name.isascii() and "\\" not in name)
        require(
            not name.startswith("/")
            and all(part not in {"", ".", ".."} for part in name.split("/"))
        )
        require(type(pin) is str and re.fullmatch(r"[0-9a-f]{64}", pin) is not None)
    require(hashlib.sha256(canonical(sources)).hexdigest() == document["source_sha256"])
    artifacts = document["artifacts"]
    require(type(artifacts) is dict and set(artifacts) == set(WHEELS))
    for name, row in artifacts.items():
        require(type(row) is dict and set(row) == {"sha256", "size"})
        require(row["sha256"] == WHEELS[name])
        require(type(row["size"]) is int and 0 < row["size"] <= MAX_WHEEL)
    require(raw == canonical(document))
    return cast("dict[str, object]", document)


def _directory_identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _protected_directory(fd: int, path: Path) -> tuple[int, int, int, int, int]:
    info = os.fstat(fd)
    require(stat.S_ISDIR(info.st_mode) and (info.st_uid, info.st_gid) == (0, 0))
    require(stat.S_IMODE(info.st_mode) == TEMP_MODE)
    identity = _directory_identity(info)
    require(identity == _directory_identity(path.lstat()))
    return identity


def validate_source(source: dict[str, bytes]) -> None:
    require(
        all(
            hashlib.sha256(source.get(name, b"")).hexdigest() == pin
            for name, pin in SOURCE_PINS.items()
        )
    )
    tree = ast.parse(source[FIXTURE].decode("utf-8"))
    native = [
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == "_native_cli_install_main"
    ]
    require(len(native) == 1 and not native[0].decorator_list)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "parametrize"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            require("request" not in {part.strip() for part in node.args[0].value.split(",")})


def validate_wheel(name: str, data: bytes) -> None:
    require(name in WHEELS and hashlib.sha256(data).hexdigest() == WHEELS[name])
    require(0 < len(data) <= MAX_WHEEL)
    distribution, version = name.split("-")[:2]
    prefixes = {distribution + "/", distribution + "-" + version + ".dist-info/"}
    if distribution == "pytest":
        prefixes.add("_pytest/")
    with zipfile.ZipFile(io.BytesIO(data)) as wheel:
        entries = wheel.infolist()
        require(
            0 < len(entries) <= MAX_WHEEL_ENTRIES
            and len({row.filename for row in entries}) == len(entries)
        )
        require(sum(row.file_size for row in entries) <= 64 * 1024 * 1024)
        for row in entries:
            path = PurePosixPath(row.filename)
            require(
                not path.is_absolute()
                and path.parts
                and all(part not in {".", ".."} for part in path.parts)
            )
            require("\\" not in row.filename and "\x00" not in row.filename)
            require(
                any(row.filename.startswith(prefix) for prefix in prefixes)
                or (distribution == "pytest" and row.filename == "py.py")
            )
            require(not stat.S_ISLNK(row.external_attr >> 16) and not row.flag_bits & 1)
            require(path.suffix not in {".pth", ".pyc", ".so", ".pyd", ".dll", ".exe"})
        metadata = wheel.read(distribution + "-" + version + ".dist-info/WHEEL")
        require(b"Root-Is-Purelib: true" in metadata and b"Tag: py3-none-any" in metadata)


def prepare_intent(directory: int) -> dict[str, object]:
    # A pathname is journaled before any child may mkdir. No failure grants deletion
    # authority over an unmeasured inode; its precise possible debt stays recorded.
    name = "brain-cli-install-fixture-" + secrets.token_hex(4)
    try:
        (Path("/run") / name).lstat()
    except FileNotFoundError:
        pass
    else:
        raise RuntimeError("CLI_NATIVE_INTENT_EXISTS")
    row: dict[str, object] = {"format": "linux-gate.cli-native-intent.v1", "name": name}
    raw = canonical(row)
    fd = os.open(
        INTENT,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o444,
        dir_fd=directory,
    )
    try:
        require(os.write(fd, raw) == len(raw))
        os.fchmod(fd, 0o444)
        os.fsync(fd)
    finally:
        _close_owned(fd, sys.exception())
    os.fsync(directory)
    return row


def read_intent(directory: int) -> dict[str, object]:
    fd = os.open(INTENT, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        before = os.fstat(fd)
        require(
            stat.S_ISREG(before.st_mode)
            and (before.st_uid, before.st_gid, before.st_nlink) == (0, 0, 1)
        )
        require(stat.S_IMODE(before.st_mode) == FILE_MODE and 0 < before.st_size <= RECORD_LIMIT)
        raw = os.read(fd, 4097)
        require(len(raw) == before.st_size and not os.read(fd, 1))
        after = os.stat(INTENT, dir_fd=directory, follow_symlinks=False)
        keys = (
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
        require(
            all(
                tuple(getattr(info, key) for key in keys)
                == tuple(getattr(before, key) for key in keys)
                for info in (os.fstat(fd), after)
            )
        )
        row = json.loads(raw)
        require(type(row) is dict and set(row) == {"format", "name"})
        require(row["format"] == "linux-gate.cli-native-intent.v1" and type(row["name"]) is str)
        require(re.fullmatch(r"brain-cli-install-fixture-[a-f0-9]{8}", row["name"]) is not None)
        require(raw == canonical(row))
        return cast("dict[str, object]", row)
    finally:
        _close_owned(fd, sys.exception())


def read_created(directory: int) -> dict[str, object]:
    fd = os.open(CREATED, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        before = os.fstat(fd)
        require(
            stat.S_ISREG(before.st_mode)
            and (before.st_uid, before.st_gid, before.st_nlink) == (0, 0, 1)
        )
        require(stat.S_IMODE(before.st_mode) == FILE_MODE and 0 < before.st_size <= RECORD_LIMIT)
        raw = os.read(fd, 4097)
        require(len(raw) == before.st_size and not os.read(fd, 1))
        after = os.stat(CREATED, dir_fd=directory, follow_symlinks=False)
        keys = (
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
        require(
            all(
                tuple(getattr(info, key) for key in keys)
                == tuple(getattr(before, key) for key in keys)
                for info in (os.fstat(fd), after)
            )
        )
        row = json.loads(raw)
        require(type(row) is dict and set(row) == {"format", "name", "dev", "ino"})
        require(row["format"] == CREATED_FORMAT and type(row["name"]) is str)
        require(re.fullmatch(r"brain-cli-install-fixture-[a-f0-9]{8}", row["name"]) is not None)
        require(all(type(row[key]) is int and row[key] > 0 for key in ("dev", "ino")))
        require(raw == canonical(row))
        return cast("dict[str, object]", row)
    finally:
        _close_owned(fd, sys.exception())


def prove_removed(directory: int) -> dict[str, object]:
    row = read_created(directory)
    require(row["name"] == read_intent(directory)["name"])
    try:
        (Path("/run") / str(row["name"])).lstat()
    except FileNotFoundError:
        return row
    raise RuntimeError("CLI_NATIVE_TEMP_RETIREMENT_UNCONFIRMED")


MODULES = {
    "deploy.router.brain_cli_install": "deploy/router/brain_cli_install.py",
    "deploy.router.brain_root_policy": "deploy/router/brain_root_policy.py",
    "deploy.router.brain_spawn_helper": "deploy/router/brain_spawn_helper.py",
    "deploy.router.trader_release": "deploy/router/trader_release.py",
    "deploy.router.brain_account_homes": "deploy/router/brain_account_homes.py",
    "deploy.router.release_manifest": "deploy/router/release_manifest.py",
    "scripts": "scripts/__init__.py",
    "scripts.deploy": "scripts/deploy/__init__.py",
    "scripts.deploy.build_claude_bundle": "scripts/deploy/build_claude_bundle.py",
    "scripts.deploy.verify_claude_bundle": "scripts/deploy/verify_claude_bundle.py",
}


class _ProjectImports(importlib.abc.MetaPathFinder):
    """Only the pinned fixture import closure; no project source path search."""

    def __init__(self, work: Path) -> None:
        self.work = work

    def find_spec(
        self, fullname: str, _path: object = None, _target: ModuleType | None = None
    ) -> importlib.machinery.ModuleSpec | None:
        if fullname in {"deploy", "deploy.router"}:
            return importlib.machinery.ModuleSpec(fullname, loader=None, is_package=True)
        if fullname in MODULES:
            relative = MODULES[fullname]
            location = self.work / relative
            require(hashlib.sha256(location.read_bytes()).hexdigest() == SOURCE_PINS[relative])
            package = relative.endswith("/__init__.py")
            return importlib.util.spec_from_file_location(
                fullname, location, submodule_search_locations=[] if package else None
            )
        if fullname.split(".", 1)[0] in {"deploy", "scripts", "tests"}:
            raise ModuleNotFoundError("closed native fixture import refused")
        return None


def _child() -> None:  # noqa: PLR0915 - single closed fixture lifetime
    require(sys.platform == "linux" and os.getresuid() == os.getresgid() == (0, 0, 0))
    require(sys.version_info[:3] == (3, 14, 8) and os.uname().machine == "aarch64")
    work = Path(__file__).absolute().parent.parent
    base = work.parent.parent
    payload = base / "payload"
    # -I -S -B provides only the system stdlib. No site/.pth, venv, plugin or conftest runner.
    require(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode)
    require(all("site-packages" not in p and "dist-packages" not in p for p in sys.path))
    sys.path[:0] = [str(payload / name) for name in WHEELS]
    sys.meta_path.insert(0, _ProjectImports(work))
    spec = importlib.util.spec_from_file_location("_closed_native_cli_fixture", work / FIXTURE)
    if spec is None or spec.loader is None:
        raise RuntimeError("CLI_NATIVE_CONTROL_REFUSED")
    loader = spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    original = tempfile.mkdtemp
    candidates = getattr(tempfile, "_get_candidate_names")  # noqa: B009 -- Existing private stdlib naming seam, not caller source.
    created = False
    directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)

    intent: dict[str, object] = {}

    def recorded_temp(*args: object, **kwargs: object) -> str:
        nonlocal created
        require(
            not created
            and not args
            and kwargs == {"prefix": "brain-cli-install-fixture-", "dir": "/run"}
        )
        setattr(tempfile, "_get_candidate_names", lambda: iter((str(intent["name"])[-8:],)))  # noqa: B010 -- Existing private stdlib naming seam, restored below.
        try:
            name = original(prefix="brain-cli-install-fixture-", dir="/run")
        finally:
            setattr(tempfile, "_get_candidate_names", candidates)  # noqa: B010 -- Restore the exact original stdlib naming seam.
        require(Path(name).name == intent["name"])
        info = Path(name).lstat()
        require(
            stat.S_ISDIR(info.st_mode)
            and (info.st_uid, info.st_gid) == (0, 0)
            and stat.S_IMODE(info.st_mode) == TEMP_MODE
        )
        row = {
            "format": CREATED_FORMAT,
            "name": Path(name).name,
            "dev": info.st_dev,
            "ino": info.st_ino,
        }
        require(
            re.fullmatch(r"brain-cli-install-fixture-[a-f0-9]{8}", str(row["name"])) is not None
        )
        fd = os.open(
            CREATED,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o444,
            dir_fd=directory,
        )
        try:
            raw = canonical(row)
            require(os.write(fd, raw) == len(raw))
            os.fchmod(fd, 0o444)
            os.fsync(fd)
        finally:
            _close_owned(fd, sys.exception())
        os.fsync(directory)
        created = True
        return name

    try:
        intent = read_intent(directory)
        setattr(tempfile, "mkdtemp", recorded_temp)  # noqa: B010 -- Existing bounded native fixture wrapper, restored below.
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            loader.exec_module(module)
            module._native_cli_install_main()  # noqa: SLF001 - original fixed fixture entry
        require(created)
        report = json.loads(output.getvalue())
        require(
            report
            == {
                "status": "ROOT_CLI_INSTALL_FIXTURE_PASS",
                "controls": list(CONTROLS),
                "production_release_accepted": False,
                "tree_pin_published": False,
                "activated": False,
                "executed": False,
            }
        )
        prove_removed(directory)
        raw = canonical(report)
        require(len(raw) < MAX_REPORT)
        while raw:
            count = os.write(4, raw)
            require(count > 0)
            raw = raw[count:]
    finally:
        primary = sys.exception()
        failures = []
        try:
            tempfile.mkdtemp = original
        except BaseException as error:  # noqa: BLE001 - first exception keeps its identity
            failures.append(error)
        try:
            os.close(directory)
        except BaseException as error:  # noqa: BLE001 - independent descriptor retirement
            failures.append(error)
        if failures:
            if primary is None:
                raise RuntimeError(
                    "CLI_NATIVE_CHILD_RETIREMENT_UNCONFIRMED"
                ) from BaseExceptionGroup("retirement", failures)
            primary.add_note("CLI_NATIVE_CHILD_RETIREMENT_UNCONFIRMED")
            for cleanup_failure in failures:
                primary.add_note("cleanup failure: " + type(cleanup_failure).__name__)


def run() -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 - one native lifetime/retirement scope
    # This import exists only in the protected courier process; never a caller module/path.
    custody = importlib.import_module("_governed_installed_role_control")

    require(sys.platform == "linux" and os.getresuid() == os.getresgid() == (0, 0, 0))
    require(sys.version_info[:3] == (3, 14, 8) and os.uname().machine == "aarch64")
    timer = 3
    require(str(Path("/proc/self/fd/3").readlink()) == "anon_inode:[timerfd]")
    custody._role_active(timer)  # noqa: SLF001 - original native custody helper
    work = Path(__file__).absolute().parent.parent
    base = work.parent.parent
    require(work == Path.cwd() / "work")
    require(base.parent == Path("/scratch/linux-gate-installed-role"))
    require(work == base / "source/work")
    require(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", base.name) is not None
    )
    directory = payload = -1
    owner = signals = None
    reader = writer = cleanup = -1
    try:
        signals = custody._RoleSignals()  # noqa: SLF001 - original signal retirement scope
        directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        payload = os.open(
            "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        directory_identity = _protected_directory(directory, base)
        payload_identity = _protected_directory(payload, base / "payload")
        document = payload_document(
            custody._role_file_bytes(directory, "role-payload.json", custody.ROLE_MANIFEST_LIMIT)  # noqa: SLF001 - original source/payload custody
        )
        source = custody._role_source_census(work, document, timer)  # noqa: SLF001 - original source/payload custody
        validate_source(source)
        require(set(os.listdir(payload)) == set(WHEELS))  # noqa: PTH208 - held directory descriptor
        artifacts = {}
        for name, pin in WHEELS.items():
            data = custody._role_file_bytes(payload, name, MAX_WHEEL)  # noqa: SLF001 - original source/payload custody
            validate_wheel(name, data)
            artifacts_document = cast("dict[str, dict[str, object]]", document["artifacts"])
            require(artifacts_document[name] == {"sha256": pin, "size": len(data)})
            artifacts[name] = data
        owner = custody._RoleChildren()  # noqa: SLF001 - original native subreaper
        prepare_intent(directory)
        reader, writer = os.pipe2(os.O_CLOEXEC)
        child = os.fork()
        if child == 0:
            status = 1
            try:
                os.close(reader)
                output = os.dup(writer)
                os.dup2(output, 4, inheritable=True)
                for entry in Path("/proc/self/fd").iterdir():
                    fd = int(entry.name)
                    if fd > REPORT_FD:
                        with contextlib.suppress(OSError):
                            os.close(fd)
                os.close(3)  # Outer native timer/subreaper owns the child lifetime.
                os.execve(  # noqa: S606 - fixed system Python and closed arguments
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
                os._exit(status)
        closing, writer = writer, -1
        os.close(closing)
        chunks = []
        size = 0
        while True:
            custody._ready(reader, timer)  # noqa: SLF001 - original kernel timer
            block = os.read(reader, 4096)
            if not block:
                break
            size += len(block)
            require(size <= MAX_REPORT)
            chunks.append(block)
        require(custody._wait(child, timer) == 0)  # noqa: SLF001 - original owned native wait
        raw = b"".join(chunks)
        expected = {
            "status": "ROOT_CLI_INSTALL_FIXTURE_PASS",
            "controls": list(CONTROLS),
            "production_release_accepted": False,
            "tree_pin_published": False,
            "activated": False,
            "executed": False,
        }
        require(raw == canonical(expected))
        removed = prove_removed(directory)
        require(custody._role_source_census(work, document, timer) == source)  # noqa: SLF001 - original source/payload custody
        require(
            all(
                custody._role_file_bytes(payload, name, MAX_WHEEL) == data  # noqa: SLF001 - original source/payload custody
                for name, data in artifacts.items()
            )
        )
        require(
            custody._role_file_bytes(directory, "role-payload.json", custody.ROLE_MANIFEST_LIMIT)  # noqa: SLF001 - original source/payload custody
            == canonical(document)
        )
        require(_protected_directory(directory, base) == directory_identity)
        require(_protected_directory(payload, base / "payload") == payload_identity)
    finally:
        primary = sys.exception()
        if signals is not None:
            signals.retiring = True
        failures = []
        try:
            cleanup = custody._timer(2)  # noqa: SLF001 - one existing two-second retirement allowance
        except BaseException as error:  # noqa: BLE001 - finish every owned retirement
            failures.append(error)
        if owner is not None:
            try:
                owner.retire(cleanup)
            except BaseException as error:  # noqa: BLE001 - finish every owned retirement
                failures.append(error)
        for fd in (reader, writer, payload, directory, cleanup):
            if fd >= 0:
                try:
                    os.close(fd)
                except BaseException as error:  # noqa: BLE001 - finish every owned retirement
                    failures.append(error)
        if signals is not None:
            try:
                signals.close()
            except BaseException as error:  # noqa: BLE001 - retain independent retirement failures
                failures.append(error)
        if failures:
            if primary is None:
                raise RuntimeError("CLI_NATIVE_RETIREMENT_UNCONFIRMED") from BaseExceptionGroup(
                    "retirement", failures
                )
            primary.add_note("CLI_NATIVE_RETIREMENT_UNCONFIRMED")
            for cleanup_failure in failures:
                primary.add_note("cleanup failure: " + type(cleanup_failure).__name__)
    require(signals is not None and not signals.interrupted)
    custody._role_active(timer)  # noqa: SLF001 - original native custody helper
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
        "fixture_sha256": SOURCE_PINS[FIXTURE],
        "controls": list(CONTROLS),
        "oracle_wait_status": 0,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "removed_prefix": "/run/" + str(removed["name"]),
        "created_identity": [removed["dev"], removed["ino"]],
        "production_release_accepted": False,
        "tree_pin_published": False,
        "activated": False,
        "executed": False,
        "phase_accepted": False,
    }


def _artifact_identity(info: os.stat_result) -> tuple[int, ...]:
    """A read may move access time; every custody and write-change field stays fixed."""
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_nlink,
        info.st_uid,
        info.st_gid,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def fresh_artifacts(source: dict[str, bytes], cache: Path) -> dict[str, bytes]:
    validate_source(source)
    directory = cache / "p7-claude-provider/continuation-20261117/native-control/wheels"
    artifacts = {}
    for name in WHEELS:
        path = directory / name
        info = path.lstat()  # Missing exact wheel is refusal; no fallback/download.
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= MAX_WHEEL)
        data = path.read_bytes()
        validate_wheel(name, data)
        require(_artifact_identity(path.lstat()) == _artifact_identity(info))
        artifacts[name] = data
    return artifacts


def findings(  # noqa: PLR0911 - closed fail-fast evidence grammar
    result: dict[str, object], inputs: dict[str, object], pins: dict[str, str]
) -> list[str]:
    failure = ["closed native installer evidence incomplete or mismatched"]
    report = result.get("root_control")
    if type(report) is not dict or result.get("complete") is not True:
        return failure
    pid = report.get("root_pid")
    removed = report.get("removed_prefix")
    identity = report.get("created_identity")
    if (
        type(pid) is not int
        or pid <= 0
        or type(removed) is not str
        or re.fullmatch(r"/run/brain-cli-install-fixture-[a-f0-9]{8}", removed) is None
    ):
        return failure
    if (
        type(identity) is not list
        or len(identity) != IDENTITY_FIELDS
        or any(type(v) is not int or v <= 0 for v in identity)
    ):
        return failure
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
        "fixture_sha256": SOURCE_PINS[FIXTURE],
        "controls": list(CONTROLS),
        "oracle_wait_status": 0,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "removed_prefix": removed,
        "created_identity": identity,
        "production_release_accepted": False,
        "tree_pin_published": False,
        "activated": False,
        "executed": False,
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
        type(value) is not dict or type(value.get("exit")) is not int or value["exit"] != 0
        for value in steps.values()
    ):
        return failure
    source_files = inputs.get("source_files")
    if type(source_files) is not int or source_files <= 0:
        return failure
    for name, pattern in (("head", r"[0-9a-f]{40}"), ("source_sha256", r"[0-9a-f]{64}")):
        value = inputs.get(name)
        if type(value) is not str or re.fullmatch(pattern, value) is None:
            return failure
    return []


# One DATA-only continuation of the same protected Root courier. These are the
# actual e0db Linux-build bytes; neither the descriptor nor this case approves a CLI.
GROK_TREE_CASE = "grok-private-tree-1.0.52"
GROK_TREE_FORMAT = "linux-gate.root-control.grok-private-tree.v1"
GROK_TREE_PAYLOAD_FORMAT = "linux-gate.grok-private-tree-payload.v1"
GROK_TREE_BUNDLE_NAME = "grok_cli-1.0.52-linux-x86.bundle.tar.gz"
GROK_TREE_BUNDLE_BYTES = 117_883_989
GROK_TREE_BUNDLE_SHA256 = "592fa0a34bdc3ce654421b2a1c7480110863ebf017b389009dff0e1ab9dd8f3e"
GROK_TREE_TAR_SHA256 = "7dc2d5cd2921d4c1c92e4b6cd18fe28952ce58e89aa4ea388fcf9a43a8f0d2d0"
GROK_TREE_SHA256 = "fa75d4060c1a184579518583df244445716711f4f63ca1908de203b6266d3712"
GROK_TREE_STAGE = "grok-data-tree"
GROK_TREE_KEY = ("grok_cli", "1.0.52")


def prove_grok_tree_removed(directory: int) -> None:
    """Only this run's fixed private staging name; no global-prefix census."""
    try:
        os.stat(GROK_TREE_STAGE, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise RuntimeError("GROK_PRIVATE_TREE_RETIREMENT_UNCONFIRMED")


def grok_tree_fresh_artifacts(
    source: dict[str, bytes], cache: Path, *, read: Callable[[Path, int], bytes]
) -> dict[str, bytes]:
    """The single retained public bundle, through the existing host custody reader."""
    for name in MODULES.values():
        if name.startswith("deploy/"):
            require(hashlib.sha256(source.get(name, b"")).hexdigest() == SOURCE_PINS[name])
    path = cache / "p8-cli-artifacts/linux-cli-build-e0db-20261202/run-0001" / GROK_TREE_BUNDLE_NAME
    data = read(path, GROK_TREE_BUNDLE_BYTES)
    require(len(data) == GROK_TREE_BUNDLE_BYTES)
    require(hashlib.sha256(data).hexdigest() == GROK_TREE_BUNDLE_SHA256)
    return {GROK_TREE_BUNDLE_NAME: data}


def _grok_tree_payload(raw: bytes) -> dict[str, object]:
    """Existing courier envelope; exactly one fixed DATA sidecar, never a selector."""
    require(type(raw) is bytes and 0 < len(raw) <= 4 * 1024 * 1024)
    document = json.loads(raw, object_pairs_hook=_pairs)
    require(type(document) is dict)
    require(
        set(document)
        == {"format", "head", "source_archive_sha256", "source_files", "source_sha256", "artifacts"}
    )
    require(document["format"] == GROK_TREE_PAYLOAD_FORMAT)
    for key, width in (("head", 40), ("source_archive_sha256", 64), ("source_sha256", 64)):
        require(
            type(document[key]) is str
            and re.fullmatch("[0-9a-f]{" + str(width) + "}", document[key]) is not None
        )
    sources = document["source_files"]
    require(type(sources) is dict and 0 < len(sources) <= MAX_SOURCE_FILES)
    for name, digest in sources.items():
        require(
            type(name) is str
            and name.isascii()
            and "\\" not in name
            and not name.startswith("/")
            and all(part not in {"", ".", ".."} for part in name.split("/"))
        )
        require(type(digest) is str and re.fullmatch(r"[0-9a-f]{64}", digest) is not None)
    require(hashlib.sha256(canonical(sources)).hexdigest() == document["source_sha256"])
    require(
        canonical(cast("dict[str, object]", document["artifacts"]))
        == canonical(
            {
                GROK_TREE_BUNDLE_NAME: {
                    "sha256": GROK_TREE_BUNDLE_SHA256,
                    "size": GROK_TREE_BUNDLE_BYTES,
                }
            }
        )
    )
    require(raw == canonical(document))
    return cast("dict[str, object]", document)


def _grok_stage_data(install: ModuleType, base: Path, directory: int, data: bytes) -> str:
    """Consume original codec/stage/measurement only; never call install or publish."""
    layout = install._PREPARED_LAYOUTS[GROK_TREE_KEY]  # noqa: SLF001 -- Original fixed DATA descriptor.
    row = layout.bundle
    require(row.tar_sha256 == GROK_TREE_TAR_SHA256)
    require(row.installed_tree_sha256 == GROK_TREE_SHA256 and row.binary_name == "grok")
    digest, binary = cast(
        "tuple[str, bytes]",
        install._private_layout_data(data, *GROK_TREE_KEY),  # noqa: SLF001
    )
    require(digest == GROK_TREE_TAR_SHA256)
    verified = install.VerifiedBundle(*GROK_TREE_KEY, digest, binary)
    state = install._Run()  # noqa: SLF001 -- Same original owned-stage state and descriptors.
    primary: BaseException | None = None
    measured: str | None = None
    try:
        install._stage(directory, GROK_TREE_STAGE, verified, row, state)  # noqa: SLF001
        measured = cast(
            "str",
            install._measure(base / GROK_TREE_STAGE, row, code="INSTALL_TREE_DIGEST"),  # noqa: SLF001
        )
        require(measured == GROK_TREE_SHA256)
    except BaseException as error:  # Retain cancellation and original operation.
        primary = error
        if measured is not None:
            error.add_note("GROK_PRIVATE_TREE_MEASURED sha256=" + measured)
        raise
    finally:
        failures: list[BaseException] = []
        if state.stage is not None:
            try:
                require(install._remove_stage(directory, state.stage, row.binary_name))  # noqa: SLF001
            except BaseException as error:  # noqa: BLE001 -- Still close every owned descriptor.
                failures.append(error)
        try:
            install._close_all(tuple(reversed(state.held)))  # noqa: SLF001
        except BaseException as error:  # noqa: BLE001 -- Original bounded close helper.
            failures.append(error)
        if failures:
            if measured is not None:
                for cleanup_error in failures:
                    cleanup_error.add_note("GROK_PRIVATE_TREE_MEASURED sha256=" + measured)
            if primary is not None:
                raise BaseExceptionGroup("Grok DATA operation and retirement", [primary, *failures])
            raise BaseExceptionGroup("Grok DATA retirement", failures)
    if measured is None:
        raise RuntimeError("GROK_PRIVATE_TREE_MEASUREMENT_MISSING")
    return measured


def run_grok_private_tree() -> dict[str, object]:  # noqa: PLR0915 -- One owned DATA lifetime.
    """One actual bundle to an ephemeral immutable tree in the original protected run."""
    custody = importlib.import_module("_governed_installed_role_control")
    work, base, timer = custody._release_entry()  # noqa: SLF001 -- Existing Root/native entry.
    directory = payload = -1
    signals = None
    finder = _ProjectImports(work)
    primary: BaseException | None = None
    measured: str | None = None
    try:
        signals = custody._RoleSignals()  # noqa: SLF001 -- Original interruption lifecycle.
        directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        payload = os.open(
            "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        identity = _protected_directory(directory, base)
        payload_identity = _protected_directory(payload, base / "payload")
        raw = custody._role_file_bytes(directory, "role-payload.json", custody.ROLE_MANIFEST_LIMIT)  # noqa: SLF001
        document = _grok_tree_payload(raw)
        source = custody._role_source_census(work, document, timer)  # noqa: SLF001
        require(set(os.listdir(payload)) == {GROK_TREE_BUNDLE_NAME})  # noqa: PTH208 -- Held fd.
        data = custody._role_file_bytes(payload, GROK_TREE_BUNDLE_NAME, GROK_TREE_BUNDLE_BYTES)  # noqa: SLF001
        require(len(data) == GROK_TREE_BUNDLE_BYTES)
        require(hashlib.sha256(data).hexdigest() == GROK_TREE_BUNDLE_SHA256)
        custody._role_active(timer)  # noqa: SLF001
        sys.meta_path.insert(0, finder)
        try:
            install = importlib.import_module("deploy.router.brain_cli_install")
            measured = _grok_stage_data(install, base, directory, data)
        finally:
            sys.meta_path.remove(finder)
        custody._role_active(timer)  # noqa: SLF001
        prove_grok_tree_removed(directory)
        require(custody._role_source_census(work, document, timer) == source)  # noqa: SLF001
        require(_protected_directory(directory, base) == identity)
        require(_protected_directory(payload, base / "payload") == payload_identity)
        return {
            "format": GROK_TREE_FORMAT,
            "case": GROK_TREE_CASE,
            "source_head": document["head"],
            "source_sha256": document["source_sha256"],
            "source_files": len(source),
            "bundle_sha256": GROK_TREE_BUNDLE_SHA256,
            "bundle_bytes": GROK_TREE_BUNDLE_BYTES,
            "tar_sha256": GROK_TREE_TAR_SHA256,
            "installed_tree_sha256": measured,
            "data_tree_measured": True,
            "cleanup": "COMPLETE",
            "root_uid": list(os.getresuid()),
            "root_gid": list(os.getresgid()),
            "machine": os.uname().machine,
            "python_version": ".".join(map(str, sys.version_info[:3])),
            "installable": False,
            "installed": False,
            "executed": False,
            "activated": False,
            "phase_accepted": False,
        }
    except BaseException as error:  # First operation remains in failure group.
        primary = error
        if measured is not None:
            error.add_note("GROK_PRIVATE_TREE_MEASURED sha256=" + measured)
        raise
    finally:
        failures: list[BaseException] = []
        if signals is not None:
            signals.retiring = True
            try:
                signals.close()
            except BaseException as error:  # noqa: BLE001 -- Independent retirement.
                failures.append(error)
        for fd in (payload, directory):
            if fd >= 0:
                try:
                    os.close(fd)
                except BaseException as error:  # noqa: BLE001 -- Finish both owned closes.
                    failures.append(error)
        if failures:
            if measured is not None:
                for cleanup_error in failures:
                    cleanup_error.add_note("GROK_PRIVATE_TREE_MEASURED sha256=" + measured)
            raise BaseExceptionGroup(
                "Grok DATA run retirement", ([primary] if primary else []) + failures
            )


def grok_tree_findings(
    result: dict[str, object], inputs: dict[str, object], pins: dict[str, str]
) -> list[str]:
    """Finite DATA measurement, not an installer, approval or phase verdict."""
    expected = {
        "format": GROK_TREE_FORMAT,
        "case": GROK_TREE_CASE,
        "source_head": inputs.get("head"),
        "source_sha256": inputs.get("source_sha256"),
        "source_files": inputs.get("source_files"),
        "bundle_sha256": GROK_TREE_BUNDLE_SHA256,
        "bundle_bytes": GROK_TREE_BUNDLE_BYTES,
        "tar_sha256": GROK_TREE_TAR_SHA256,
        "installed_tree_sha256": GROK_TREE_SHA256,
        "data_tree_measured": True,
        "cleanup": "COMPLETE",
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "machine": "aarch64",
        "python_version": "3.14.8",
        "installable": False,
        "installed": False,
        "executed": False,
        "activated": False,
        "phase_accepted": False,
    }
    report = result.get("root_control")
    if type(report) is not dict:
        return ["closed Grok private DATA tree evidence incomplete or mismatched"]
    steps = result.get("steps")
    if (
        set(pins) != {"linux_gate.py", "linux_si9_root_control.py", "linux_cli_install_control.py"}
        or any(
            type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None
            for value in pins.values()
        )
        or type(inputs.get("source_files")) is not int
        or cast("int", inputs["source_files"]) <= 0
        or any(
            type(inputs.get(key)) is not str
            or re.fullmatch(pattern, cast("str", inputs[key])) is None
            for key, pattern in (("head", r"[0-9a-f]{40}"), ("source_sha256", r"[0-9a-f]{64}"))
        )
        or result.get("complete") is not True
        or canonical(report) != canonical(expected)
        or result.get("root_control_source") != pins
        or result.get("machine") != "aarch64"
        or type(steps) is not dict
        or set(steps) != {"snapshot", "root-control", "snapshot-after"}
        or any(
            type(value) is not dict or type(value.get("exit")) is not int or value["exit"] != 0
            for value in cast("dict[str, dict[str, object]]", steps).values()
        )
    ):
        return ["closed Grok private DATA tree evidence incomplete or mismatched"]
    return []


OLLAMA_SERVER_CASE = "ollama-private-server-0.40.3"
OLLAMA_SERVER_UID = 1109
OLLAMA_SERVER_FORMAT = "linux-gate.root-control.ollama-private-server.v1"
OLLAMA_SERVER_PAYLOAD_FORMAT = "linux-gate.ollama-private-server-payload.v1"
OLLAMA_SERVER_BUNDLE_NAME = "ollama-0.40.3-cpu.bundle.tar.gz"
OLLAMA_SERVER_BUNDLE_BYTES = 18_631_274
OLLAMA_SERVER_BUNDLE_SHA256 = "2c745dec4cd7f325c838023d439f2037a5fe74bd008e510cbca0fc68e362d8ce"
OLLAMA_SERVER_TAR_SHA256 = "bee5b1475bf3e136600444a54dc5fc52c3422fd5fa45eb65317ddf612a1796ef"
OLLAMA_SERVER_TREE_SHA256 = "7ca8fb9c124681eaa3f44aefe5bec647e63b32682c619f40179bc22c5a81f5bb"
OLLAMA_SERVER_MARKER = "ollama-private-server-worker"
OLLAMA_SERVER_MODULES = {
    "deploy.router.brain_cli_install": "deploy/router/brain_cli_install.py",
    "deploy.router.brain_ollama_server": "deploy/router/brain_ollama_server.py",
    "deploy.router.supervisor": "deploy/router/supervisor.py",
    "deploy.router.brain_runtime_policy": "deploy/router/brain_runtime_policy.py",
    "scripts.linux_p6_capabilities": "scripts/linux_p6_capabilities.py",
}


def ollama_server_fresh_artifacts(
    source: dict[str, bytes], cache: Path, *, read: Callable[[Path, int], bytes]
) -> dict[str, bytes]:
    """One retained CPU bundle; no caller-selected artifact, pin or source location."""
    require(set(source) >= set(OLLAMA_SERVER_MODULES.values()))
    path = cache / "p8-cli-artifacts/ollama-0.40.3/cpu-bundles-22787/build-1.tar.gz"
    data = read(path, OLLAMA_SERVER_BUNDLE_BYTES)
    require(len(data) == OLLAMA_SERVER_BUNDLE_BYTES)
    require(hashlib.sha256(data).hexdigest() == OLLAMA_SERVER_BUNDLE_SHA256)
    return {OLLAMA_SERVER_BUNDLE_NAME: data}


def _ollama_server_payload(raw: bytes) -> dict[str, object]:
    """The original canonical courier envelope with one fixed CPU sidecar."""
    require(type(raw) is bytes and 0 < len(raw) <= 4 * 1024 * 1024)
    document = json.loads(raw, object_pairs_hook=_pairs)
    require(type(document) is dict)
    require(
        set(document)
        == {"format", "head", "source_archive_sha256", "source_files", "source_sha256", "artifacts"}
    )
    require(document["format"] == OLLAMA_SERVER_PAYLOAD_FORMAT)
    for key, width in (("head", 40), ("source_archive_sha256", 64), ("source_sha256", 64)):
        require(
            type(document[key]) is str
            and re.fullmatch("[0-9a-f]{" + str(width) + "}", document[key]) is not None
        )
    sources = document["source_files"]
    require(type(sources) is dict and 0 < len(sources) <= MAX_SOURCE_FILES)
    require(set(sources) >= set(OLLAMA_SERVER_MODULES.values()))
    for name, digest in sources.items():
        require(
            type(name) is str
            and name.isascii()
            and "\\" not in name
            and not name.startswith("/")
            and all(part not in {"", ".", ".."} for part in name.split("/"))
        )
        require(type(digest) is str and re.fullmatch(r"[0-9a-f]{64}", digest) is not None)
    require(hashlib.sha256(canonical(sources)).hexdigest() == document["source_sha256"])
    require(
        canonical(document["artifacts"])
        == canonical(
            {
                OLLAMA_SERVER_BUNDLE_NAME: {
                    "sha256": OLLAMA_SERVER_BUNDLE_SHA256,
                    "size": OLLAMA_SERVER_BUNDLE_BYTES,
                }
            }
        )
    )
    require(raw == canonical(document))
    return cast("dict[str, object]", document)


class _OllamaProjectImports(_ProjectImports):
    """Fixed additional modules from the same already verified frozen source pack."""

    def __init__(self, work: Path, source: dict[str, bytes]) -> None:
        super().__init__(work)
        self.source = source

    def find_spec(
        self, fullname: str, path: object = None, target: ModuleType | None = None
    ) -> importlib.machinery.ModuleSpec | None:
        if fullname in OLLAMA_SERVER_MODULES:
            relative = OLLAMA_SERVER_MODULES[fullname]
            location = self.work / relative
            require(location.read_bytes() == self.source[relative])
            return importlib.util.spec_from_file_location(fullname, location)
        return super().find_spec(fullname, path, target)


def prove_ollama_private_server_removed(directory: int) -> None:
    """No credentials or directory content is read; only this owned worker marker."""
    try:
        os.stat(OLLAMA_SERVER_MARKER, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise RuntimeError("OLLAMA_PRIVATE_SERVER_RETIREMENT_UNCONFIRMED")


def _ollama_observation(value: object) -> bool:
    if type(value) is not dict or set(value) != {
        "pid",
        "start_ticks",
        "uid",
        "binary_identity",
        "tree_sha256",
        "expected_installed_version",
        "observed_server_version",
        "listener_inode",
        "connection_inode",
        "cgroup_membership",
        "cgroup_identity",
        "measured_mono_ns",
    }:
        return False
    for name in ("pid", "start_ticks", "listener_inode", "connection_inode", "measured_mono_ns"):
        if type(value[name]) is not int or value[name] <= 0:
            return False
    if (
        type(value["uid"]) is not int
        or value["uid"] != OLLAMA_SERVER_UID
        or value["tree_sha256"] != OLLAMA_SERVER_TREE_SHA256
        or value["expected_installed_version"] != "0.40.3"
        or value["observed_server_version"] != "0.40.3"
    ):
        return False
    for name, minimum in (("binary_identity", 2), ("cgroup_identity", 5)):
        values = value[name]
        if type(values) is not list or len(values) < minimum:
            return False
        if any(type(item) is not int or item < 0 for item in values):
            return False
    group = value["cgroup_membership"]
    return type(group) is list and all(
        type(part) is str
        and part.isascii()
        and part not in {"", ".", ".."}
        and "/" not in part
        and "\x00" not in part
        for part in group
    )


def ollama_server_findings(
    result: dict[str, object], inputs: dict[str, object], pins: dict[str, str]
) -> list[str]:
    """One private server witness, never installation, inference or a phase result."""
    expected = {
        "format": OLLAMA_SERVER_FORMAT,
        "case": OLLAMA_SERVER_CASE,
        "source_head": inputs.get("head"),
        "source_sha256": inputs.get("source_sha256"),
        "source_files": inputs.get("source_files"),
        "bundle_sha256": OLLAMA_SERVER_BUNDLE_SHA256,
        "bundle_bytes": OLLAMA_SERVER_BUNDLE_BYTES,
        "tar_sha256": OLLAMA_SERVER_TAR_SHA256,
        "private_tree_sha256": OLLAMA_SERVER_TREE_SHA256,
        "observed_server_version": "0.40.3",
        "server_uid": 1109,
        "server_executed": True,
        "same_owned_process_socket_version": True,
        "mount_namespace_changed": True,
        "parent_mount_and_data_unchanged": True,
        "server_and_descendants_reaped": True,
        "private_mounts_unmounted": True,
        "cleanup": "COMPLETE",
        "machine": "aarch64",
        "python_version": "3.14.8",
        "installed": False,
        "activated": False,
        "models_loaded": False,
        "model_executed": False,
        "ai_available": False,
        "phase_accepted": False,
    }
    report = result.get("root_control")
    if type(report) is not dict or not _ollama_observation(report.get("observation")):
        return ["closed Ollama private server witness incomplete or mismatched"]
    expected["observation"] = report["observation"]
    cli = report.get("cli_version_observation")
    if not _ollama_cli_observation(cli):
        return ["closed Ollama private server witness incomplete or mismatched"]
    cli = cast("dict[str, object]", cli)
    if (
        cli["observed_cli_version"] != "0.40.3"
        or cli["wait_status"] != 0
        or cli["pid"] == cast("dict[str, object]", report["observation"])["pid"]
    ):
        return ["closed Ollama private server witness incomplete or mismatched"]
    expected["cli_version_observation"] = cli
    steps = result.get("steps")
    if (
        type(inputs.get("source_files")) is not int
        or cast("int", inputs["source_files"]) <= 0
        or any(
            type(inputs.get(key)) is not str
            or re.fullmatch(pattern, cast("str", inputs[key])) is None
            for key, pattern in (("head", r"[0-9a-f]{40}"), ("source_sha256", r"[0-9a-f]{64}"))
        )
        or set(pins)
        != {"linux_gate.py", "linux_si9_root_control.py", "linux_cli_install_control.py"}
        or any(
            type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None
            for value in pins.values()
        )
        or result.get("complete") is not True
        or result.get("machine") != "aarch64"
        or result.get("root_control_source") != pins
        or canonical(report) != canonical(expected)
        or type(steps) is not dict
        or set(steps) != {"snapshot", "root-control", "snapshot-after"}
        or any(
            type(value) is not dict or type(value.get("exit")) is not int or value["exit"] != 0
            for value in cast("dict[str, dict[str, object]]", steps).values()
        )
    ):
        return ["closed Ollama private server witness incomplete or mismatched"]
    return []


@dataclasses.dataclass(frozen=True)
class _VersionWitnessLimits:
    """Explicit version-only fixture DATA; never selected inference settings."""

    num_thread: int
    num_ctx: int
    num_predict: int
    timeout_s: int
    max_response_bytes: int


class _WitnessClock(Protocol):
    def mono_ns(self) -> int: ...


class _WitnessSignals(Protocol):
    interrupted: bool
    retiring: bool


class _WitnessChild(Protocol):
    @property
    def pid(self) -> int: ...

    @property
    def pid_fd(self) -> int | None: ...

    @property
    def log_fd(self) -> int: ...


class _WitnessOwner(Protocol):
    @property
    def version_timeout_ms(self) -> int: ...

    def observe(self, *, deadline_ns: int | None = None) -> object: ...

    def check(self) -> object: ...

    def close(self) -> None: ...


def _ollama_library() -> ctypes.CDLL:
    library = ctypes.CDLL(None, use_errno=True)
    library.unshare.argtypes = (ctypes.c_int,)
    library.unshare.restype = ctypes.c_int
    library.mount.argtypes = (
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_ulong,
        ctypes.c_char_p,
    )
    library.mount.restype = ctypes.c_int
    library.umount2.argtypes = (ctypes.c_char_p, ctypes.c_int)
    library.umount2.restype = ctypes.c_int
    return library


def _ollama_unmount(library: ctypes.CDLL, name: bytes) -> None:
    ctypes.set_errno(0)
    if library.umount2(name, 0) != 0:
        raise OSError(ctypes.get_errno(), "OLLAMA_PRIVATE_NORMAL_UNMOUNT")


def _ollama_namespace(library: ctypes.CDLL, capabilities: ModuleType) -> dict[str, object]:
    before = Path("/proc/self/ns/mnt").stat()
    result = capabilities._unshare(library, capabilities._CLONE_NEWNS)  # noqa: SLF001 -- Existing measured primitive.
    if result.get("status") != "OK":
        raise OSError(result.get("errno", 0), "OLLAMA_PRIVATE_UNSHARE_REFUSED")
    after = Path("/proc/self/ns/mnt").stat()
    require((before.st_dev, before.st_ino) != (after.st_dev, after.st_ino))
    flags = capabilities._MS_REC | capabilities._MS_PRIVATE  # noqa: SLF001
    capabilities._mount(  # noqa: SLF001 -- Original recursive-private mount primitive.
        library,
        None,
        b"/",
        None,
        flags,
        None,
    )
    return {
        "before": [before.st_dev, before.st_ino],
        "after": [after.st_dev, after.st_ino],
        "unshare": result,
    }


def _ollama_private_data(
    library: ctypes.CDLL, capabilities: ModuleType, mounts: list[bytes]
) -> None:
    # DATA remains non-executable; only the independently pinned CPU submount is executable.
    capabilities._mount(  # noqa: SLF001 -- Same fixed native primitive, worker-private /data only.
        library,
        b"tmpfs",
        b"/data",
        b"tmpfs",
        capabilities._MS_NOSUID | capabilities._MS_NODEV | capabilities._MS_NOEXEC,  # noqa: SLF001 -- Original non-executable DATA flags.
        b"mode=0755",
    )
    mounts.append(b"/data")
    Path("/data/bin").mkdir(mode=0o755)
    Path("/data/ollama").mkdir(mode=0o700)
    os.chown("/data/ollama", OLLAMA_SERVER_UID, OLLAMA_SERVER_UID)
    Path("/data/ollama/models").mkdir(mode=0o700)
    os.chown("/data/ollama/models", OLLAMA_SERVER_UID, OLLAMA_SERVER_UID)


def _ollama_readonly_cpu(
    library: ctypes.CDLL, capabilities: ModuleType, mounts: list[bytes]
) -> None:
    target = b"/data/bin/ollama/0.40.3"
    capabilities._mount(library, target, target, None, 4096, None)  # noqa: SLF001 -- Fixed MS_BIND.
    mounts.append(target)
    capabilities._mount(  # noqa: SLF001 -- Fixed read-only executable CPU bind, no other DATA execute grant.
        library,
        None,
        target,
        None,
        4096 | 32 | 1 | capabilities._MS_NOSUID | capabilities._MS_NODEV,  # noqa: SLF001 -- Fixed CPU submount flags.
        None,
    )
    require(bool(os.statvfs(os.fsdecode(target)).f_flag & os.ST_RDONLY))


def _ollama_wait_observation(
    custody: ModuleType,
    server: ModuleType,
    owner: _WitnessOwner,
    child: _WitnessChild,
    clock: _WitnessClock,
    timer: int,
    frame_timeout_ms: int,
) -> object:
    """Kernel/log readiness events only trigger the paired proof; no log grants readiness."""
    pidfd = child.pid_fd
    require(pidfd is not None)
    if pidfd is None:
        raise RuntimeError("OLLAMA_PRIVATE_PIDFD_MISSING")
    deadline = clock.mono_ns() + owner.version_timeout_ms * 1_000_000
    total = 0
    while True:
        custody._role_active(timer)  # noqa: SLF001 -- Original immutable run timer.
        if clock.mono_ns() >= deadline:
            raise RuntimeError("OLLAMA_PRIVATE_SERVER_START_DEADLINE")
        try:
            return owner.observe(deadline_ns=deadline)
        except server.ServerHeldError as error:
            if error.args not in {
                ("SERVER_CHILD_UID",),
                ("SERVER_CHILD_EXECUTABLE",),
                ("SERVER_SOCKET_OWNER",),
            }:
                raise
        # There has been no HTTP attempt without the actual owned listener.
        timeout = min(deadline - clock.mono_ns(), frame_timeout_ms * 1_000_000) / 1_000_000_000
        require(timeout > 0)
        ready, _, _ = select.select([timer, pidfd, child.log_fd], [], [], timeout)
        custody._role_active(timer)  # noqa: SLF001 -- Recheck after every actual event.
        if child.log_fd in ready:
            data = os.read(child.log_fd, MAX_REPORT + 1)
            total += len(data)
            require(data and total <= MAX_REPORT)
            # Discard vendor output; never retain HOME/key/config bytes in a report.
            if b"bind: address already in use" in data:
                raise RuntimeError("OLLAMA_PRIVATE_LISTENER_IN_USE")
        if pidfd in ready:
            raise RuntimeError("OLLAMA_PRIVATE_SERVER_EARLY_EXIT")


def _ollama_unmounts(library: ctypes.CDLL, mounts: list[bytes]) -> list[BaseException]:
    failures: list[BaseException] = []
    for name in reversed(tuple(mounts)):
        try:
            _ollama_unmount(library, name)
            mounts.remove(name)
        except BaseException as error:  # noqa: BLE001 -- Attempt every normal unmount; never lazy detach.
            failures.append(error)
    return failures


_OLLAMA_CLI_LINE_COUNT: Final = 2
_OLLAMA_CLI_OUTPUT_LIMIT: Final = 4096
_OLLAMA_CLI_WAIT_STATUS_MAX: Final = (1 << 16) - 1


@dataclasses.dataclass(slots=True)
class _CliVersionRun:
    child: _WitnessChild | None = None
    observation: dict[str, object] | None = None


def _ollama_parse_cli_version(raw: bytes) -> tuple[str, str]:
    lines = raw.splitlines(keepends=True)
    if (
        len(lines) != _OLLAMA_CLI_LINE_COUNT
        or lines[0] != b"Warning: could not connect to a running Ollama instance\n"
    ):
        raise RuntimeError("CLI_VERSION_UNOBSERVED")
    matched = re.fullmatch(
        rb"Warning: client version is ([0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6})\n", lines[1]
    )
    if matched is None:
        raise RuntimeError("CLI_VERSION_UNOBSERVED")
    return matched[1].decode("ascii"), hashlib.sha256(lines[1]).hexdigest()


def _ollama_cli_output(
    custody: ModuleType, child: _WitnessChild, clock: _WitnessClock, timer: int, deadline: int
) -> bytes:
    pidfd = child.pid_fd
    require(pidfd is not None and not os.get_blocking(child.log_fd))
    if pidfd is None:
        raise RuntimeError("CLI_VERSION_PIDFD_UNAVAILABLE")
    output = bytearray()
    eof = False
    while True:
        custody._role_active(timer)  # noqa: SLF001 -- Original immutable whole-run timer.
        remaining = deadline - clock.mono_ns()
        if remaining <= 0:
            raise RuntimeError("CLI_VERSION_DEADLINE")
        ready, _, _ = select.select(
            [timer, pidfd, *(() if eof else (child.log_fd,))], [], [], remaining / 1_000_000_000
        )
        custody._role_active(timer)  # noqa: SLF001 -- Never consume or renew expiration.
        if child.log_fd in ready or pidfd in ready:
            while not eof:
                try:
                    part = os.read(child.log_fd, _OLLAMA_CLI_OUTPUT_LIMIT + 1 - len(output))
                except BlockingIOError:
                    break
                if not part:
                    eof = True
                    break
                output.extend(part)
                if len(output) > _OLLAMA_CLI_OUTPUT_LIMIT:
                    raise RuntimeError("CLI_VERSION_UNOBSERVED")
        if pidfd in ready:
            if not eof:
                raise RuntimeError("CLI_VERSION_UNOBSERVED")
            return bytes(output)


def _ollama_cli_identity(
    server: ModuleType, child: _WitnessChild, clock: _WitnessClock, deadline: int
) -> tuple[int, int]:
    pidfd = child.pid_fd
    if pidfd is None:
        raise RuntimeError("CLI_VERSION_PIDFD_UNAVAILABLE")
    require(not os.get_inheritable(pidfd))
    require(bool(select.select([pidfd], [], [], 0)[0]))
    proc = Path("/proc") / str(child.pid)
    initial = server._read(proc / "stat", clock=clock, deadline_ns=deadline)  # noqa: SLF001 -- Original bounded proc reader.
    before = server._birth(initial, child.pid, os.getpid())  # noqa: SLF001 -- Before native reap.
    status = server._read(proc / "status", clock=clock, deadline_ns=deadline)  # noqa: SLF001
    server._uids(status, OLLAMA_SERVER_UID)  # noqa: SLF001 -- All four native UID fields must match.
    uid_rows = [
        line.partition(b":")[2].split() for line in status.splitlines() if line.startswith(b"Uid:")
    ]
    uid = int(uid_rows[0][0])
    info = server._read(  # noqa: SLF001 -- Terminal pidfd remains paired until waitpid below.
        Path("/proc/self/fdinfo") / str(pidfd), clock=clock, deadline_ns=deadline
    )
    require(
        [line.split() for line in info.splitlines() if line.startswith(b"Pid:")]
        == [[b"Pid:", str(child.pid).encode("ascii")]]
    )
    final = server._read(proc / "stat", clock=clock, deadline_ns=deadline)  # noqa: SLF001
    after = server._birth(final, child.pid, os.getpid())  # noqa: SLF001 -- Same unreaped child.
    require(before == after and before > 0)
    return cast("int", before), uid


def _ollama_cli_recheck_deadline(clock: _WitnessClock, deadline: int) -> None:
    if clock.mono_ns() >= deadline:
        raise RuntimeError("CLI_VERSION_DEADLINE")


def _ollama_cli_version(  # noqa: PLR0913 -- One same-descriptor/server/child observation lifetime.
    custody: ModuleType,
    kernel: ModuleType,
    server: ModuleType,
    spec: object,
    descriptor: object,
    owner: _WitnessOwner,
    *,
    clock: _WitnessClock,
    timer: int,
    run: _CliVersionRun,
) -> dict[str, object]:
    installed = cast("Any", descriptor)
    service = cast("Any", spec)
    installed.check()
    owner.check()
    original = service.command()
    binary = str(installed.binary)
    require(service.name == "ollama" and service.argv == (binary, "serve"))
    require(original[-2:] == (binary, "serve") and installed.command() == (binary, "serve"))
    deadline = clock.mono_ns() + owner.version_timeout_ms * 1_000_000
    run.child = kernel._fork_exec(  # noqa: SLF001 -- Same setpriv/prlimit/cap drop and original pidfd owner.
        (*original[:-2], binary, "--version"),
        service.cwd,
        service.environment() | {"OLLAMA_HOST": "127.0.0.1:0"},
        None,
        track_pidfd=True,
    )
    child = run.child
    require(child is not None)
    if child is None:
        raise RuntimeError("CLI_VERSION_CHILD_UNAVAILABLE")
    raw = _ollama_cli_output(custody, child, clock, timer, deadline)
    birth, uid = _ollama_cli_identity(server, child, clock, deadline)
    found, status = os.waitpid(child.pid, 0)
    require(found == child.pid)
    actual, line_sha = _ollama_parse_cli_version(raw)
    run.observation = {
        "format": "ollama.private-cli-version.v1",
        "pid": child.pid,
        "start_ticks": birth,
        "uid": uid,
        "observed_cli_version": actual,
        "validated_version_line_sha256": line_sha,
        "wait_status": status,
        "pidfd_terminal": True,
        "reaped": True,
    }
    installed.check()
    _ollama_cli_recheck_deadline(clock, deadline)
    owner.check()
    _ollama_cli_recheck_deadline(clock, deadline)
    custody._role_active(timer)  # noqa: SLF001 -- A completed result cannot override cancellation/deadline.
    _ollama_cli_recheck_deadline(clock, deadline)
    if status != 0:
        raise RuntimeError("CLI_VERSION_FAILED")
    if actual != installed.version:
        raise RuntimeError("CLI_VERSION_UNEXPECTED")
    _ollama_cli_recheck_deadline(clock, deadline)
    return run.observation


def _ollama_cli_observation(value: object) -> bool:
    if type(value) is not dict or set(value) != {
        "format",
        "pid",
        "start_ticks",
        "uid",
        "observed_cli_version",
        "validated_version_line_sha256",
        "wait_status",
        "pidfd_terminal",
        "reaped",
    }:
        return False
    if value["format"] != "ollama.private-cli-version.v1" or value["uid"] != OLLAMA_SERVER_UID:
        return False
    for name in ("pid", "start_ticks"):
        if type(value[name]) is not int or value[name] <= 0:
            return False
    version = value["observed_cli_version"]
    if (
        type(version) is not str
        or re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", version) is None
    ):
        return False
    line = ("Warning: client version is " + version + "\n").encode("ascii")
    return (
        type(value["uid"]) is int
        and type(value["wait_status"]) is int
        and 0 <= value["wait_status"] <= _OLLAMA_CLI_WAIT_STATUS_MAX
        and value["pidfd_terminal"] is True
        and value["reaped"] is True
        and value["validated_version_line_sha256"] == hashlib.sha256(line).hexdigest()
    )


def _ollama_cli_close(
    custody: ModuleType, child: _WitnessChild | None, *, retired: bool
) -> list[BaseException]:
    if not retired or child is None:
        return []
    try:
        custody._role_close(  # noqa: SLF001 -- Original channels only after physical descendant retirement.
            tuple(fd for fd in (child.log_fd, child.pid_fd) if fd is not None and fd >= 0)
        )
    except BaseException as error:  # noqa: BLE001 -- Preserve debt without numeric retry.
        return [error]
    return []


def _ollama_worker_retire(  # noqa: PLR0913 -- One original process/descriptor/mount retirement order.
    custody: ModuleType,
    *,
    install: ModuleType,
    descendants: object,
    child: _WitnessChild | None,
    owner: _WitnessOwner | None,
    descriptor: object,
    state: object,
    library: ctypes.CDLL,
    mounts: list[bytes],
    primary: BaseException | None,
    version_child: _WitnessChild | None = None,
) -> list[BaseException]:
    failures: list[BaseException] = []
    cleanup = -1
    retired = False
    descriptors_closed = False
    try:
        cleanup = custody._role_containment_timer()  # noqa: SLF001 -- Original immutable two-second allowance.
    except BaseException as error:  # noqa: BLE001 -- Still attempt process retirement.
        failures.append(error)
    try:
        cast("Any", descendants).retire(cleanup)
        retired = True
    except BaseException as error:  # noqa: BLE001 -- Never call absent Future/process state proof.
        failures.append(error)
    if retired:
        try:
            if owner is not None:
                owner.close()  # It owns descriptor.close and the original Run FDs exactly once.
            elif descriptor is not None:
                cast("Any", descriptor).close()
            else:
                install._private_ollama_retire(state, original=primary)  # noqa: SLF001 -- Only before descriptor mint.
            descriptors_closed = True
        except BaseException as error:  # noqa: BLE001 -- Preserve debt, do not retry ambiguous descriptors.
            failures.append(error)
    if child is not None:
        try:
            custody._role_close(  # noqa: SLF001 -- Original Child channels, not owner's dup FDs.
                tuple(fd for fd in (child.log_fd, child.pid_fd) if fd is not None and fd >= 0)
            )
        except BaseException as error:  # noqa: BLE001 -- Independent owned-channel retirement.
            failures.append(error)
    if retired and descriptors_closed:
        failures.extend(_ollama_unmounts(library, mounts))
    failures.extend(_ollama_cli_close(custody, version_child, retired=retired))
    if cleanup >= 0:
        try:
            os.close(cleanup)
        except BaseException as error:  # noqa: BLE001 -- Every independent close remains visible.
            failures.append(error)
    return failures


def _ollama_worker(  # noqa: PLR0915 -- One closed immutable-tree/process/mount lifetime.
    custody: ModuleType, base: Path, timer: int, signals: _WitnessSignals
) -> dict[str, object]:
    install = importlib.import_module("deploy.router.brain_cli_install")
    server = importlib.import_module("deploy.router.brain_ollama_server")
    kernel = importlib.import_module("deploy.router.supervisor")
    capabilities = importlib.import_module("scripts.linux_p6_capabilities")
    policy = importlib.import_module("deploy.router.brain_runtime_policy").defaults()
    library = _ollama_library()
    descendants = custody._RoleChildren()  # noqa: SLF001 -- Original exclusive subreaper before any vendor fork.
    mounts: list[bytes] = []
    state = install._Run()  # noqa: SLF001 -- The same actual installer run, never a descriptor DATA shim.
    descriptor = None
    child: _WitnessChild | None = None
    owner: _WitnessOwner | None = None
    version_run = _CliVersionRun()
    completed: dict[str, object] = {}
    primary: BaseException | None = None
    try:
        require(os.getresuid() == (0, 0, 0))
        completed["mount_namespace"] = _ollama_namespace(library, capabilities)
        _ollama_private_data(library, capabilities, mounts)
        payload = os.open(
            base / "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            data = custody._role_file_bytes(  # noqa: SLF001 -- Original bounded public sidecar reader.
                payload, OLLAMA_SERVER_BUNDLE_NAME, OLLAMA_SERVER_BUNDLE_BYTES
            )
        finally:
            os.close(payload)
        require(len(data) == OLLAMA_SERVER_BUNDLE_BYTES)
        require(hashlib.sha256(data).hexdigest() == OLLAMA_SERVER_BUNDLE_SHA256)
        verified = install._private_ollama_bundle(data)  # noqa: SLF001 -- Fixed CPU verifier, no approval mutation.
        _, measured = install._private_ollama_publish(verified, state)  # noqa: SLF001 -- /data is this child's fresh tmpfs.
        require(measured == OLLAMA_SERVER_TREE_SHA256)
        completed["private_tree_sha256"] = measured
        _ollama_readonly_cpu(library, capabilities, mounts)
        descriptor = install._private_ollama_descriptor(state, verified)  # noqa: SLF001 -- Same Run/VerifiedBundle, actual retained FDs.
        spec = kernel.ServiceSpec("ollama", descriptor.command(), Path("/"))
        child = kernel._fork_exec(  # noqa: SLF001 -- Original closed IMAGE command/capability drop.
            spec.command(), spec.cwd, spec.environment(), None, track_pidfd=True
        )
        clock = kernel.NativeClock()
        # VERSION-only fixture boundaries; none is an inference/default configuration.
        limits = _VersionWitnessLimits(1, 1, 1, 60, 1)
        owner = server.OwnedOllamaServer(
            child,
            descriptor,
            limits,
            clock,
            observation_max_age_ms=policy.observation_max_age_ms,
            version_timeout_ms=policy.version_timeout_ms,
            cleanup_timeout_ms=policy.helper_cleanup_timeout_ms,
        )
        observation = _ollama_wait_observation(
            custody, server, owner, child, clock, timer, policy.version_frame_timeout_ms
        )
        completed["observation"] = dataclasses.asdict(cast("Any", observation))
        require(dataclasses.asdict(cast("Any", owner.check())) == completed["observation"])
        completed["cli_version_observation"] = _ollama_cli_version(
            custody,
            kernel,
            server,
            spec,
            descriptor,
            owner,
            clock=clock,
            timer=timer,
            run=version_run,
        )
        custody._role_active(timer)  # noqa: SLF001 -- Completed facts retained even if retirement fails next.
    except BaseException as error:
        primary = error
        if version_run.observation is not None:
            completed["cli_version_observation"] = version_run.observation
        if completed:
            error.add_note(
                "OLLAMA_PRIVATE_SERVER_COMPLETED " + canonical(completed).decode("ascii")
            )
        raise
    finally:
        previous_retiring = signals.retiring
        signals.retiring = True
        try:
            failures = _ollama_worker_retire(
                custody,
                install=install,
                descendants=descendants,
                child=child,
                owner=owner,
                descriptor=descriptor,
                state=state,
                library=library,
                mounts=mounts,
                primary=primary,
                version_child=version_run.child,
            )
            deferred = _ollama_deferred_interrupt(custody, signals, primary)
            first = primary if primary is not None else deferred
            if completed:
                for retained_error in ([deferred] if deferred is not None else []) + failures:
                    retained_error.add_note(
                        "OLLAMA_PRIVATE_SERVER_COMPLETED " + canonical(completed).decode("ascii")
                    )
            if failures:
                raise BaseExceptionGroup(
                    "Ollama private server retirement",
                    ([first] if first is not None else []) + failures,
                )
            if deferred is not None:
                raise deferred
        finally:
            signals.retiring = previous_retiring
    require(not mounts)
    completed["private_mounts_unmounted"] = True
    completed["server_and_descendants_reaped"] = True
    return completed


def _ollama_worker_entry(
    writer: int,
    custody: ModuleType,
    work: Path,
    base: Path,
    timer: int,
    source: dict[str, bytes],
    signals: _WitnessSignals,
) -> None:
    finder = _OllamaProjectImports(work, source)
    sys.meta_path.insert(0, finder)
    status = 1
    body: dict[str, object]
    try:
        completed = _ollama_worker(custody, base, timer, signals)
        body = {"outcome": "OK", "completed": completed}
        status = 0
    except BaseException as error:  # noqa: BLE001 -- Report failed status and closed diagnostics, never suppress cancellation.
        notes: dict[str, object] = {}
        pending = [error]
        while pending:
            item = pending.pop()
            if isinstance(item, BaseExceptionGroup):
                pending.extend(item.exceptions)
            for note in getattr(item, "__notes__", ()):
                prefix = "OLLAMA_PRIVATE_SERVER_COMPLETED "
                if note.startswith(prefix):
                    notes[note] = json.loads(note.removeprefix(prefix))
        body = {
            "outcome": "FAILED",
            "failure_type": type(error).__name__,
            "errno": error.errno if isinstance(error, OSError) else None,
            "completed_notes": list(notes.values()),
            "errors": _ollama_closed_errors(error),
        }
    finally:
        sys.meta_path.remove(finder)
    try:
        raw = canonical(body)
        require(len(raw) <= RECORD_LIMIT and os.write(writer, raw) == len(raw))
    finally:
        os.close(writer)
    os._exit(status)


def _ollama_closed_errors(error: BaseException) -> dict[str, object]:
    """Preserve each original failure code/type/errno without raw vendor text or paths."""
    code = error.args[0] if error.args else None
    return {
        "type": type(error).__name__,
        "code": code if type(code) is str and re.fullmatch(r"[A-Z0-9_]{1,128}", code) else None,
        "errno": error.errno if isinstance(error, OSError) else None,
        "exceptions": [_ollama_closed_errors(item) for item in error.exceptions]
        if isinstance(error, BaseExceptionGroup)
        else [],
    }


def _ollama_deferred_interrupt(
    custody: ModuleType, signals: _WitnessSignals, primary: BaseException | None
) -> BaseException | None:
    if not signals.interrupted:
        return None
    if primary is not None:
        primary.add_note("OLLAMA_PRIVATE_RETIREMENT_INTERRUPTED")
        return None
    return cast("BaseException", custody.ControlError("SBOX_ROLE_CONTROL_INTERRUPTED"))


def _ollama_namespace_record(value: object) -> bool:
    if type(value) is not dict or set(value) != {"before", "after", "unshare"}:
        return False
    if value["unshare"] != {"status": "OK"} or value["before"] == value["after"]:
        return False
    return all(
        type(value[key]) is list
        and len(value[key]) == len(("device", "inode"))
        and all(type(n) is int and n >= 0 for n in value[key])
        for key in ("before", "after")
    )


def _ollama_completed_record(value: object, *, complete: bool) -> bool:
    names = {
        "mount_namespace",
        "private_tree_sha256",
        "observation",
        "private_mounts_unmounted",
        "server_and_descendants_reaped",
    }
    if (
        type(value) is not dict
        or not set(value) <= names | {"cli_version_observation"}
        or (complete and not names <= set(value))
    ):
        return False
    for name, item in value.items():
        if name == "private_tree_sha256" and item != OLLAMA_SERVER_TREE_SHA256:
            return False
        if (name == "observation" and not _ollama_observation(item)) or (
            name == "cli_version_observation" and not _ollama_cli_observation(item)
        ):
            return False
        if (
            name in {"private_mounts_unmounted", "server_and_descendants_reaped"}
            and item is not True
        ):
            return False
        if name == "mount_namespace" and not _ollama_namespace_record(item):
            return False
    return True


def _ollama_error_record(value: object) -> bool:
    if type(value) is not dict or set(value) != {"type", "code", "errno", "exceptions"}:
        return False
    if (
        type(value["type"]) is not str
        or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", value["type"]) is None
    ):
        return False
    if value["code"] is not None and (
        type(value["code"]) is not str or re.fullmatch(r"[A-Z0-9_]{1,128}", value["code"]) is None
    ):
        return False
    if value["errno"] is not None and (type(value["errno"]) is not int or value["errno"] < 0):
        return False
    return type(value["exceptions"]) is list and all(
        _ollama_error_record(item) for item in value["exceptions"]
    )


def _ollama_failed_record(value: dict[str, object]) -> bool:
    if (
        set(value) != {"outcome", "failure_type", "errno", "completed_notes", "errors"}
        or value["outcome"] != "FAILED"
    ):
        return False
    if (
        type(value["failure_type"]) is not str
        or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", value["failure_type"]) is None
    ):
        return False
    if value["errno"] is not None and (type(value["errno"]) is not int or value["errno"] < 0):
        return False
    notes = value["completed_notes"]
    return (
        type(notes) is list
        and all(_ollama_completed_record(item, complete=False) for item in notes)
        and _ollama_error_record(value["errors"])
    )


def _ollama_terminal_body(raw: bytes) -> dict[str, object] | None:
    try:
        value = json.loads(raw, object_pairs_hook=_pairs)
        if type(value) is not dict or canonical(value) != raw:
            return None
        if value.get("outcome") == "OK":
            if set(value) == {"outcome", "completed"} and _ollama_completed_record(
                value["completed"], complete=True
            ):
                return cast("dict[str, object]", value)
            return None
        return cast("dict[str, object]", value) if _ollama_failed_record(value) else None
    except (ValueError, RuntimeError, UnicodeError, RecursionError):
        return None


def _ollama_available_terminal_record(
    reader: int, cleanup: int, prefix: bytes
) -> dict[str, object]:
    """After actual owned reap, observe only bounded nonblocking bytes; never wait."""
    data = bytearray(prefix[: RECORD_LIMIT + 1])
    eof = False
    reason = "MISSING"
    if reader < 0 or cleanup < 0:
        reason = "CHANNEL_OR_ALLOWANCE_UNAVAILABLE"
    else:
        os.set_blocking(reader, False)
        while len(data) <= RECORD_LIMIT:
            if select.select([cleanup], [], [], 0)[0]:
                reason = "CLEANUP_ALLOWANCE_EXPIRED"
                break
            try:
                part = os.read(reader, RECORD_LIMIT + 1 - len(data))
            except BlockingIOError:
                reason = "INCOMPLETE"
                break
            if not part:
                eof = True
                break
            data.extend(part)
    if len(data) > RECORD_LIMIT:
        reason = "OVER_LIMIT"
    elif eof and data:
        value = _ollama_terminal_body(bytes(data))
        if value is not None:
            return {"state": "COMPLETE", "record": value, "reason": None, "fragment_hex": None}
        reason = "INVALID_OR_NONCANONICAL"
    return {"state": "UNKNOWN", "record": None, "reason": reason, "fragment_hex": bytes(data).hex()}


def _ollama_terminal_channels(
    reader: int,
    writer: int,
    pidfd: int,
    cleanup: int,
    data_fd: int,
    *,
    retired: bool,
    prefix: bytes,
) -> tuple[dict[str, object] | None, list[BaseException]]:
    record = None
    failures: list[BaseException] = []
    if retired:
        try:
            record = _ollama_available_terminal_record(reader, cleanup, prefix)
        except BaseException as error:  # noqa: BLE001 -- Keep the first failure and observation debt.
            failures.append(error)
    for descriptor in (reader, writer, pidfd, cleanup, data_fd):
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Attempt each original channel once.
                failures.append(error)
    return record, failures


def _ollama_native(  # noqa: PLR0915 -- Original fork/pipe/pidfd/subreaper and fixed timer scope.
    custody: ModuleType,
    work: Path,
    base: Path,
    timer: int,
    source: dict[str, bytes],
    signals: _WitnessSignals,
) -> dict[str, object]:
    descendants = custody._RoleChildren()  # noqa: SLF001 -- Before worker birth, including escaped server sessions.
    reader = writer = pidfd = cleanup = data_fd = -1
    body: dict[str, object] | None = None
    primary: BaseException | None = None
    terminal_raw = b""
    try:
        before_namespace = Path("/proc/self/ns/mnt").stat()
        before_data = Path("/data").lstat()
        data_fd = os.open("/data", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        reader, writer = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            try:
                os.close(reader)
                _ollama_worker_entry(writer, custody, work, base, timer, source, signals)
            finally:
                os._exit(1)
        closing, writer = writer, -1
        os.close(closing)
        pidfd = os.pidfd_open(pid)
        ready, _, _ = select.select([timer, pidfd], [], [])
        custody._role_active(timer)  # noqa: SLF001 -- Original parent deadline, not a worker success flag.
        require(pidfd in ready)
        found, status = os.waitpid(pid, 0)
        require(found == pid)
        terminal_raw = os.read(reader, RECORD_LIMIT + 1)
        raw = terminal_raw
        require(0 < len(raw) <= RECORD_LIMIT and not os.read(reader, 1))
        value = json.loads(raw, object_pairs_hook=_pairs)
        require(type(value) is dict and raw == canonical(value))
        body = cast("dict[str, object]", value)
        # The archive retains this bounded public observation even on a RED result.
        print("OLLAMA-PRIVATE-WORKER " + raw.decode("ascii"), flush=True)
        require(status == 0 and body.get("outcome") == "OK")
        after_namespace = Path("/proc/self/ns/mnt").stat()
        require(
            (before_namespace.st_dev, before_namespace.st_ino)
            == (after_namespace.st_dev, after_namespace.st_ino)
        )
        require(_directory_identity(before_data) == _directory_identity(os.fstat(data_fd)))
        require(_directory_identity(before_data) == _directory_identity(Path("/data").lstat()))
    except BaseException as error:
        primary = error
        raise
    finally:
        failures: list[BaseException] = []
        previous_retiring = signals.retiring
        signals.retiring = True
        retired = False
        try:
            cleanup = custody._role_containment_timer()  # noqa: SLF001 -- Original fixed allowance, never renewed.
        except BaseException as error:  # noqa: BLE001 -- Still attempt all original owner retirement.
            failures.append(error)
        try:
            descendants.retire(cleanup)
            retired = True
        except BaseException as error:  # noqa: BLE001 -- Physical ECHILD/reap proof required, never PGID guesses.
            failures.append(error)
        try:
            record, channel_failures = _ollama_terminal_channels(
                reader, writer, pidfd, cleanup, data_fd, retired=retired, prefix=terminal_raw
            )
            failures.extend(channel_failures)
            deferred = _ollama_deferred_interrupt(custody, signals, primary)
            first = primary if primary is not None else deferred
            if first is not None and record is not None:
                first.add_note(
                    "OLLAMA_PRIVATE_TERMINAL_RECORD " + canonical(record).decode("ascii")
                )
            if failures:
                raise BaseExceptionGroup(
                    "Ollama private worker retirement",
                    ([first] if first is not None else []) + failures,
                )
            if deferred is not None:
                raise deferred
        finally:
            signals.retiring = previous_retiring
    require(type(body.get("completed")) is dict)
    return cast("dict[str, object]", body["completed"])


def run_ollama_private_server() -> dict[str, object]:  # noqa: PLR0915 -- Original source/courier/worker/marker lifetime.
    custody = importlib.import_module("_governed_installed_role_control")
    work, base, timer = custody._release_entry()  # noqa: SLF001 -- Original governed native entry.
    directory = payload = marker = -1
    signals = None
    primary: BaseException | None = None
    completed: dict[str, object] | None = None
    try:
        signals = custody._RoleSignals()  # noqa: SLF001 -- Existing cancellation and retirement handlers.
        directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        payload = os.open(
            "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        identity = _protected_directory(directory, base)
        payload_identity = _protected_directory(payload, base / "payload")
        raw = custody._role_file_bytes(directory, "role-payload.json", custody.ROLE_MANIFEST_LIMIT)  # noqa: SLF001
        document = _ollama_server_payload(raw)
        source = custody._role_source_census(work, document, timer)  # noqa: SLF001 -- Existing exact frozen-source receipt.
        require(set(os.listdir(payload)) == {OLLAMA_SERVER_BUNDLE_NAME})  # noqa: PTH208 -- Held original courier fd.
        os.mkdir(OLLAMA_SERVER_MARKER, mode=TEMP_MODE, dir_fd=directory)
        marker = os.open(
            OLLAMA_SERVER_MARKER,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
        marker_identity = _protected_directory(marker, base / OLLAMA_SERVER_MARKER)
        completed = _ollama_native(custody, work, base, timer, source, signals)
        require(_directory_identity(os.fstat(marker)) == marker_identity)
        require(
            _directory_identity(
                os.stat(OLLAMA_SERVER_MARKER, dir_fd=directory, follow_symlinks=False)
            )
            == marker_identity
        )
        closing, marker = marker, -1
        os.close(closing)
        os.rmdir(OLLAMA_SERVER_MARKER, dir_fd=directory)
        prove_ollama_private_server_removed(directory)
        require(custody._role_source_census(work, document, timer) == source)  # noqa: SLF001 -- Unchanged source after actual native execution.
        require(_protected_directory(directory, base) == identity)
        require(_protected_directory(payload, base / "payload") == payload_identity)
        require(completed.get("private_mounts_unmounted") is True)
        require(completed.get("server_and_descendants_reaped") is True)
        observation = completed.get("observation")
        require(_ollama_observation(observation))
        cli_observation = completed.get("cli_version_observation")
        require(_ollama_cli_observation(cli_observation))
        return {
            "format": OLLAMA_SERVER_FORMAT,
            "case": OLLAMA_SERVER_CASE,
            "source_head": document["head"],
            "source_sha256": document["source_sha256"],
            "source_files": len(source),
            "bundle_sha256": OLLAMA_SERVER_BUNDLE_SHA256,
            "bundle_bytes": OLLAMA_SERVER_BUNDLE_BYTES,
            "tar_sha256": OLLAMA_SERVER_TAR_SHA256,
            "private_tree_sha256": OLLAMA_SERVER_TREE_SHA256,
            "observed_server_version": cast("dict[str, object]", observation)[
                "observed_server_version"
            ],
            "server_uid": cast("dict[str, object]", observation)["uid"],
            "server_executed": True,
            "observation": observation,
            "cli_version_observation": cli_observation,
            "same_owned_process_socket_version": True,
            "mount_namespace_changed": True,
            "parent_mount_and_data_unchanged": True,
            "server_and_descendants_reaped": True,
            "private_mounts_unmounted": True,
            "cleanup": "COMPLETE",
            "machine": os.uname().machine,
            "python_version": ".".join(map(str, sys.version_info[:3])),
            "installed": False,
            "activated": False,
            "models_loaded": False,
            "model_executed": False,
            "ai_available": False,
            "phase_accepted": False,
        }
    except BaseException as error:
        primary = error
        if completed is not None:
            error.add_note(
                "OLLAMA_PRIVATE_SERVER_COMPLETED " + canonical(completed).decode("ascii")
            )
        raise
    finally:
        failures: list[BaseException] = []
        if signals is not None:
            signals.retiring = True
            try:
                signals.close()
            except BaseException as error:  # noqa: BLE001 -- Independent owned signal restoration.
                failures.append(error)
        for fd in (marker, payload, directory):
            if fd >= 0:
                try:
                    os.close(fd)
                except BaseException as error:  # noqa: BLE001 -- Complete all independent fd retirement.
                    failures.append(error)
        if failures:
            if completed is not None:
                for cleanup_error in failures:
                    cleanup_error.add_note(
                        "OLLAMA_PRIVATE_SERVER_COMPLETED " + canonical(completed).decode("ascii")
                    )
            raise BaseExceptionGroup(
                "Ollama private run retirement",
                ([primary] if primary is not None else []) + failures,
            )


if __name__ == "__main__":
    require(sys.argv == [__file__, "--closed-child"])
    _child()
