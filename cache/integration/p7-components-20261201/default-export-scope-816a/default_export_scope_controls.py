"""Closed real-Git/CLI controls for the exact registry-export input family."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

EXPORT = "config/settings/defaults.export.toml"
CONSUMER = "tests/unit/config/test_export_and_scan.py"
OTHER = "docs/defaults.export.toml"
EXISTING_B = "tests/unit/config/test_brain_keys.py"
GUARDS = ("self_oracle_guard.py", "strict_projection_guard.py", "fence_guard.py")
RED_LINE = " - changed defaults export requires the tracked registry export test: " + CONSUMER
NONE = ([], [], [])


def main() -> None:
    if sys.platform != "linux":
        raise SystemExit("Use the existing owned Linux controls path.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    packet = args.packet.resolve(strict=True)
    raw = (packet / "manifest.json").read_bytes()
    assert sha256(raw).hexdigest() == args.manifest_sha256
    records = json.loads(raw)
    paths = {
        name: row["runtime_path"] for name, row in records["external_inputs"].items()
    }

    def read(name: str, *, external: bool = False) -> bytes:
        manifest_section = "external_inputs" if external else "files"
        path = packet / (paths[name] if external else name)
        assert path.is_file() and not path.is_symlink()
        raw_bytes = path.read_bytes()
        row = records[manifest_section][name]
        assert (len(raw_bytes), sha256(raw_bytes).hexdigest()) == (row["bytes"], row["sha256"])
        return raw_bytes

    assert read(Path(__file__).name) == Path(__file__).read_bytes()
    old_controller = read("browser_scope_controls.py", external=True)
    git_helpers = read("p5_venue_controls.py", external=True)
    original_export = read("fixtures/defaults.before.toml")
    changed_export = read("fixtures/defaults.after.toml")
    test_source = read("fixtures/registry-export-consumer.py")
    assert original_export != changed_export
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix="p7-default-export-scope-") as owned:
        root = Path(owned)
        prior = root / "browser_scope_controls.py"
        prior.write_bytes(old_controller)
        from importlib.util import module_from_spec, spec_from_file_location

        spec = spec_from_file_location("p7_existing_browser_scope_controls", prior)
        assert spec is not None and spec.loader is not None
        browser = module_from_spec(spec)
        spec.loader.exec_module(browser)
        helper_path = root / "p5_venue_controls.py"
        helper_path.write_bytes(git_helpers)
        helpers = browser.load_existing_git_helpers(helper_path)
        repo = root / "repo"
        repo.mkdir()
        helpers.git(repo, "init", "-q", "-b", "base", "--template=")
        tools = {}
        for label in ("original", "candidate"):
            tools[label] = root / label / "pregate.py"
            helpers.write(root / label, "pregate.py", read(f"pregate.{label}.py"))
            for name in GUARDS:
                helpers.write(root / label, name, read(name, external=True))

        helpers.write(repo, EXPORT, original_export)
        helpers.write(repo, CONSUMER, test_source)
        helpers.write(repo, EXISTING_B, b"# Tracked independent B control.\n")
        helpers.write(repo, OTHER, b"# Unrelated same basename.\n")
        base = helpers.commit(repo, "tracked export and exact test consumer")
        helpers.git(repo, "update-ref", "refs/remotes/origin/main", base)

        def run_case(
            label: str,
            changes: dict[str, bytes],
            original: tuple[list[str], list[str], list[str]],
            candidate: tuple[list[str], list[str], list[str]] | None,
            *,
            removed: tuple[str, ...] = (),
        ) -> None:
            helpers.git(repo, "switch", "--quiet", "--detach", base)
            for name, blob in changes.items():
                helpers.write(repo, name, blob)
            if removed:
                helpers.git(repo, "rm", "--", *removed)
            head = helpers.commit(repo, label) if changes or removed else base
            diff = helpers.git(repo, "diff", "--name-only", "--diff-filter=AMR", base, "HEAD")
            assert diff.decode().splitlines() == sorted(changes)
            deleted = helpers.git(repo, "diff", "--name-only", "--diff-filter=D", base, "HEAD")
            assert deleted.decode().splitlines() == sorted(removed)

            def check_missing(tool: Path) -> None:
                result = browser.invoke(tool, repo, base, helpers.GIT_ENV)
                lines = result.stdout.splitlines()
                assert result.returncode == 1 and result.stderr == "", (label, lines)
                assert lines.count("PREGATE RED:") == 1, (label, lines)
                assert [line for line in lines if line.startswith(" - ")] == [RED_LINE]
                assert not any(line.startswith(("PREGATE-AFFECTED ", "PREGATE-LEG-A ")) for line in lines)

            for tool, expected in (("original", original), ("candidate", candidate)):
                if expected is None:
                    check_missing(tools[tool])
                else:
                    measured = browser.inspect(tools[tool], repo, base, helpers.GIT_ENV)
                    assert measured == expected, (label, tool, expected, measured)
                assert helpers.git(repo, "rev-parse", "HEAD").decode().strip() == head
                assert helpers.git(repo, "status", "--porcelain=v1") == b""
            print("PASS", label)

        selected = ([CONSUMER], [CONSUMER], [EXPORT])
        run_case("unchanged", {}, NONE, NONE)
        run_case("actual-export-change-adds-original-test", {EXPORT: changed_export}, NONE, selected)
        run_case("unrelated-same-basename", {OTHER: b"# Changed elsewhere.\n"}, NONE, NONE)
        run_case(
            "dedup-existing-direct-io-consumer",
            {EXPORT: changed_export, CONSUMER: test_source + browser.DIRECT_IO_FIXTURE},
            ([CONSUMER], [CONSUMER], [CONSUMER]),
            ([CONSUMER], [CONSUMER], [CONSUMER, EXPORT]),
        )
        run_case(
            "retains-independent-existing-b",
            {EXPORT: changed_export, EXISTING_B: b"# Independently changed B control.\n"},
            ([EXISTING_B], [], []),
            ([EXISTING_B, CONSUMER], [CONSUMER], [EXPORT]),
        )
        run_case(
            "changed-export-refuses-deleted-consumer",
            {EXPORT: changed_export}, NONE, None, removed=(CONSUMER,),
        )
        run_case("deletion-with-no-export-change", {}, NONE, NONE, removed=(CONSUMER,))
        for label, tool in tools.items():
            assert tool.read_bytes() == read(f"pregate.{label}.py")
            for name in GUARDS:
                assert (tool.parent / name).read_bytes() == read(name, external=True)
    print("DEFAULT-EXPORT-PREGATE-SCOPE-CONTROLS PASS 7 OWNED_CLEANUP")


if __name__ == "__main__":
    main()
