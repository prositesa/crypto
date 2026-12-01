"""Build-only common Claude producer proof; no execution/install/native authority."""

from pathlib import Path
import gzip
import hashlib
import json
import platform
import subprocess
import sys

# The receipt mounts this exact detached public source at /src. No alternate loader.
sys.path.insert(0, "/src")
from deploy.router.brain_cli_install import verify_bundle
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

BASE = Path("/src/.cache/p7-closure")
OUTPUT = Path("/scratch/p7-two-build-common")
SOURCE_HEAD = "46fbaa276c17cfdb3eafb24f4a56584941f48a55"
PROVIDER = "claude_cli"
VERSION = "2.1.292"
INPUT_SHA256 = {
    "manifest.json": "64f5abe05a43151810acf8c25169872e41293c96d3ae73d6508733a8b336e2b1",
    "claude-linux-arm64": "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0",
}
APPROVED_TAR_BYTES = 250_808_320
APPROVED_TAR_SHA256 = "ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576"
HISTORICAL_GZIP_SHA256 = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"
CANDIDATE_TREE_SHA256 = "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def input_metadata() -> dict[str, dict[str, object]]:
    rows = {name: {"size": (BASE / name).stat().st_size, "sha256": sha(BASE / name)}
            for name in INPUT_SHA256}
    for name, digest in INPUT_SHA256.items():
        assert rows[name]["sha256"] == digest, "fixed public input digest differs"
    return rows


def tar_metadata(path: Path) -> dict[str, object]:
    digest = hashlib.sha256()
    count = 0
    with gzip.open(path, "rb") as stream:
        while chunk := stream.read(64 * 1024):
            digest.update(chunk)
            count += len(chunk)
    return {"tar_bytes": count, "tar_sha256": digest.hexdigest()}


def main() -> None:
    inputs = input_metadata()
    OUTPUT.mkdir()  # Exclusive owned output; no adoption/overwrite of another run.
    reports: list[dict[str, object]] = []
    measured: list[dict[str, object]] = []
    verified: list[dict[str, object]] = []
    for index in (1, 2):
        bundle = OUTPUT / f"bundle{index}.tar.gz"
        command = [sys.executable, "-I", "/src/scripts/deploy/build_pinned_cli_bundle.py",
                   "--provider", PROVIDER, "--manifest", str(BASE / "manifest.json"),
                   "--artifact", str(BASE / "claude-linux-arm64"), "--output", str(bundle)]
        child = subprocess.run(command, cwd="/src", check=True, capture_output=True,
                               text=True, encoding="utf-8", timeout=WAIT_S)
        report = json.loads(child.stdout)
        assert type(report) is dict
        assert report["provider"] == PROVIDER and report["version"] == VERSION
        assert report["executed"] is False and report["installed"] is False
        assert report["installed_tree_measured"] is False
        compressed_sha256 = sha(bundle)
        assert compressed_sha256 == report["bundle_sha256"]
        assert bundle.stat().st_size == report["bundle_bytes"]
        tar = tar_metadata(bundle)
        assert tar["tar_bytes"] == report["tar_bytes"] == APPROVED_TAR_BYTES
        assert tar["tar_sha256"] == report["tar_sha256"] == APPROVED_TAR_SHA256
        assert report["candidate_installed_tree_sha256"] == CANDIDATE_TREE_SHA256
        assert report["installed_tree_format"] == "brain.cli.tree.v1"
        # Original authoritative in-memory verifier, unchanged IMAGE approval.
        # Never dump/asdict its artifact-bearing result and never call install_tree.
        result = verify_bundle(bundle.read_bytes(), PROVIDER, VERSION)
        assert result.provider == PROVIDER and result.version == VERSION
        assert result.tar_sha256 == tar["tar_sha256"]
        assert len(result.artifact) == 250_798_072
        verified.append({"provider": result.provider, "version": result.version,
                         "tar_sha256": result.tar_sha256, "artifact_bytes": len(result.artifact),
                         "verifier": "deploy.router.brain_cli_install.verify_bundle"})
        measured.append({**tar, "bundle_bytes": bundle.stat().st_size,
                         "bundle_sha256": compressed_sha256,
                         "compressed_matches_historical": compressed_sha256 == HISTORICAL_GZIP_SHA256})
        reports.append(report)
        del result
    assert reports[0] == reports[1]
    assert measured[0] == measured[1]
    assert verified[0] == verified[1]
    assert inputs == input_metadata(), "fixed public inputs changed across builds"
    print("P7_LINUX_TWO_BUILD_RESULT " + json.dumps({
        "format": "p7.linux-two-build.common.v1", "source_head_required": SOURCE_HEAD,
        "machine": platform.machine(), "python": platform.python_version(),
        "functional_wait_ms": FUNCTIONAL_JOURNAL_WAIT_MS,
        "inputs": inputs, "reports": reports, "measured": measured, "verified": verified,
        "historical_gzip_sha256": HISTORICAL_GZIP_SHA256,
        "equal": True, "executed": False, "installed": False,
        "installed_tree_measured": False, "native_qualified": False,
        "qualification": "BUILD_ONLY_NOT_PHASE_ACCEPTANCE",
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
