"""Closed supplemental ARM/root installer fixture; no pytest runner or product action.

Called only by the protected linux_gate courier. This module has no arbitrary
command, source, selector, path, or environment argument. Missing pinned wheels
are refusal. The native fixture and its import closure remain their exact bytes.
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import secrets
import stat
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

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
        "4efdea218b2a42ffa306762dfefbc7720aec40bff7195997c00dc10bd2e37ff6"
    ),
    "deploy/router/brain_root_policy.py": (
        "0a81e99c49d2a44d6f0caf16b2dbd0a6200131893c4e7d2a507edd82c7c94413"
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


if __name__ == "__main__":
    require(sys.argv == [__file__, "--closed-child"])
    _child()
