from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

DOCKERFILE = "scripts/linux-browser-runner.Dockerfile"
PROFILE = "deps/profiles/portal-browser-amd64.json"
CONSUMER = "tests/unit/scaffold/test_linux_browser_profile.py"
OTHER_DOCKERFILE = "docs/linux-browser-runner.Dockerfile"
OTHER_PROFILE = "docs/portal-browser-amd64.json"
OLD_B = (
    "tests/unit/boundary/test_scope_kr_rule.py",
    "tests/unit/risk/test_inputs.py",
    "tests/unit/risk/test_paper_guard_source.py",
    "tests/unit/risk/test_retry_observes_fresh.py",
)
GUARDS = ("self_oracle_guard.py", "strict_projection_guard.py", "fence_guard.py")
REASON_MARKER = "only because these changed files touch text/file I/O: "
MISSING_CONSUMER_FINDING = " - changed browser support input requires the tracked profile test: " + CONSUMER
DIRECT_IO_FIXTURE = b"\n\ndef _controller_direct_file_io(path: Path) -> bytes:\n    return path.read_bytes()\n"


def read_payload(packet: Path, records: dict, name: str) -> bytes:
    target = packet / name
    if not target.is_file() or target.is_symlink():
        raise RuntimeError(f"expected closed controller payload: {name}")
    raw = target.read_bytes()
    if records[name] != {"sha256": sha256(raw).hexdigest(), "bytes": len(raw)}:
        raise RuntimeError(f"controller payload identity mismatch: {name}")
    return raw


def load_existing_git_helpers(path: Path):
    spec = importlib.util.spec_from_file_location("p7_existing_private_git_helpers", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load the existing private Git helpers")
    helpers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helpers)
    return helpers


def invoke(tool: Path, repo: Path, base: str, git_env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(tool), str(repo), "--base", base, "--affected-only"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=git_env,
        check=False,
    )

def inspect(
    tool: Path, repo: Path, base: str, git_env: dict[str, str],
) -> tuple[list[str], list[str], list[str]]:
    result = invoke(tool, repo, base, git_env)
    if result.returncode != 0 or result.stderr:
        raise RuntimeError(f"actual private pregate failed ({result.returncode})\n{result.stdout}{result.stderr}")
    lines = result.stdout.splitlines()
    green = [line for line in lines if line.startswith("PREGATE GREEN ")]
    if len(green) != 1:
        raise RuntimeError("missing unique GREEN pre-gate verdict")

    def scope(label: str) -> list[str]:
        rows = [line[len(label):] for line in lines if line.startswith(label)]
        if len(rows) != 1:
            raise RuntimeError(f"expected a single {label!r}")
        value = json.loads(rows[0])
        if not isinstance(value, list) or value != sorted(set(value)):
            raise RuntimeError(f"invalid or duplicated {label!r}")
        return value

    a_reason = [line.split(REASON_MARKER, 1)[1] for line in lines if REASON_MARKER in line]
    if len(a_reason) > 1:
        raise RuntimeError("duplicate leg A reasons")
    return scope("PREGATE-AFFECTED "), scope("PREGATE-LEG-A "), a_reason[0].split(", ") if a_reason else []


def main() -> None:
    if sys.platform != "linux":
        raise SystemExit("Run the private controller in its owned Linux repository.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    packet = args.packet.resolve(strict=True)
    raw_manifest = (packet / "manifest.json").read_bytes()
    if sha256(raw_manifest).hexdigest() != args.manifest_sha256:
        raise RuntimeError("incorrect closed controller manifest digest")
    records = json.loads(raw_manifest)["files"]

    def payload(name: str) -> bytes:
        return read_payload(packet, records, name)

    if payload(Path(__file__).name) != Path(__file__).read_bytes():
        raise RuntimeError("controller identity differs from the guarded bundle")
    payload("p5_venue_controls.py")
    sys.dont_write_bytecode = True
    helpers = load_existing_git_helpers(packet / "p5_venue_controls.py")
    old_docker = payload("fixtures/ee940.Dockerfile")
    new_docker = payload("fixtures/369d.Dockerfile")
    old_profile = payload("fixtures/ee940.profile.json")
    new_profile = payload("fixtures/369d.profile.json")
    real_consumer = payload("fixtures/profile-consumer.py")
    assert real_consumer.endswith(b"\n")

    with tempfile.TemporaryDirectory(prefix="p7-portal-browser-scope-") as owned:
        root = Path(owned)
        repo = root / "repo"
        repo.mkdir()
        helpers.git(repo, "init", "-q", "-b", "base", "--template=")
        tools = {}
        for label in ("original", "candidate"):
            tools[label] = root / label / "pregate.py"
            helpers.write(root / label, "pregate.py", payload(f"pregate.{label}.py"))
            for name in GUARDS:
                helpers.write(root / label, name, payload(name))
        helpers.write(repo, DOCKERFILE, old_docker)
        helpers.write(repo, CONSUMER, real_consumer)
        for path in OLD_B:
            helpers.write(repo, path, b"# Tracked scope control.\n")
        for path in (OTHER_DOCKERFILE, OTHER_PROFILE):
            helpers.write(repo, path, b"baseline\n")
        single_docker_base = helpers.commit(repo, "scope fixture before profile")
        helpers.write(repo, PROFILE, old_profile)
        base = helpers.commit(repo, "coherent retained browser input pair")
        helpers.git(repo, "update-ref", "refs/remotes/origin/main", base)

        def run_case(
            label: str,
            reference: str,
            changes: dict[str, bytes],
            original: tuple[list[str], list[str], list[str]],
            candidate: tuple[list[str], list[str], list[str]] | None,
            *,
            removed: tuple[str, ...] = (),
        ) -> None:
            helpers.git(repo, "switch", "--quiet", "--detach", reference)
            for name, raw in changes.items():
                helpers.write(repo, name, raw)
            if removed:
                helpers.git(repo, "rm", "--", *removed)
            head = helpers.commit(repo, label) if changes or removed else reference
            seen = helpers.git(repo, "diff", "--name-only", "--diff-filter=AMR", reference, "HEAD").decode().splitlines()
            assert seen == sorted(changes), (label, seen)
            deleted = helpers.git(repo, "diff", "--name-only", "--diff-filter=D", reference, "HEAD").decode().splitlines()
            assert deleted == sorted(removed), (label, deleted)
            for tool, expected in (("original", original), ("candidate", candidate)):
                if expected is None:
                    actual = invoke(tools[tool], repo, reference, helpers.GIT_ENV)
                    lines = actual.stdout.splitlines()
                    assert actual.returncode == 1 and not actual.stderr, (label, actual.stdout, actual.stderr)
                    assert lines.count("PREGATE RED:") == 1, (label, lines)
                    assert [line for line in lines if line.startswith(" - ")] == [MISSING_CONSUMER_FINDING], (label, lines)
                    assert not any(line.startswith(("PREGATE-AFFECTED ", "PREGATE-LEG-A ")) for line in lines), (label, lines)
                else:
                    actual_scope = inspect(tools[tool], repo, reference, helpers.GIT_ENV)
                    assert actual_scope == expected, (label, tool, expected, actual_scope)
                assert helpers.git(repo, "rev-parse", "HEAD").decode().strip() == head
                assert helpers.git(repo, "status", "--porcelain=v1") == b""
            print("PASS", label, json.dumps({
                "original": original,
                "candidate": candidate if candidate is not None else "RED_MISSING_CONSUMER",
            }, separators=(",", ":")))

        none = ([], [], [])
        exact_pair = {DOCKERFILE: new_docker, PROFILE: new_profile}
        pair_reason = [PROFILE, DOCKERFILE]
        run_case("unchanged", base, {}, none, none)
        # There is deliberately no retained old profile in the Dockerfile-only input. A stale
        # old Dockerfile pin would stop the unchanged real gate before it prints any scope.
        run_case("dockerfile-only", single_docker_base, {DOCKERFILE: new_docker},
                 none, ([CONSUMER], [CONSUMER], [DOCKERFILE]))
        # A profile-only byte change with a still-coherent recipe binding is a valid changed input.
        run_case("profile-only", base, {PROFILE: old_profile + b"\n"},
                 none, ([CONSUMER], [CONSUMER], [PROFILE]))
        run_case("both-pinned-real-inputs", base, exact_pair,
                 none, ([CONSUMER], [CONSUMER], pair_reason))
        run_case("unrelated-identical-basenames", base,
                 {OTHER_DOCKERFILE: b"changed\n", OTHER_PROFILE: b"{}\n"}, none, none)
        run_case("dedup-existing-direct-io-consumer", base,
                 {**exact_pair, CONSUMER: real_consumer + DIRECT_IO_FIXTURE},
                 ([CONSUMER], [CONSUMER], [CONSUMER]),
                 ([CONSUMER], [CONSUMER], [CONSUMER, *pair_reason]))
        scope_fixture = {path: b"# Independently changed direct B fixture.\n" for path in OLD_B}
        scope_five = [OLD_B[0], *OLD_B[1:], CONSUMER]
        run_case("existing-four-plus-browser-pair", base, {**exact_pair, **scope_fixture},
                 (list(OLD_B), [], []), (scope_five, [CONSUMER], pair_reason))
        run_case("changed-pair-refuses-deleted-consumer", base, exact_pair, none, None, removed=(CONSUMER,))
        run_case("deletion-with-no-changed-support", base, {}, none, none, removed=(CONSUMER,))
        for label, tool in tools.items():
            assert tool.read_bytes() == payload(f"pregate.{label}.py")
            for name in GUARDS:
                assert (tool.parent / name).read_bytes() == payload(name)
    print("BROWSER-PREGATE-SCOPE-CONTROLS PASS 9 OWNED_CLEANUP")


if __name__ == "__main__":
    main()
