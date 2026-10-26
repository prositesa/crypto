"""Local, synthetic IMAGE controls C1/C3/C4, Linux PLAN L9 and scoped C3 amendment.

Never run against a user container or real credentials. The image must already
exist by immutable ID; ten build-context files and supplied build artifacts must
be pinned. New labelled resources only, same-image SSH client/internal network,
no host mounts/ports/socket, no pull/build or capability relaxation. SSH private
fixture keys stay in the client's tmpfs, never exported or written to evidence.

This is an affected IMAGE control run, not linux_gate/whole-L9 acceptance.
Default image Core/release remains HELD. Missing core.sock/real Core or incomplete
observations remain UNQUALIFIED. No synthetic observation becomes real C2,
restart/rotation, C5-C7, production readiness or migration proof.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import secrets
import subprocess
import tarfile
import tempfile
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final, cast

SOURCE_FILES: Final = (
    "deploy/router/Dockerfile", "deploy/router/.dockerignore",
    "deploy/router/entrypoint.sh", "deploy/router/sshd_config",
    "deploy/router/profile.sh", "deploy/router/supervisor.py",
    "deploy/router/supervisor_image.py", "deploy/router/wrappers.sh",
    "deploy/router/health.sh", "deploy/router/bootstrap.toml",
)
BAKED_FILES: Final = {
    "/usr/local/sbin/trader-vps-entrypoint": "deploy/router/entrypoint.sh",
    "/etc/ssh/sshd_config": "deploy/router/sshd_config",
    "/etc/profile.d/trader.sh": "deploy/router/profile.sh",
    "/usr/local/lib/trader-vps/supervisor.py": "deploy/router/supervisor.py",
    "/usr/local/lib/trader-vps/supervisor_image.py": "deploy/router/supervisor_image.py",
    "/usr/local/sbin/trader-vault": "deploy/router/wrappers.sh",
    "/usr/local/sbin/trader-ctl": "deploy/router/wrappers.sh",
    "/usr/local/bin/trader-vps-health": "deploy/router/health.sh",
    "/etc/trader/bootstrap.toml": "deploy/router/bootstrap.toml",
}
RUN_LABEL: Final = "crypto.image-controls.run"
OWNER_LABEL: Final = "crypto.image-controls.source"
HEX: Final = re.compile(r"[0-9a-f]{64}")
IMAGE: Final = re.compile(r"sha256:[0-9a-f]{64}")
LABEL: Final = re.compile(r"[a-z][a-z0-9-]{0,23}")
ROOT: Final = Path(__file__).resolve().parents[1]
MAX_REPLY: Final = 2 * 1024 * 1024
MAX_SCAN: Final = 4 * 1024 * 1024 * 1024
LIFETIME: Final = 300


class Refusal(ValueError):
    """Closed errors only: never include Docker output, arguments or payloads."""


class Outcome(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNQUALIFIED = "UNQUALIFIED"


@dataclass(frozen=True)
class Case:
    name: str
    outcome: Outcome
    facts: dict[str, bool]

    def body(self) -> dict[str, object]:
        return {"name": self.name, "outcome": self.outcome.value, "facts": self.facts}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strict_json(data: bytes) -> object:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise Refusal("DUPLICATE_JSON_FIELD")
            result[key] = value
        return result

    if len(data) > MAX_REPLY:
        raise Refusal("REPLY_LIMIT")
    try:
        return json.loads(data, object_pairs_hook=pairs)
    except (UnicodeError, ValueError, RecursionError):
        raise Refusal("JSON_REFUSED") from None


def facts(data: object, expected: frozenset[str]) -> dict[str, bool]:
    if type(data) is not dict or set(data) != expected:
        raise Refusal("FACT_SHAPE")
    if any(type(value) is not bool for value in data.values()):
        raise Refusal("FACT_TYPE")
    return cast("dict[str, bool]", data).copy()


def judge(name: str, data: object, expected: frozenset[str]) -> Case:
    try:
        held = facts(data, expected | {"complete"})
    except Refusal:
        return Case(name, Outcome.UNQUALIFIED, {})
    if not held.pop("complete"):
        return Case(name, Outcome.UNQUALIFIED, held)
    return Case(name, Outcome.PASS if all(held.values()) else Outcome.FAIL, held)


def canary() -> str:
    raw = secrets.token_bytes(32)
    encode = lambda value: base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")
    return "tvk1." + encode(raw) + "." + encode(hashlib.sha256(b"trader-vault/1/check" + raw).digest()[:4])


def variants(values: tuple[str, ...]) -> tuple[bytes, ...]:
    result: set[bytes] = set()
    for value in values:
        text = value.encode("ascii")
        raw = base64.urlsafe_b64decode(value.split(".")[1] + "=")
        for item in (text, raw):
            result.update((item, item.hex().encode(), item.hex().upper().encode()))
            result.update((base64.b64encode(item), base64.urlsafe_b64encode(item)))
            result.add(base64.urlsafe_b64encode(item).rstrip(b"="))
    return tuple(sorted(result))


def contains(data: bytes, needles: tuple[bytes, ...]) -> bool:
    return any(item in data for item in needles)


def safe_relative(root: Path, name: object) -> Path:
    if type(name) is not str or not name.startswith("artifacts/"):
        raise Refusal("ARTIFACT_PATH")
    path = Path(name)
    if path.is_absolute() or any(part in {".", ".."} for part in path.parts):
        raise Refusal("ARTIFACT_PATH")
    current = root
    for part in path.parts:
        current /= part
        if current.is_symlink():
            raise Refusal("ARTIFACT_LINK")
    if not current.is_file() or not current.resolve().is_relative_to(root.resolve()):
        raise Refusal("ARTIFACT_PATH")
    return current


def manifest(path: Path, image: str) -> tuple[dict[str, str], tuple[tuple[Path, str], ...]]:
    document = strict_json(path.read_bytes())
    if type(document) is not dict or set(document) != {"v", "image_id", "files", "artifacts"}:
        raise Refusal("MANIFEST_SHAPE")
    if type(document["v"]) is not int or document["v"] != 1 or document["image_id"] != image:
        raise Refusal("MANIFEST_BINDING")
    files = document["files"]
    if type(files) is not dict or set(files) != set(SOURCE_FILES):
        raise Refusal("SOURCE_SCOPE")
    for name, value in files.items():
        if type(value) is not str or HEX.fullmatch(value) is None:
            raise Refusal("SOURCE_DIGEST")
        target = ROOT / name
        if target.is_symlink() or digest(target.read_bytes()) != value:
            raise Refusal("SOURCE_CHANGED")
    entries = document["artifacts"]
    if type(entries) is not list:
        raise Refusal("ARTIFACT_SHAPE")
    artifacts: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for entry in entries:
        if type(entry) is not dict or set(entry) != {"path", "sha256", "kind"}:
            raise Refusal("ARTIFACT_SHAPE")
        if entry["kind"] not in {"BUILD_LOG", "RELEASE_BUNDLE"}:
            raise Refusal("ARTIFACT_KIND")
        name, expected = entry["path"], entry["sha256"]
        target = safe_relative(path.parent, name)
        if type(expected) is not str or HEX.fullmatch(expected) is None or name in seen:
            raise Refusal("ARTIFACT_DIGEST")
        seen.add(name)
        if digest(target.read_bytes()) != expected:
            raise Refusal("ARTIFACT_CHANGED")
        artifacts.append((target, expected))
    return cast("dict[str, str]", files).copy(), tuple(artifacts)


@dataclass(frozen=True)
class Resource:
    kind: str
    name: str
    identity: str


def owned(document: object, resource: Resource, run: str, source: str) -> bool:
    if type(document) is not list or len(document) != 1 or type(document[0]) is not dict:
        return False
    row = document[0]
    metadata = row.get("Config") if resource.kind == "container" else row
    if type(metadata) is not dict:
        return False
    labels = metadata.get("Labels")
    identity = row.get("Id") if resource.kind != "volume" else row.get("Name")
    name = row.get("Name")
    return (
        type(labels) is dict
        and labels.get(RUN_LABEL) == run
        and labels.get(OWNER_LABEL) == source
        and identity == resource.identity
        and name in {resource.name, "/" + resource.name}
    )


class Docker:
    def __init__(self) -> None:
        self.deadline = time.monotonic() + LIFETIME
        self.receipts: list[dict[str, object]] = []

    def call(
        self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
    ) -> bytes:
        remaining = min(timeout, int(self.deadline - time.monotonic()))
        if remaining <= 0:
            raise Refusal("RUN_DEADLINE")
        try:
            result = subprocess.run(
                ("docker", *words), input=payload, capture_output=True, timeout=remaining, check=False
            )
        except (OSError, subprocess.TimeoutExpired):
            raise Refusal("DOCKER_UNAVAILABLE_OR_TIMEOUT") from None
        self.receipts.append({"exit": result.returncode, "stderr_sha256": digest(result.stderr)})
        if result.returncode != 0 or len(result.stdout) > MAX_REPLY or len(result.stderr) > MAX_REPLY:
            raise Refusal("DOCKER_COMMAND_REFUSED")
        return result.stdout

    def inspect(self, resource: Resource) -> object:
        return strict_json(self.call((resource.kind, "inspect", resource.name)))


def cleanup(docker: Docker, resources: list[Resource], run: str, source: str) -> bool:
    good = True
    # Give only cleanup its own finite deadline after the measurement deadline.
    docker.deadline = time.monotonic() + 60
    for resource in reversed(resources):
        try:
            inspection = docker.inspect(resource)
            if not owned(inspection, resource, run, source):
                raise Refusal("CLEANUP_OWNERSHIP")
            if resource.kind == "network":
                row = cast("list[dict[str, object]]", inspection)[0]
                attached = row.get("Containers")
                if type(attached) is not dict or attached:
                    raise Refusal("CLEANUP_NETWORK_OCCUPIED")
            words = (resource.kind, "rm", "--force", resource.name) if resource.kind == "container" else (
                resource.kind, "rm", resource.name
            )
            docker.call(words, timeout=15)
        except Refusal:
            good = False
    return good
