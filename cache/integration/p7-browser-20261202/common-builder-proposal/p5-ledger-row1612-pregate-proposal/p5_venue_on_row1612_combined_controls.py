from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

LEDGER = "docs/evidence/phase-5/exit-evidence.json"
PHASE = "docs/evidence/phase-5/phase-exit.json"
ROW1612_TARGET = "tests/unit/service/test_paper_runtime.py"
PRIOR_MANIFEST_SHA = "4b3b8c8d7f86bb1e9254f0c743c81c2356143a55f600e7c38420f49708c0bc25"
ROW1612_MANIFEST_SHA = "cac7ced4df271d88760962e0c0cefc0dc5c5a292e804936b738af9ede59d66d5"
TARGET = "tests/architecture/test_venue_static.py"
WRONG_PATH = "tests/architecture/test_process_boundaries.py"
GUARDS = ("self_oracle_guard.py", "strict_projection_guard.py", "fence_guard.py")
GIT_ENV = {
    "PATH": os.environ["PATH"],
    "LC_ALL": "C",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_TERMINAL_PROMPT": "0",
}


def digest(data):
    return sha256(data).hexdigest()


def git(repo, *args, data=None):
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Closed P5 Controller",
         "-c", "user.email=closed-p5-controller@invalid", "-c", "commit.gpgsign=false",
         "-c", "core.autocrlf=false", "-c", "core.hooksPath=/dev/null", *args],
        input=data, capture_output=True, check=True, env=GIT_ENV,
    ).stdout


def write(repo, name, data):
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def commit(repo, message):
    git(repo, "add", "-A", "--", ".")
    git(repo, "commit", "-qm", message)
    assert git(repo, "status", "--porcelain=v1") == b""
    return git(repo, "rev-parse", "HEAD").decode().strip()


def load_tool(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inspect_gate(tool, repo, base):
    # This is the actual gate's pin scanner in a tiny real Git fixture. Its
    # existing affected-only option keeps unrelated linters out of the control.
    proc = subprocess.run(
        [sys.executable, "-I", str(tool), str(repo), "--base", base, "--affected-only"],
        capture_output=True, text=True, encoding="utf-8", env=GIT_ENV, check=False,
    )
    assert not proc.stderr, proc.stderr
    return (
        proc.returncode,
        [line.strip() for line in proc.stdout.splitlines() if line.startswith("note: CLOSED_P5_EVIDENCE ")],
        [line.strip() for line in proc.stdout.splitlines() if line.startswith(" - ")],
    )


def main():
    if sys.platform != "linux":
        raise SystemExit("Controller requires its owned Linux temporary Git repository.")
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--prior-packet", type=Path, required=True)
    options = parser.parse_args()
    packet = options.packet.resolve(strict=True)
    prior_packet = options.prior_packet.resolve(strict=True)
    original_manifest = (prior_packet / "manifest.json").read_bytes()
    row_manifest = (packet / "manifest.json").read_bytes()
    assert digest(original_manifest) == PRIOR_MANIFEST_SHA
    assert digest(row_manifest) == ROW1612_MANIFEST_SHA
    manifest = json.loads(original_manifest)
    row1612 = json.loads(row_manifest)

    def payload(name):
        if name in ("pregate.py", "public-git-row1612-objects.pack", "p5_ledger_row1612_controls.py"):
            source, files = packet, row1612["files"]
        else:
            source, files = prior_packet, manifest["files"]
        data = (source / name).read_bytes()
        assert len(data) == files[name]["bytes"] and digest(data) == files[name]["sha256"], name
        return data

    with tempfile.TemporaryDirectory(prefix="p5-venue-pin-controls-") as temp:
        root = Path(temp)
        repo = root / "repo"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "base", "--template=")
        git(repo, "unpack-objects", "-q", data=payload("public-git-objects.pack"))
        git(repo, "unpack-objects", "-q", data=payload("public-git-row1612-objects.pack"))
        public_objects = manifest["public_git_objects"] + row1612["public_git_extension_objects"]
        assert len(public_objects) == len({row["oid"] for row in public_objects}) == 74
        objects = git(
            repo, "cat-file", "--batch-all-objects", "--batch-check=%(objectname) %(objecttype)",
        ).decode().splitlines()
        assert sorted(objects) == sorted(
            f"{row['oid']} {row['type']}" for row in public_objects
        )

        def read_object(head, path):
            return git(repo, "show", f"{head}:{path}")

        historical = manifest["historical_pins"]
        publication = historical["publication"]["head"]
        before_head = historical["before"]["head"]
        accepted_head = historical["accepted"]["head"]
        current_head = historical["current"]["head"]
        ledger = read_object(publication, LEDGER)
        phase = read_object(publication, PHASE)
        before = read_object(before_head, TARGET)
        accepted = read_object(accepted_head, TARGET)
        current = read_object(current_head, TARGET)
        wrong_path = read_object(before_head, WRONG_PATH)
        for data, key in (
            (ledger, "publication"), (phase, "phase_exit"), (before, "before"),
            (accepted, "accepted"), (current, "current"), (wrong_path, "wrong_path"),
        ):
            assert digest(data) == historical[key]["sha256"], key
        assert len({before, accepted, current, wrong_path}) == 4

        for location, name in (
            ("original", "pregate.original.py"), ("candidate", "pregate.py"),
        ):
            write(root, f"{location}/pregate.py", payload(name))
            for guard in GUARDS:
                write(root, f"{location}/{guard}", payload(f"guards/{guard}"))
        original_cli = root / "original/pregate.py"
        candidate_cli = root / "candidate/pregate.py"
        original = load_tool(original_cli, "p5_pregate_original")
        candidate = load_tool(candidate_cli, "p5_pregate_candidate")
        leaves = {(535, TARGET): digest(accepted), (546, TARGET): digest(accepted)}
        old = original.verified_p5_ledger_pins(LEDGER, ledger, read_object)
        assert old and not old.keys() & leaves.keys()
        paper_pin = row1612["source_pairs"]["accepted_paper_source"]
        historical_paper = read_object(accepted_head, ROW1612_TARGET)
        assert digest(historical_paper) == paper_pin["sha256"]
        assert (1612, ROW1612_TARGET) not in old
        expected_without_venue = old | {(1612, ROW1612_TARGET): digest(historical_paper)}
        assert candidate.verified_p5_ledger_pins(LEDGER, ledger, read_object) == expected_without_venue | leaves
        print("PASS exact Git ledger adds only the two authorized Venue leaves")

        original_phase = original.verified_p5_ledger_pins(PHASE, phase, read_object)
        assert original_phase
        assert candidate.verified_p5_ledger_pins(PHASE, phase, read_object) == original_phase
        print("PASS independent P5 phase-exit map unchanged")

        def overlay(head_to_change, path_to_change, replacement):
            def read(head, path):
                if (head, path) == (head_to_change, path_to_change):
                    return replacement
                return read_object(head, path)
            return read

        tampered_path = ledger.replace(
            b'"path": "tests/architecture/test_venue_static.py",\n      "before_source":',
            b'"path": "tests/architecture/test_process_boundaries.py",\n      "before_source":',
        )
        assert tampered_path != ledger
        for label, consumer, raw, read in (
            ("one extra ledger byte", LEDGER, ledger + b" ", read_object),
            ("same ledger from unrelated consumer", "docs/current-pin.json", ledger, read_object),
            ("different published bytes", LEDGER, ledger, overlay(publication, LEDGER, phase)),
            ("different target in ledger", LEDGER, tampered_path, read_object),
        ):
            assert candidate.verified_p5_ledger_pins(consumer, raw, read) == {}, label
            print("PASS refused", label)

        for label, head, replacement in (
            ("accepted bytes supplied as prior source", before_head, accepted),
            ("current bytes supplied as prior source", before_head, current),
            ("another real path supplied as prior source", before_head, wrong_path),
            ("current bytes supplied as accepted source", accepted_head, current),
            ("prior bytes supplied as accepted source", accepted_head, before),
            ("changed accepted-source digest", accepted_head, accepted + b"\n"),
        ):
            got = candidate.verified_p5_ledger_pins(LEDGER, ledger, overlay(head, TARGET, replacement))
            assert got == expected_without_venue, label
            print("PASS preserved old fields and refused", label)

        assert git(repo, "rev-parse", before_head).decode().strip() == before_head
        loose = repo / ".git/objects" / before_head[:2] / before_head[2:]
        assert loose.is_file() and not loose.is_symlink()
        withheld = root / "owned-withheld-before-object"
        loose.rename(withheld)
        try:
            try:
                read_object(before_head, TARGET)
            except subprocess.CalledProcessError:
                pass
            else:
                raise AssertionError("withholding the Git object did not block resolution")
            assert candidate.verified_p5_ledger_pins(LEDGER, ledger, read_object) == expected_without_venue
            assert candidate.verified_p5_ledger_pins(PHASE, phase, read_object) == original_phase
        finally:
            withheld.rename(loose)
        assert read_object(before_head, TARGET) == before
        print("PASS missing real prior commit leaves all other historical fields intact")

        write(repo, LEDGER, ledger)
        write(repo, PHASE, phase)
        write(repo, TARGET, accepted)
        write(repo, "docs/spec/readme-answers.md", b"# Controller fixture\n")
        base = commit(repo, "Accepted historic input for the pin controller")
        git(repo, "update-ref", "refs/remotes/origin/main", base)
        write(repo, TARGET, current)
        commit(repo, "Current fixture source")
        exact_old_errors = [
            f"- stale pin {LEDGER}:{line}: holds an earlier sha256 of {TARGET} "
            f"({digest(accepted)[:12]}...), committed is {digest(current)[:12]}..."
            for line, _ in leaves
        ]
        exact_notes = [
            f"note: CLOSED_P5_EVIDENCE {LEDGER}:{line}: {TARGET} sha256={digest(accepted)} "
            "verified against the published P5 product"
            for line, _ in leaves
        ]
        assert inspect_gate(original_cli, repo, base) == (1, [], exact_old_errors)
        assert inspect_gate(candidate_cli, repo, base) == (0, exact_notes, [])
        assert read_object("HEAD", TARGET) == current and read_object("HEAD", LEDGER) == ledger
        print("PASS actual pre-gate recognizes exact records and preserves live source and ledger bytes")

        foreign = "docs/current-pin.json"
        write(repo, foreign, b'{"other_evidence": "' + digest(accepted).encode() + b'"}\n')
        commit(repo, "Unrelated consumer with an outdated digest")
        code, notes, errors = inspect_gate(candidate_cli, repo, base)
        assert code == 1 and notes == exact_notes
        assert len(errors) == 1 and f"stale pin {foreign}:1:" in errors[0], errors
        print("PASS actual step 5b refuses an arbitrary consumer")

        git(repo, "switch", "-q", "-c", "live-base", base)
        live_pin = "tests/architecture/test_current_venue_pin.py"
        write(repo, live_pin, (
            "from hashlib import sha256\n"
            "from pathlib import Path\n\n"
            f'VENUE_SOURCE = ("{TARGET}", "{digest(accepted)}")\n\n'
            "def test_live_venue_file_identity() -> None:\n"
            "    path, required = VENUE_SOURCE\n"
            "    assert sha256(Path(path).read_bytes()).hexdigest() == required\n"
        ).encode())
        live_base = commit(repo, "Actual whole-file pin while historic fixture bytes are current")
        write(repo, TARGET, current)
        commit(repo, "Change the file without advancing its live consumer pin")
        code, notes, errors = inspect_gate(candidate_cli, repo, live_base)
        assert code == 1 and notes == exact_notes
        assert len(errors) == 2, errors
        assert any(f"stale pin in {live_pin}:" in row for row in errors), errors
        assert any(f"stale pin {live_pin}:4:" in row for row in errors), errors
        print("PASS actual pre-gate refuses a stale real current-file pin")
        assert git(repo, "status", "--porcelain=v1") == b""

    print("P5 HISTORICAL VENUE ORIGINAL SIXTEEN CONTROLS GREEN")
    payload("p5_ledger_row1612_controls.py")
    run = subprocess.run(
        [
            sys.executable, "-I", str(packet / "p5_ledger_row1612_controls.py"),
            "--packet", str(packet), "--prior-packet", str(prior_packet),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=GIT_ENV,
        check=False,
    )
    assert run.returncode == 0 and not run.stderr, (run.stdout, run.stderr)
    assert sum(line.startswith("PASS ") for line in run.stdout.splitlines()) == 4
    assert run.stdout.splitlines()[-1] == "P5 HISTORICAL ROW 1612 CONTROLLER GREEN"
    print(run.stdout, end="")
    print("P5 HISTORICAL VENUE AND ROW 1612 CONTROLLER GREEN")


if __name__ == "__main__":
    main()
