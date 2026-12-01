"""Replay a committed decision under its published risk release in an offline Linux runner.

Run this file with --help for the independent repository anchors. Successful output contains
historical evidence hashes. Missing releases, artifacts or interpreters refuse the request.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Final

_ROOT: Final = Path(__file__).resolve().parent.parent
_P5_RELEASE: Final = "e630805ce38693f97016518bf831cdda1234421f967daff79647a8e8d46e45d8"
_P5_PRODUCT: Final = "e5298ce0fc3ca2a1e6ea387ade833e6d0fc02685"
# Published by closure 62d262d470a7387896c45f2132e5ab33a9e0123b, exit-evidence.json:6.
# These paths include the domain dependencies, both locked dependency sets and the runner recipe.
_P5_PATHS: Final = (
    "src/trader_domain",
    "src/trader/risk",
    "scripts/linux-runner.Dockerfile",
    "requirements.lock",
    "requirements-dev.lock",
)
_P5_BUNDLE: Final = "789802ef9e75c787aa44cdcfc96173efdaa5f85f43f1613dd5c35edf2b722664"
_P5_BUNDLE_BYTES: Final = 1_422_066
_P5_IMAGE: Final = "sha256:8115a2d27ad5d3fed6c9a045a9c211ca300af0f0626e59289692a39449a03cce"
_MOUNT: Final = "/original-decision"


class ArchiveUnavailableError(ValueError):
    """The requested published release or its authenticated interpreter is unavailable."""


def _require_release(release: str) -> None:
    if release != _P5_RELEASE:
        raise ArchiveUnavailableError(
            f"Unknown archived risk release {release}. Supported P5 release: {_P5_RELEASE}."
        )


def _validated_bundle(raw: bytes) -> bytes:
    if len(raw) != _P5_BUNDLE_BYTES or hashlib.sha256(raw).hexdigest() != _P5_BUNDLE:
        raise ArchiveUnavailableError(f"Historical source archive must have SHA-256 {_P5_BUNDLE}.")
    return raw


def _source(repository: Path, archive: Path | None) -> bytes:
    if archive is not None:
        with archive.open("rb") as stream:
            return _validated_bundle(stream.read(_P5_BUNDLE_BYTES + 1))
    try:
        git = subprocess.run(
            [
                "git",
                "--no-lazy-fetch",
                "--no-replace-objects",
                "-C",
                str(repository),
                "archive",
                "--format=zip",
                _P5_PRODUCT,
                "--",
                *_P5_PATHS,
            ],
            capture_output=True,
            check=False,
            timeout=30,
        )
    except FileNotFoundError as exc:
        raise ArchiveUnavailableError(
            "Git is unavailable. Supply the retained source ZIP with --archive."
        ) from exc
    if git.returncode:
        raise ArchiveUnavailableError(
            f"Provide the locally retained P5 product commit {_P5_PRODUCT} via --repository "
            f"or its verified source ZIP via --archive (SHA-256 {_P5_BUNDLE})."
        )
    return _validated_bundle(git.stdout)


def _worker() -> None:
    # Authenticate the bytes before zipimport. No member is extracted or named by the request.
    job = Path(_MOUNT)
    archive = job / "source.zip"
    _validated_bundle(archive.read_bytes())
    release = (job / "release").read_text(encoding="utf-8")
    _require_release(release)
    sys.path.insert(0, f"{archive}/src")
    from trader_domain.risk_records import content_hash  # noqa: PLC0415 -- Only the authenticated historical child imports domain code.
    from trader_domain.risk_replay import decode_decision_context  # noqa: PLC0415

    external = (job / "context-hash").read_text(encoding="utf-8")
    raw = (job / "context").read_bytes()
    record = (job / "record").read_bytes()
    context = decode_decision_context(raw, expected_context_hash=external)
    result = context.replay(
        expected_context_hash=external,
        expected_release_sha256=release,
        expected_record_bytes=record,
    )
    approval = result.answer.approval or result.answer.protection_approval
    print(
        json.dumps(
            {
                "source_commit": _P5_PRODUCT,
                "source_archive_sha256": _P5_BUNDLE,
                "release_sha256": release,
                "context_hash": result.context_hash,
                "answer_sha256": content_hash(result.answer),
                "record_sha256": hashlib.sha256(
                    result.record.to_json().encode("ascii")
                ).hexdigest(),
                "record_hash": result.record.record_hash,
                "approval_hash": None if approval is None else approval.approval_hash,
                "decision": result.answer.verdict.decision.value,
            },
            sort_keys=True,
        )
    )


def _host(args: argparse.Namespace) -> int:
    _require_release(args.release_sha256)
    if re.fullmatch("[0-9a-f]{64}", args.context_hash) is None:
        raise ValueError(
            "The independently retained context hash must be 64 lowercase hexadecimal digits."
        )
    package = _source(args.repository, args.archive)
    sys.path.insert(0, str(_ROOT))
    from scripts import linux_gate as gate  # noqa: PLC0415 -- The isolated historical child has no host-side gate dependency.

    try:
        installed = gate._image_id(_P5_IMAGE)  # noqa: SLF001 -- Use the gate's immutable installed-image inspection.
    except gate.InfraError as exc:
        raise ArchiveUnavailableError(str(exc)) from exc
    if installed != _P5_IMAGE:
        raise ArchiveUnavailableError(
            f"Install the retained linux/amd64 interpreter image {_P5_IMAGE} locally."
        )
    with tempfile.TemporaryDirectory(prefix="archived-decision-") as name:
        root = Path(name)
        job = root / "inputs"
        job.mkdir()
        (job / "context").write_bytes(args.context.read_bytes())
        (job / "record").write_bytes(args.record.read_bytes())
        (job / "context-hash").write_text(args.context_hash, encoding="utf-8")
        (job / "release").write_text(args.release_sha256, encoding="utf-8")
        (job / "source.zip").write_bytes(package)
        (job / "worker.py").write_bytes(Path(__file__).read_bytes())
        log = root / "replay.log"
        spec = gate.ContainerSpec(
            image=_P5_IMAGE,
            command=(gate.VENV_PYTHON, "-I", "-B", f"{_MOUNT}/worker.py", "--verified-worker"),
            mounts=(gate.Mount(target=_MOUNT, source=str(job), kind="bind", readonly=True),),
            labels=gate._labels("ARCHIVED-RISK-DECISION", "replay"),  # noqa: SLF001 -- Preserve official slot custody and labels.
        )
        try:
            result = gate.run_container(spec, log, 60)
        except (gate.InfraError, gate.UsageError) as exc:
            raise ArchiveUnavailableError(str(exc)) from exc
        if result.timed_out:
            raise ArchiveUnavailableError("Historical replay timed out.")
        output = log.read_text(encoding="utf-8").strip()
        if result.exit_code:
            raise ValueError(
                output.splitlines()[-1] if output else "The historical interpreter refused replay."
            )
        proof = json.loads(output)
        proof["interpreter_image"] = installed
        print(json.dumps(proof, sort_keys=True))
    return 0


def main(argv: list[str]) -> int:
    if argv == ["--verified-worker"]:
        _worker()
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--context", type=Path, required=True, help="committed canonical context bytes"
    )
    parser.add_argument(
        "--record", type=Path, required=True, help="externally retained canonical record bytes"
    )
    parser.add_argument("--context-hash", required=True, help="independently retained H2")
    parser.add_argument(
        "--release-sha256", required=True, help="independently retained risk release identity"
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--repository",
        type=Path,
        default=_ROOT,
        help="local repository retaining the published commit",
    )
    source.add_argument("--archive", type=Path, help="locally retained published P5 source ZIP")
    return _host(parser.parse_args(argv))


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(str(exc).splitlines()[0], file=sys.stderr)
        sys.exit(1)
