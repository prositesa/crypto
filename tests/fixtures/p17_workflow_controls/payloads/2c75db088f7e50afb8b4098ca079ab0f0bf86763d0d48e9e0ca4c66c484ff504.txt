"""Linux controller controls for the private portal-browser workflow proposal.

Supply a directory containing the three pinned public browser input files at
their original relative paths. The isolated Git repository and workflow cache
are created here. The simulated Gate child supplies controller evidence only.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from functools import partial
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

CASE = "portal-claude"
NODE = "tests/browser/portal_claude.py::test_real_chromium_claude_callbacks"
TEST_FILE = NODE.split("::", 1)[0]
PROFILE = "deps/profiles/portal-browser-amd64.json"
DOCKERFILE = "scripts/linux-browser-runner.Dockerfile"
SCOPE = "PORTAL_BROWSER_CALLBACKS_ONLY"
UNPROVEN = {"verdict": "UNKNOWN", "proven": False, "qualification": "UNQUALIFIED"}


def load_workflow():
    path = Path(__file__).resolve().with_name("qualify.py")
    spec = importlib.util.spec_from_file_location("qualify", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("The two private workflow files must be beside the harness")
    workflow = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workflow)
    return workflow


def refuses(action, error, detail=""):
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            action()
        except error as exc:
            assert detail in str(exc), str(exc)
        else:
            raise AssertionError(f"expected refusal: {detail}")


def read_json(path):
    return json.loads(path.read_bytes())


def gate_argv(label):
    return ["pytest", "--leg", "B", "--label", label, "--", NODE]


def report(code=0, *, counts=None, failures=(), deselected=0):
    return {
        "exit_status": code,
        "outcomes": {"passed": 1} if counts is None else counts,
        "deselected": deselected,
        "failures": list(failures),
        "skips": {},
        "skip_ids": {},
    }


def failure(node, kind, line):
    return {
        "id": node,
        "kind": kind,
        "fingerprint": sha256(line.encode()).hexdigest(),
        "lines": [line],
    }


class SimulatedGateProcess:
    pid = 4242

    def __init__(self, code):
        self.code = code

    def wait(self):
        return self.code


class Harness:
    def __init__(self, workflow, root, inputs):
        self.q, self.r = workflow, workflow.receipt
        self.repo = root / "repository"
        self.repo.mkdir()
        self.cache = self.repo / ".cache/integration"
        self.receipts = self.cache / "receipts"
        self.launches = 0
        self.git("init", "--initial-branch=main")
        self.git("config", "user.name", "Browser workflow harness")
        self.git("config", "user.email", "browser-workflow-harness@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.hooksPath", str(root / "empty-hooks"))
        (self.repo / ".gitignore").write_text("/.cache/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "Owned controller fixture")
        self.base = self.git("rev-parse", "HEAD")
        self.input_hashes = {}
        for name in (PROFILE, DOCKERFILE, TEST_FILE):
            body = (inputs / name).read_bytes()
            assert b"\r\n" not in body, f"copy raw Git LF source for {name}"
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            self.input_hashes[name] = sha256(body).hexdigest()
            self.git("add", "--", name)
        self.git("commit", "-m", "Pinned public browser inputs")
        self.source = self.r.ident(self.repo)
        assert self.source["status_porcelain"] == []
        profile = read_json(self.repo / PROFILE)
        self.image = {
            "tag": "trader-linux-browser-test:0123456789ab",
            "id": "sha256:" + "f" * 64,
            "parent_id": profile["parent"]["id"],
            "profile_sha256": self.input_hashes[PROFILE],
            "binaries": profile["binaries"],
            "packages": {row["name"]: row["version"] for row in profile["packages"]},
        }

    def git(self, *args):
        return self.r.git(self.repo, *args).stdout.strip()

    def argv(self, label):
        return [
            str(self.repo),
            label,
            "--browser-case",
            CASE,
            "--leg",
            "B",
            "--target",
            "x86",
            "--base",
            self.base,
        ]

    def output(self, label):
        return self.cache / "qualifications" / label

    def frozen(self, label):
        return self.cache / "frozen" / label

    def archive(self, label):
        return self.cache / "run-logs" / f"{label}.zip"

    def summary(self, label):
        return self.frozen(label) / ".cache/linux-gate" / label / "run-0001/summary.json"

    def result(self, label):
        return read_json(self.output(label) / "result.json")

    def gitdir(self, worktree):
        return Path(self.r.git(worktree, "rev-parse", "--absolute-git-dir").stdout.strip())

    def run(
        self,
        label,
        *,
        code=0,
        verdict="GREEN",
        pytest_result=None,
        marker=None,
        changes=None,
        write_summary=True,
    ):
        actual_popen = subprocess.Popen

        def launch(command, *args, **kwargs):
            if command[:3] != [sys.executable, "-I", "scripts/linux_gate.py"]:
                # Git, the pre-gate fixture process and lock ownership are real.
                return actual_popen(command, *args, **kwargs)
            self.launches += 1
            assert command[3:] == gate_argv(label)
            frozen = self.frozen(label)
            assert kwargs["cwd"] == frozen
            pinned = self.r.ident(frozen)
            assert pinned["detached"] is True and pinned["status_porcelain"] == []
            assert pinned["head"] == self.source["head"] and pinned["tree"] == self.source["tree"]
            assert pinned["tracked_index_sha256"] == self.source["tracked_index_sha256"]
            gitdir = self.gitdir(frozen)
            assert (gitdir / "locked").read_text(encoding="utf-8").strip() == f"receipt run {label}"
            assert len(list((gitdir / "receipt-runs").iterdir())) == 1
            raw = report() if pytest_result is None else pytest_result
            summary = {
                "label": label,
                "head": pinned["head"],
                "verdict": verdict,
                "machine": "x86_64",
                "portal_browser": self.image,
                "steps": {"pytest-B": {"exit": raw["exit_status"], "report": raw}},
                **(changes or {}),
            }
            if write_summary:
                self.r.write_json(self.summary(label), summary)
            outcome = {
                "GREEN": f"GREEN {label}: pytest-B",
                "RED": f"RED {label}: pytest-B: 1 finding(s)",
                "INFRA": f"RED {label}: infrastructure browser startup failed",
            }[verdict]
            output = outcome if marker is None else marker
            kwargs["stdout"].write((output + "\n").encode("utf-8"))
            return SimulatedGateProcess(code)

        with patch.object(subprocess, "Popen", launch), contextlib.redirect_stdout(io.StringIO()):
            exit_code = self.q.main(self.argv(label))
        return exit_code, self.result(label)

    def verify_archive(self, label, result):
        archive = self.archive(label)
        assert Path(result["archive"]) == archive
        assert sha256(archive.read_bytes()).hexdigest() == result["archive_sha256"]
        return archive


def cli_and_receipt_controls(h):
    q, r = h.q, h.r
    accepted = q.options(h.argv("CLI"))
    assert (accepted.browser_case, accepted.leg, accepted.target, accepted.base) == (
        CASE,
        "B",
        "x86",
        h.base,
    )
    assert r.browser_case_args("CLI", CASE) == gate_argv("CLI")
    for extra in (
        ["--leg", "A"],
        ["--target", "test"],
        ["--target", "test2"],
        ["--target", "test3"],
        ["--target", "arm64"],
        ["--browser-case", "other"],
        ["--base", "HEAD"],
        ["--"],
        ["--", NODE],
        ["--", NODE, "tests/public.py"],
        ["--", "-k", "callbacks"],
        ["--diagnostic"],
        ["--router-reason", "unexpected"],
        ["--show-passing-output"],
        ["--native-case", "brain-cli-approved-installed"],
        ["--native-case", "p6-native-capabilities"],
        ["--native-case", "p6-native-engine-prerequisite"],
        ["--native-batch", "batch.json"],
        ["--join-native-batch"],
        ["--final-delta", "delta.json"],
        ["--join-final-delta", "delta.json"],
        ["--focused-proof", "FOCUS"],
        ["--recover-native", "OLD"],
        ["--admit-native-recovery", "RECOVERED"],
    ):
        refuses(partial(q.options, [*h.argv("CLI"), *extra]), SystemExit)
    ordinary = [str(h.repo), "ORDINARY", "--leg", "B"]
    refuses(lambda: q.options([*ordinary, "--", NODE]), SystemExit)
    assert q.gate_args(q.options(ordinary), ["tests/public.py"]) == [
        "pytest",
        "--leg",
        "B",
        "--label",
        "ORDINARY",
        "--",
        "tests/public.py",
    ]

    unrelated = h.repo.parent / "unrelated-git"
    unrelated.mkdir()
    r.git(unrelated, "init", "--initial-branch=main")
    unrelated_argv = [str(unrelated), *h.argv("UNRELATED")[1:]]
    refuses(partial(q.main, unrelated_argv), RuntimeError, "canonical repository")
    assert not h.output("UNRELATED").exists()

    worktree = h.repo.parent / "manual-detached"
    old = h.repo.parent / "before-browser-inputs"
    h.git("worktree", "add", "--detach", str(worktree), h.source["head"])
    h.git("worktree", "add", "--detach", str(old), h.base)
    before = r.ident(worktree)
    assert before["detached"] is True and before["status_porcelain"] == []
    pre = subprocess.CompletedProcess(
        [sys.executable, "-I", str(r.PREGATE), str(worktree), "--base", h.base],
        0,
        "PREGATE GREEN controller fixture\n",
        "",
    )

    def direct(label, wt=worktree, **override):
        settings = {"delta": h.base, "pre": pre, "expected": before, "browser_case": CASE}
        command = override.pop("command", gate_argv(label))
        return r.run_receipted(wt, label, command, **(settings | override))

    refuses(lambda: direct("ATTACHED", h.repo), r.ReceiptRefusedError, "NOT_DETACHED")
    dirty = worktree / "owned-untracked.txt"
    dirty.write_text("private fixture dirt", encoding="utf-8")
    refuses(lambda: direct("DIRTY"), r.ReceiptRefusedError, "DIRTY")
    dirty.unlink()
    refuses(lambda: direct("WRONG-TREE", expected=r.ident(old)), r.ReceiptRefusedError, "changed")
    refuses(lambda: r.browser_case_source(old), r.ReceiptRefusedError, "tracked regular")
    affected_pre = subprocess.CompletedProcess([*pre.args, "--affected-only"], 0, pre.stdout, "")
    red = subprocess.CompletedProcess(pre.args, 1, "PREGATE RED controller fixture\n", "")
    for label, override in (
        ("NO-PREGATE", {"pre": None}),
        ("NO-BASE", {"delta": None}),
        ("NO-IDENTITY", {"expected": None}),
        ("PARTIAL", {"pre": affected_pre}),
        ("WRONG-NODE", {"command": [*gate_argv("WRONG-NODE")[:-1], "tests/public.py::test_other"]}),
        ("MIXED", {"command": [*gate_argv("MIXED"), "tests/public.py"]}),
    ):
        refuses(partial(direct, label, **override), r.ReceiptRefusedError, "full pre-gate")
    refuses(lambda: direct("RED-PREGATE", pre=red), r.ReceiptRefusedError, "not GREEN")
    refuses(
        lambda: direct("DIRECT-ORDINARY", browser_case=None),
        r.ReceiptRefusedError,
        "explicit browser case",
    )
    assert h.launches == 0
    h.git("worktree", "remove", str(worktree))
    h.git("worktree", "remove", str(old))


def terminal_controls(h):
    code, result = h.run("GREEN")
    assert code == 0 and result["status"] == "GREEN" and result["qualification"] == SCOPE
    assert result["pytest_leg_accepted"] is result["phase_accepted"] is False
    assert result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and result["leg_launched"] is True
    assert result["worktree_removed"] is True and not h.frozen("GREEN").exists()
    proof = result["browser_case_result"]
    assert proof["verdict"] == "GREEN" and proof["proven"] is True
    with zipfile.ZipFile(h.verify_archive("GREEN", result)) as saved:
        assert saved.testzip() is None
        raw = saved.read(proof["summary_member"])
        assert sha256(raw).hexdigest() == proof["summary_sha256"]
        assert json.loads(raw)["steps"]["pytest-B"]["report"] == report()
        child = json.loads(saved.read("receipts/GREEN.json"))
        assert child["scope"]["source_inputs_sha256"] == h.input_hashes
        assert child["scope"]["node"] == NODE and child["scope"]["target"] == "x86"
        assert child["scope"]["pytest_leg_accepted"] is child["scope"]["phase_accepted"] is False
        assert child["command"][1:] == gate_argv("GREEN") and child["browser_case_result"] == proof
        assert child["before"]["detached"] is child["after"]["detached"] is True
        assert h.r.unchanged(child["before"], child["after"])
        assert child["before"]["head"] == h.source["head"]

    bad_call = failure(NODE, "failed", "E   AssertionError: controller fixture")
    observed_red = report(1, counts={"failed": 1}, failures=[bad_call])
    code, result = h.run("RED", code=1, verdict="RED", pytest_result=observed_red)
    assert code == 1 and result["status"] == "RED"
    assert result["browser_case_result"]["proven"] is True and result["worktree_removed"] is True
    assert result["qualification"] == "UNQUALIFIED"

    infra = failure(NODE, "failed", "E   BrowserInfrastructureError: PORTAL_BROWSER_INFRA fixture")
    infra_report = report(1, counts={"failed": 1}, failures=[infra])
    code, result = h.run("INFRA", code=3, verdict="INFRA", pytest_result=infra_report)
    assert code == 3 and result["status"] == result["qualification"] == "UNQUALIFIED"
    assert result["browser_case_result"]["verdict"] == "INFRA"
    assert result["browser_case_result"]["proven"] is True and result["worktree_removed"] is True
    with zipfile.ZipFile(h.verify_archive("INFRA", result)) as saved:
        raw = saved.read(result["browser_case_result"]["summary_member"])
        assert json.loads(raw)["steps"]["pytest-B"]["report"] == infra_report
        assert b"RED INFRA: infrastructure" in saved.read("receipts/INFRA.stdout.txt")

    other = failure("tests/public.py::test_other", "failed", "E   AssertionError: unrelated")
    unknown = {
        "MARKER-ONLY": {"write_summary": False},
        "DOUBLE-MARKER": {"marker": "GREEN DOUBLE-MARKER: pytest-B\nGREEN DOUBLE-MARKER: pytest-B"},
        "DESELECTED": {"pytest_result": report(deselected=1)},
        "SKIPPED": {"pytest_result": report(counts={"passed": 1, "skipped": 1})},
        "GREEN-WRONG-NODE": {"pytest_result": report(failures=[other])},
        "RED-WRONG-NODE": {
            "code": 1,
            "verdict": "RED",
            "pytest_result": report(1, counts={"failed": 1}, failures=[other]),
        },
        "COLLECTION": {
            "code": 1,
            "verdict": "RED",
            "pytest_result": report(
                2,
                counts={"collect": 1},
                failures=[failure(NODE, "collect", "collection failed")],
            ),
        },
        "NO-TESTS": {"code": 1, "verdict": "RED", "pytest_result": report(5, counts={})},
        "SETUP-ONLY": {
            "code": 1,
            "verdict": "RED",
            "pytest_result": report(
                1,
                counts={"error": 1},
                failures=[failure(NODE, "error", "setup failed")],
            ),
        },
        "INFRA-OTHER-NODE": {
            "code": 3,
            "verdict": "INFRA",
            "pytest_result": report(
                1,
                counts={"failed": 1},
                failures=[{**infra, "id": other["id"]}],
            ),
        },
        "INFRA-MISSING-MARKER": {"code": 3, "verdict": "INFRA", "pytest_result": observed_red},
        "WRONG-HEAD": {"changes": {"head": h.base}},
        "WRONG-LABEL": {"changes": {"label": "OTHER"}},
        "WRONG-MACHINE": {"changes": {"machine": "aarch64"}},
    }
    for key, value in (
        ("profile_sha256", "0" * 64),
        ("parent_id", "sha256:" + "0" * 64),
        ("id", h.image["parent_id"]),
        ("binaries", {}),
        ("packages", {}),
    ):
        unknown[f"PIN-{key.upper()}"] = {"changes": {"portal_browser": {**h.image, key: value}}}
    for label, outcome in unknown.items():
        code, result = h.run(label, **outcome)
        assert code == 3 and result["browser_case_result"] == UNPROVEN, label
        assert result["qualification"] == "UNQUALIFIED" and result["worktree_removed"] is False
        assert h.frozen(label).is_dir() and h.r.ident(h.frozen(label))["status_porcelain"] == []


def collision_controls(h):
    collisions = {
        "OUTPUT": h.output("OUTPUT") / "foreign.keep",
        "FROZEN": h.frozen("FROZEN") / "foreign.keep",
        "ZIP": h.archive("ZIP"),
        "DIAGNOSTIC": h.cache / "diagnostics/DIAGNOSTIC/foreign.keep",
        "NATIVE-LOG": h.repo / ".cache/linux-gate/NATIVE-LOG/foreign.keep",
        "RECEIPT": h.receipts / "receipt.stdout.txt",
    }
    for label, foreign in collisions.items():
        foreign.parent.mkdir(parents=True, exist_ok=True)
        foreign.write_bytes(b"independent existing evidence")
        launches = h.launches
        refuses(partial(h.q.main, h.argv(label)), h.r.ReceiptRefusedError, "LABEL_USED")
        assert h.launches == launches and foreign.read_bytes() == b"independent existing evidence"
        assert not h.output(label).exists() or label == "OUTPUT"
        assert not (h.output(label) / "source.json").exists()
        assert not h.archive(label).exists() or label == "ZIP"

    label = "RACED-RECEIPT"
    late = h.receipts / f"{label}.stderr.txt"
    real_run_logged = h.q.run_logged

    def receipt_arrives(*args, **kwargs):
        completed = real_run_logged(*args, **kwargs)
        late.write_bytes(b"foreign evidence between preallocation and launch")
        return completed

    launches = h.launches
    with patch.object(h.q, "run_logged", receipt_arrives):
        code, result = h.run(label)
    assert h.launches == launches and code == 2 and result["status"] == "REFUSED"
    assert result["leg_launched"] is False and result["worktree_removed"] is True
    assert late.read_bytes() == b"foreign evidence between preallocation and launch"
    with zipfile.ZipFile(h.verify_archive(label, result)) as saved:
        assert all(not name.startswith("receipts/") for name in saved.namelist())


def post_child_fault_controls(h):
    q, r = h.q, h.r
    source_label, summary_label, lock_label = "SOURCE-FAULT", "ARCHIVE-FAULT", "CLEANUP-FAULT"
    real_case, real_archive, real_cleanup = q.browser_case, q.archive_logs, q.cleanup

    def dirty_source(frozen, *args, **kwargs):
        result = real_case(frozen, *args, **kwargs)
        target = frozen / TEST_FILE
        target.write_bytes(target.read_bytes() + b"\n# owned fixture change after child\n")
        return result

    def changed_summary(*args, **kwargs):
        summary = h.summary(summary_label)
        summary.write_bytes(summary.read_bytes() + b"\n")
        return real_archive(*args, **kwargs)

    def newly_held(frozen, *args, **kwargs):
        h.git("worktree", "lock", "--reason", "independent fixture owner", str(frozen))
        return real_cleanup(frozen, *args, **kwargs)

    faults = (
        (source_label, "browser_case", dirty_source, "IDENTITY_UNPROVEN", ""),
        (
            summary_label,
            "archive_logs",
            changed_summary,
            "BROWSER_CASE_PRESERVATION_UNPROVEN",
            "browser summary changed",
        ),
        (
            lock_label,
            "cleanup",
            newly_held,
            "BROWSER_CASE_PRESERVATION_UNPROVEN",
            "worktree lock/run markers exist",
        ),
    )
    for label, seam, fault, status, error in faults:
        with patch.object(q, seam, fault):
            code, result = h.run(label)
        assert code == 3 and result["status"] == status
        assert (
            result["qualification"] == "UNQUALIFIED" and result["browser_case_result"] == UNPROVEN
        )
        assert result["browser_child_result"]["verdict"] == "GREEN"
        assert result["browser_child_result"]["proven"] is True
        assert result["worktree_removed"] is False and h.frozen(label).is_dir()
        assert error in result.get("preservation_error", "")
        raw = read_json(h.receipts / f"{label}.json")
        assert raw["browser_case_result"] == result["browser_child_result"]
    assert r.ident(h.frozen(source_label))["status_porcelain"]
    assert not h.archive(summary_label).exists()
    h.verify_archive(lock_label, h.result(lock_label))
    lock = h.gitdir(h.frozen(lock_label)) / "locked"
    assert lock.read_text(encoding="utf-8").strip() == "independent fixture owner"


def main():
    if sys.platform != "linux" or len(sys.argv) != 2:
        raise SystemExit(
            "Linux usage: python3.14 -I -B browser_workflow_harness.py PUBLIC_INPUT_ROOT"
        )
    workflow = load_workflow()
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    with tempfile.TemporaryDirectory(prefix="p7-browser-workflow-") as directory:
        root = Path(directory)
        pregate = root / "controller_pregate.py"
        pregate.write_text(
            "import sys\n"
            "assert len(sys.argv) == 4 and sys.argv[2] == '--base'\n"
            "print('PREGATE GREEN controller fixture')\n",
            encoding="utf-8",
        )
        with (
            patch.object(workflow, "CANON", root / "repository"),
            patch.object(workflow.receipt, "CANON", root / "repository"),
            patch.object(workflow.receipt, "PREGATE", pregate),
            patch.object(workflow.receipt, "ENV", env),
        ):
            h = Harness(workflow, root, Path(sys.argv[1]).resolve(strict=True))
            cli_and_receipt_controls(h)
            terminal_controls(h)
            collision_controls(h)
            post_child_fault_controls(h)
            print(
                f"PASS browser workflow controller assertions ({h.launches} simulated Gate children)"
            )


if __name__ == "__main__":
    main()
