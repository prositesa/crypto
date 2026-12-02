# Standalone deployment CLI in the existing deploy namespace.
# ruff: noqa: INP001
"""Read-only FN19 version/closure observation, launched by the selected worker venv.

This does not install, repair, import worker packages or prove installed-file integrity. The
historical hash-checked wheel installation and exact source/release proof remain separate.
On the supported Python 3.14 runtime, default pip freeze omits pip only; setuptools and wheel
are ordinary extra distributions and fail this worker-only closure. No direct_url.json is read.
"""

import argparse
import json
import os
import re
import stat
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from importlib import metadata
from pathlib import Path
from typing import Final, NoReturn

DEFAULT_PREFIX: Final = Path("/data/recorder/venv")
DEFAULT_LOCK: Final = Path("/data/recorder/req.txt")
MAX_LOCK_BYTES: Final = 1 << 20
SUPPORTED_PYTHON: Final = (3, 14)
_LOCK_TOKEN_COUNT: Final = 3
_WHEEL_HASH_COUNT: Final = 2
_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_VERSION: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+!-]*\Z")
_HASH: Final = re.compile(r"--hash=sha256:[0-9a-f]{64}\Z")
_OPTIONS: Final = frozenset({"--only-binary=:all:", "--require-hashes"})


class Code(StrEnum):
    MATCH = "MATCH"
    ARGUMENTS_INVALID = "ARGUMENTS_INVALID"
    LOCK_INVALID = "LOCK_INVALID"
    PYTHON_UNSUPPORTED = "PYTHON_UNSUPPORTED"
    NOT_VENV = "NOT_VENV"
    PREFIX_MISMATCH = "PREFIX_MISMATCH"
    INTERPRETER_MISMATCH = "INTERPRETER_MISMATCH"
    METADATA_INVALID = "METADATA_INVALID"
    DISTRIBUTION_OUTSIDE_VENV = "DISTRIBUTION_OUTSIDE_VENV"
    DUPLICATE_DISTRIBUTION = "DUPLICATE_DISTRIBUTION"
    UNEXPECTED_DISTRIBUTION = "UNEXPECTED_DISTRIBUTION"
    VERSION_MISMATCH = "VERSION_MISMATCH"
    MISSING_DISTRIBUTION = "MISSING_DISTRIBUTION"


class LockError(ValueError):
    """The worker-only lock does not have its supported one-pin, hash-locked grammar."""


class MetadataError(ValueError):
    """Installed metadata could not be read; its contents and exception text remain private."""


class ArgumentError(ValueError):
    """A usage error whose argv values must not be echoed."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        del message
        raise ArgumentError


def locked_version(content: bytes) -> str:
    """Read the existing one-package subset, without resolving or accepting pip directives."""
    if len(content) > MAX_LOCK_BYTES:
        raise LockError
    try:
        lines = [line.strip() for line in content.decode("ascii").splitlines()]
    except UnicodeError:
        raise LockError from None
    rows = [line for line in lines if line and not line.startswith("#")]
    options = {line for line in rows if line in _OPTIONS}
    tokens = " ".join(
        line.removesuffix("\\").strip() for line in rows if line not in _OPTIONS
    ).split()
    if (
        options != _OPTIONS
        or len(tokens) != _LOCK_TOKEN_COUNT
        or not tokens[0].startswith("websockets==")
    ):
        raise LockError
    version = tokens[0].removeprefix("websockets==")
    if not _VERSION.fullmatch(version) or not all(_HASH.fullmatch(token) for token in tokens[1:]):
        raise LockError
    if len(set(tokens[1:])) != _WHEEL_HASH_COUNT:
        raise LockError
    return version


def _path(path: Path) -> Path:
    return path.absolute()


@dataclass(frozen=True)
class Context:
    python: tuple[int, int]
    prefix: Path
    base_prefix: Path
    executable: Path
    expected_prefix: Path

    def prefix_matches(self) -> bool:
        return _path(self.prefix) == _path(self.expected_prefix)

    def is_venv(self) -> bool:
        return _path(self.prefix) != _path(self.base_prefix)

    def executable_in_prefix(self) -> bool:
        return _path(self.executable).is_relative_to(_path(self.prefix))

    def refusal(self) -> Code | None:
        if self.python != SUPPORTED_PYTHON:
            return Code.PYTHON_UNSUPPORTED
        if not self.is_venv():
            return Code.NOT_VENV
        if not self.prefix_matches():
            return Code.PREFIX_MISMATCH
        return None if self.executable_in_prefix() else Code.INTERPRETER_MISMATCH


@dataclass(frozen=True)
class Installed:
    name: str | None
    version: str | None
    inside_prefix: bool


@dataclass(frozen=True)
class Observation:
    code: Code
    distribution_count: int
    omitted_pip_count: int


def observe(version: str, installed: Iterable[Installed], context: Context) -> Observation:
    """Pure acceptance boundary over actual metadata observations; never invent a runtime fact."""
    refusal = context.refusal()
    if refusal is not None:
        return Observation(refusal, 0, 0)
    count = omitted = 0
    seen: set[str] = set()
    problems: set[Code] = set()
    for item in installed:
        count += 1
        if not item.inside_prefix:
            problems.add(Code.DISTRIBUTION_OUTSIDE_VENV)
        if item.name is None or not _NAME.fullmatch(item.name):
            problems.add(Code.METADATA_INVALID)
            continue
        name = re.sub(r"[-_.]+", "-", item.name).lower()
        if name == "pip":
            omitted += 1
            continue
        if name in seen:
            problems.add(Code.DUPLICATE_DISTRIBUTION)
        seen.add(name)
        if name != "websockets":
            problems.add(Code.UNEXPECTED_DISTRIBUTION)
        elif item.version != version:
            problems.add(Code.VERSION_MISMATCH)
    if "websockets" not in seen:
        problems.add(Code.MISSING_DISTRIBUTION)
    # Codes have a fixed priority, independent of filesystem enumeration order.
    code = next((candidate for candidate in Code if candidate in problems), Code.MATCH)
    return Observation(code, count, omitted)


def distributions(prefix: Path) -> Iterable[Installed]:
    """Read only name/version and metadata location, never direct-URL or package payload files."""
    try:
        held = prefix.resolve()
        for distribution in metadata.distributions():
            location = Path(str(distribution.locate_file(""))).resolve()
            yield Installed(
                distribution.metadata.get("Name"),
                distribution.version,
                location.is_relative_to(held),
            )
    except Exception:  # noqa: BLE001 -- never echo foreign package metadata or its exception text
        raise MetadataError from None


def _read_lock(path: Path) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise LockError
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            return handle.read(MAX_LOCK_BYTES + 1)
    finally:
        os.close(descriptor)


def report(observation: Observation, context: Context, version: str | None) -> dict[str, object]:
    """Only fixed codes, expected metadata and verified-context comparisons leave the process."""
    return {
        "status": "MATCH" if observation.code is Code.MATCH else "REFUSED",
        "reason": observation.code.value,
        "python": list(context.python),
        "is_venv": context.is_venv(),
        "prefix_matches": context.prefix_matches(),
        "executable_in_prefix": context.executable_in_prefix(),
        "runtime_prefix": str(context.prefix) if context.prefix_matches() else None,
        "expected": {"websockets": version} if version is not None else {},
        "distribution_count": observation.distribution_count,
        "omitted_pip_count": observation.omitted_pip_count,
        "installed_file_integrity": "NOT_CHECKED",
    }


def main(arguments: Sequence[str] | None = None) -> int:
    parser = _Parser(description=__doc__)
    parser.add_argument("--lock", type=Path, default=DEFAULT_LOCK)
    parser.add_argument("--expected-prefix", type=Path, default=DEFAULT_PREFIX)
    try:
        args = parser.parse_args(arguments)
    except ArgumentError:
        print(json.dumps({"status": "REFUSED", "reason": Code.ARGUMENTS_INVALID.value}))  # noqa: T201 -- fixed safe CLI status
        return 1
    context = Context(
        (sys.version_info.major, sys.version_info.minor),
        Path(sys.prefix),
        Path(sys.base_prefix),
        Path(sys.executable),
        args.expected_prefix,
    )
    version: str | None = None
    try:
        version = locked_version(_read_lock(args.lock))
        observation = observe(version, distributions(context.prefix), context)
    except (OSError, ValueError):
        observation = Observation(
            Code.LOCK_INVALID if version is None else Code.METADATA_INVALID, 0, 0
        )
    print(json.dumps(report(observation, context, version), sort_keys=True))  # noqa: T201 -- safe observation only
    return 0 if observation.code is Code.MATCH else 1


if __name__ == "__main__":
    raise SystemExit(main())
