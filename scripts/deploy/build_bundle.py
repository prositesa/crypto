"""L10 verified-snapshot wheel build and deterministic bundle pack, with no deploy verb.

The caller owns the frozen Git archive identity and the offline Linux container.
The build function must run inside that container; this tool does not create one
or claim its network/capability isolation. A pack of prebuilt bytes is not a build.
"""

from __future__ import annotations

import argparse
import configparser
import importlib.metadata
import io
import json
import os
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from dataclasses import dataclass
from email.parser import BytesParser
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from email.message import Message

# Direct isolated CLI execution still loads this repository's fixed sibling helper.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from deploy.router import release_manifest as rm

MAX_SOURCE_FILES: Final = 10_000
MAX_SOURCE_BYTES: Final = 256 * 1024 * 1024
MAX_BUILD_SECONDS: Final = 300
_PAIR_SIZE: Final = 2
_SOURCE_DENIED: Final = frozenset({".git", ".cache", ".venv", "_wf", "__pycache__", ".env"})
_PIN: Final = re.compile(r"([A-Za-z0-9_.-]+)==([0-9][A-Za-z0-9.!+_]*)")
_DIST: Final = re.compile(
    r"([A-Za-z0-9_.-]+)==([0-9][A-Za-z0-9.!+_]*)(?:\s*;\s*extra\s*==\s*[\"']([A-Za-z0-9_.-]+)[\"'])?"
)


def _source_path(name: str) -> str:
    rm.zip_path(name)
    if name.endswith("/") or any(part in _SOURCE_DENIED for part in name.split("/")):
        raise rm.BundleError("bundle snapshot path refused")
    return name


def tree_digest(files: Mapping[str, bytes]) -> str:
    records = []
    total = 0
    if not files or len(files) > MAX_SOURCE_FILES:
        raise rm.BundleError("bundle snapshot member count refused")
    for name, content in sorted(files.items()):
        _source_path(name)
        if type(content) is not bytes:
            raise rm.BundleError("bundle snapshot bytes required")
        total += len(content)
        if total > MAX_SOURCE_BYTES:
            raise rm.BundleError("bundle snapshot size refused")
        records.append(name + "\0" + rm.digest(content))
    return rm.digest(("trader-snapshot-v1\n" + "\n".join(records) + "\n").encode("ascii"))


@dataclass(frozen=True, slots=True)
class Snapshot:
    identity: rm.SourceIdentity
    files: tuple[tuple[str, bytes], ...]

    def __post_init__(self) -> None:
        if type(self.identity) is not rm.SourceIdentity or type(self.files) is not tuple:
            raise rm.BundleError("bundle snapshot type refused")
        if any(type(row) is not tuple or len(row) != _PAIR_SIZE for row in self.files):
            raise rm.BundleError("bundle snapshot rows refused")
        names = [row[0] for row in self.files]
        if names != sorted(set(names)):
            raise rm.BundleError("bundle snapshot duplicate or ordering refused")
        if tree_digest(dict(self.files)) != self.identity.tree_sha256:
            raise rm.BundleError("bundle snapshot digest refused")


def snapshot_of(files: Mapping[str, bytes], commit: str | None, *, dirty: bool) -> Snapshot:
    held = dict(files)
    identity = rm.SourceIdentity(commit, dirty, tree_digest(held))
    return Snapshot(identity, tuple(sorted(held.items())))


def _regular(path: Path, maximum: int) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info, current = os.fstat(descriptor), path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > maximum:
            raise rm.BundleError("bundle input file refused")
        if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
            raise rm.BundleError("bundle input identity refused")
        chunks: list[bytes] = []
        count = 0
        while count <= maximum:
            part = os.read(descriptor, min(1024 * 1024, maximum + 1 - count))
            if not part:
                break
            chunks.append(part)
            count += len(part)
        if count != info.st_size:
            raise rm.BundleError("bundle input changed or exceeded bound")
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def _canonical_directory(path: Path) -> None:
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise rm.BundleError("bundle canonical directory required")
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise rm.BundleError("bundle directory refused")


def snapshot_from_directory(directory: Path, inventory: Path, *, dirty: bool) -> Snapshot:
    """Only explicitly inventoried frozen files are read; never scan a home/worktree."""
    _canonical_directory(directory)
    value: object = rm.json_object(_regular(inventory, rm.MAX_LOCK), rm.MAX_LOCK)
    # Official frozen inventories may additionally carry their archive SHA.
    if type(value) is not dict or set(value) not in (
        {"head", "files"},
        {"head", "files", "archive_sha256"},
    ):
        raise rm.BundleError("bundle snapshot inventory refused")
    fields = cast("dict[str, object]", value)
    if type(fields["files"]) is not dict:
        raise rm.BundleError("bundle snapshot inventory files required")
    pins = cast("dict[str, object]", fields["files"])
    if not pins or len(pins) > MAX_SOURCE_FILES:
        raise rm.BundleError("bundle snapshot member count refused")
    files: dict[str, bytes] = {}
    total = 0
    for name, expected in sorted(pins.items()):
        _source_path(name)
        path = directory
        for part in name.split("/")[:-1]:
            path /= part
            if not stat.S_ISDIR(path.lstat().st_mode) or path.is_symlink():
                raise rm.BundleError("bundle snapshot parent refused")
        content = _regular(directory / name, min(rm.MAX_MEMBER, MAX_SOURCE_BYTES - total))
        total += len(content)
        if rm.digest(content) != expected:
            raise rm.BundleError("bundle snapshot pin refused")
        files[name] = content
    commit = None if dirty else fields["head"]
    if commit is not None and type(commit) is not str:
        raise rm.BundleError("bundle snapshot commit refused")
    return snapshot_of(files, commit, dirty=dirty)


def _object(value: object) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise rm.BundleError("bundle project object required")
    return cast("dict[str, object]", value)


def _string(value: object) -> str:
    if type(value) is not str:
        raise rm.BundleError("bundle project text required")
    return value


def _strings(value: object) -> tuple[str, ...]:
    if type(value) is not list or any(type(item) is not str for item in value):
        raise rm.BundleError("bundle project text list required")
    return tuple(cast("list[str]", value))


@dataclass(frozen=True, slots=True)
class Project:
    name: str
    version: str
    requires_python: frozenset[str]
    requirements: frozenset[tuple[str, str, str | None]]
    extras: frozenset[str]
    entry_points: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    backend_pin: str


def _requirement(text: str, extra: str | None = None) -> tuple[str, str, str | None]:
    match = _PIN.fullmatch(text)
    if match is None:
        raise rm.BundleError("bundle project exact dependency required")
    return rm.canonical_name(match[1]), rm.release_version(match[2]), extra


def _python_clauses(text: str) -> frozenset[str]:
    clauses = frozenset(part.strip() for part in text.split(","))
    if not clauses or any(
        re.fullmatch(r"(?:>=|<=|==|!=|>|<|~=)[0-9][0-9.*]*", row) is None for row in clauses
    ):
        raise rm.BundleError("bundle project Python constraint refused")
    return clauses


def project_of(snapshot: Snapshot) -> Project:
    files = dict(snapshot.files)
    if "pyproject.toml" not in files:
        raise rm.BundleError("bundle project metadata absent")
    if len(files["pyproject.toml"]) > rm.MAX_LOCK:
        raise rm.BundleError("bundle source project metadata oversized")
    try:
        config = tomllib.loads(files["pyproject.toml"].decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        raise rm.BundleError("bundle source project metadata refused") from None
    project, build = _object(config.get("project")), _object(config.get("build-system"))
    if build.get("build-backend") != "setuptools.build_meta":
        raise rm.BundleError("bundle build backend refused")
    pins = _strings(build.get("requires"))
    if len(pins) != 1 or not pins[0].startswith("setuptools=="):
        raise rm.BundleError("bundle exact backend pin required")
    _requirement(pins[0])
    requirements = {_requirement(row) for row in _strings(project.get("dependencies", []))}
    extras = _object(project.get("optional-dependencies", {}))
    for extra, rows in extras.items():
        canonical = rm.canonical_name(extra)
        requirements.update(_requirement(row, canonical) for row in _strings(rows))
    groups = _object(project.get("entry-points", {}))
    for key, group in (("scripts", "console_scripts"), ("gui-scripts", "gui_scripts")):
        if key in project:
            if group in groups:
                raise rm.BundleError("bundle duplicate entry point group")
            groups[group] = project[key]
    entries = tuple(
        (group, tuple(sorted((name, _string(value)) for name, value in _object(rows).items())))
        for group, rows in sorted(groups.items())
    )
    return Project(
        rm.canonical_name(project.get("name")),
        rm.release_version(project.get("version")),
        _python_clauses(_string(project.get("requires-python"))),
        frozenset(requirements),
        frozenset(rm.canonical_name(name) for name in extras),
        entries,
        pins[0],
    )


def _metadata_requirements(message: Message) -> frozenset[tuple[str, str, str | None]]:
    rows: list[str] = message.get_all("Requires-Dist", [])
    result = set()
    for row in rows:
        match = _DIST.fullmatch(row)
        if match is None:
            raise rm.BundleError("bundle wheel dependency metadata refused")
        extra = None if match[3] is None else rm.canonical_name(match[3])
        result.add((rm.canonical_name(match[1]), rm.release_version(match[2]), extra))
    if len(rows) != len(result):
        raise rm.BundleError("bundle duplicate wheel dependency metadata")
    return frozenset(result)


class _EntryParser(configparser.ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr


def _entries(
    contents: Mapping[str, bytes], directory: str
) -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    data = contents.get(directory + "/entry_points.txt")
    if data is None:
        return ()
    parser = _EntryParser(interpolation=None, strict=True)
    parser.read_string(data.decode("utf-8"))
    if parser.defaults():
        raise rm.BundleError("bundle entry point defaults refused")
    return tuple(
        (group, tuple(sorted(parser[group].items()))) for group in sorted(parser.sections())
    )


def qualify_project(snapshot: Snapshot, name: str, data: bytes, target: rm.Target) -> Project:
    """Bind metadata and every source package byte; a missing resource fails closed."""
    snapshot = Snapshot(snapshot.identity, snapshot.files)
    project = project_of(snapshot)
    info = rm.inspect_wheel(name, data, target)
    if (info.distribution, info.version) != (project.name, project.version):
        raise rm.BundleError("bundle wheel does not match source project")
    contents = rm.wheel_contents(data)
    metadata = BytesParser().parsebytes(contents[info.dist_info + "/METADATA"])
    if _python_clauses(rm.one_header(metadata, "Requires-Python")) != project.requires_python:
        raise rm.BundleError("bundle wheel Python metadata differs from source")
    extras: list[str] = metadata.get_all("Provides-Extra", [])
    if frozenset(rm.canonical_name(extra) for extra in extras) != project.extras:
        raise rm.BundleError("bundle wheel extras differ from source")
    if (
        _metadata_requirements(metadata) != project.requirements
        or _entries(contents, info.dist_info) != project.entry_points
    ):
        raise rm.BundleError("bundle wheel requirements or entries differ from source")
    packages = {}
    for path, content in snapshot.files:
        if path.startswith("src/"):
            package = path.removeprefix("src/")
            top = package.split("/")[0]
            if top == "trader" or top.startswith("trader_"):
                packages[package] = content
    observed = {
        path: content
        for path, content in contents.items()
        if not path.startswith(info.dist_info + "/")
    }
    if not packages or observed != packages:
        raise rm.BundleError("bundle wheel package bytes differ from snapshot")
    return project


def _artifact(name: str, data: bytes) -> rm.Artifact:
    return rm.Artifact(name, rm.digest(data), len(data))


def pack_bundle(
    spec: rm.ReleaseSpec,
    snapshot: Snapshot,
    project: tuple[str, bytes],
    lock: bytes,
    wheels: Mapping[str, bytes],
) -> bytes:
    if len(wheels) + 3 > rm.MAX_MEMBERS:
        raise rm.BundleError("bundle artifact count refused")
    if type(lock) is not bytes or not 0 < len(lock) <= rm.MAX_LOCK:
        raise rm.BundleError("bundle lock size refused")
    if dict(snapshot.files).get(rm.LOCK_NAME) != lock:
        raise rm.BundleError("bundle lock differs from source snapshot")
    if type(project[1]) is not bytes or not 0 < len(project[1]) <= rm.MAX_MEMBER:
        raise rm.BundleError("bundle project wheel size refused")
    metadata = qualify_project(snapshot, project[0], project[1], spec.target)
    if (metadata.name, metadata.version, snapshot.identity) != (
        spec.project_name,
        spec.version,
        spec.source,
    ):
        raise rm.BundleError("bundle source specification refused")
    dependencies = tuple(_artifact(name, data) for name, data in sorted(wheels.items()))
    manifest = rm.Manifest(
        spec, _artifact(rm.LOCK_NAME, lock), _artifact(project[0], project[1]), dependencies
    )
    files = {
        rm.MANIFEST_NAME: manifest.to_bytes(),
        rm.LOCK_NAME: lock,
        project[0]: project[1],
        **wheels,
    }
    if len(files) != len(wheels) + 3:
        raise rm.BundleError("bundle artifact collision refused")
    size = 2 * rm.BLOCK
    for name, content in files.items():
        rm.flat_name(name)
        size += rm.BLOCK + len(content) + (-len(content) % rm.BLOCK)
    # tarfile pads USTAR output to a complete record after the two zero blocks.
    if size + (-size % tarfile.RECORDSIZE) > rm.MAX_BUNDLE:
        raise rm.BundleError("bundle archive size refused before packing")
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, content in sorted(files.items()):
            rm.flat_name(name)
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.uid, info.gid = len(content), 0o644, 0, 0
            info.mtime, info.uname, info.gname = spec.source_date_epoch, "", ""
            archive.addfile(info, io.BytesIO(content))
    result = stream.getvalue()
    rm.validate_bundle(result)
    return result


def _build_runtime(platform_name: str, cache_tag: str | None, abi_flags: str) -> None:
    if platform_name != "linux" or cache_tag != "cpython-314" or abi_flags:
        raise rm.BundleError("bundle CPython314 Linux build required")


def offline_project_wheel(snapshot: Snapshot, target: rm.Target, output: Path, epoch: int) -> Path:
    """Build in caller's offline Linux container. This function does not launch Docker."""
    _build_runtime(sys.platform, sys.implementation.cache_tag, sys.abiflags)
    rm.integer(epoch, rm.MIN_EPOCH, rm.MAX_EPOCH)
    snapshot = Snapshot(snapshot.identity, snapshot.files)
    project = project_of(snapshot)
    if importlib.metadata.version("setuptools") != project.backend_pin.split("==")[1]:
        raise rm.BundleError("bundle installed backend differs from source pin")
    _canonical_directory(output.parent)
    output.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(
        prefix="trader-release-build-", dir=output.parent
    ) as temporary:
        stage = Path(temporary) / "source"
        stage.mkdir(mode=0o700)
        home = Path(temporary) / "home"
        home.mkdir(mode=0o700)
        for name, content in snapshot.files:
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            path.chmod(0o644)
            os.utime(path, (epoch, epoch), follow_symlinks=False)
        for directory in sorted((p for p in stage.rglob("*") if p.is_dir()), reverse=True):
            os.utime(directory, (epoch, epoch), follow_symlinks=False)
        os.utime(stage, (epoch, epoch), follow_symlinks=False)
        environment = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": str(home),
            "TMPDIR": temporary,
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "TZ": "UTC",
            "PYTHONUTF8": "1",
            "PYTHONHASHSEED": "0",
            "SOURCE_DATE_EPOCH": str(epoch),
            "PIP_CONFIG_FILE": os.devnull,
            "PIP_NO_INDEX": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        }
        command = (
            sys.executable,
            "-I",
            "-m",
            "pip",
            "wheel",
            "--no-index",
            "--no-deps",
            "--no-build-isolation",
            "--no-cache-dir",
            "--wheel-dir",
            str(output),
            str(stage),
        )
        result = subprocess.run(
            command,
            cwd=stage,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=MAX_BUILD_SECONDS,
            check=False,
        )
        if result.returncode:
            raise rm.BundleError("bundle offline wheel build failed")
    produced = tuple(output.iterdir())
    if len(produced) != 1 or produced[0].suffix != ".whl":
        raise rm.BundleError("bundle exactly one project wheel required")
    data = _regular(produced[0], rm.MAX_MEMBER)
    qualify_project(snapshot, produced[0].name, data, target)
    return produced[0]


def _wheelhouse(directory: Path) -> dict[str, bytes]:
    _canonical_directory(directory)
    paths: list[Path] = []
    for path in directory.iterdir():
        if len(paths) + 3 >= rm.MAX_MEMBERS:
            raise rm.BundleError("bundle wheelhouse count refused")
        rm.wheel_name(path.name)
        paths.append(path)
    wheels = {}
    total = 0
    for path in sorted(paths):
        content = _regular(path, min(rm.MAX_MEMBER, rm.MAX_BUNDLE - total))
        total += len(content)
        wheels[path.name] = content
    return wheels


def _write_exclusive(path: Path, data: bytes) -> None:
    _canonical_directory(path.parent)
    rm.flat_name(path.name)
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
    )
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _arguments(arguments: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="verb", required=True)
    for verb in ("build", "pack"):
        child = commands.add_parser(verb)
        child.add_argument("--source-dir", type=Path, required=True)
        child.add_argument("--source-manifest", type=Path, required=True)
        child.add_argument("--dirty", action="store_true")
        child.add_argument("--source-date-epoch", type=int, required=True)
        child.add_argument("--target-platform", required=True)
        if verb == "build":
            child.add_argument("--output-directory", type=Path, required=True)
            continue
        child.add_argument("--project-wheel", type=Path, required=True)
        child.add_argument("--wheelhouse", type=Path, required=True)
        child.add_argument("--lock", type=Path, required=True)
        child.add_argument("--output", type=Path, required=True)
        child.add_argument("--image-min", required=True)
        for database in ("core", "market"):
            child.add_argument("--" + database + "-schema-min", type=int, required=True)
            child.add_argument("--" + database + "-schema-max", type=int, required=True)
    return parser.parse_args(arguments)


def main(arguments: Sequence[str] | None = None) -> int:
    args = _arguments(sys.argv[1:] if arguments is None else arguments)
    try:
        snapshot = snapshot_from_directory(args.source_dir, args.source_manifest, dirty=args.dirty)
        target = rm.Target("cp314", args.target_platform)
        if args.verb == "build":
            wheel = offline_project_wheel(
                snapshot, target, args.output_directory, args.source_date_epoch
            )
            result = {
                "wheel": wheel.name,
                "sha256": rm.digest(_regular(wheel, rm.MAX_MEMBER)),
                "tree_sha256": snapshot.identity.tree_sha256,
            }
        else:
            project = project_of(snapshot)
            spec = rm.ReleaseSpec(
                project.name,
                project.version,
                snapshot.identity,
                args.source_date_epoch,
                target,
                args.image_min,
                (
                    rm.SchemaRange("core.db", args.core_schema_min, args.core_schema_max),
                    rm.SchemaRange("market.db", args.market_schema_min, args.market_schema_max),
                ),
            )
            wheels = _wheelhouse(args.wheelhouse)
            data = pack_bundle(
                spec,
                snapshot,
                (args.project_wheel.name, _regular(args.project_wheel, rm.MAX_MEMBER)),
                _regular(args.lock, rm.MAX_LOCK),
                wheels,
            )
            _write_exclusive(args.output, data)
            result = {
                "bundle": args.output.name,
                "sha256": rm.digest(data),
                "tree_sha256": snapshot.identity.tree_sha256,
            }
        print(json.dumps(result, sort_keys=True))
    except (
        OSError,
        ValueError,
        subprocess.SubprocessError,
        importlib.metadata.PackageNotFoundError,
    ):
        print("bundle operation refused", file=sys.stderr)
        return 78
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
