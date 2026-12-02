# ruff: noqa: INP001, S603, S607, T201, PT009, PT027 -- Private Git and local gate stub only.
"""Linux controls for copied P6 workflow candidates; no native or router contact."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import sys
import unittest
import zipfile
from pathlib import Path

_CASE = "p6-native-image-build"
_EXPECTED = {
    "qualify.py": "20153fd6c0af90bf287eb1ed9e5d662265523c0221c3580eb98a37b856d51d8f",
    "run_with_receipt.py": "bf337abeb6d2767d0816a61c4df461a1034d7568279da21bf94ae482a3b02148",
}


def load_candidate():
    directory = Path(__file__).resolve().parent
    for name, expected in _EXPECTED.items():
        path = directory / name
        if (
            path.is_symlink()
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            raise RuntimeError("candidate fixture bytes differ")
    path = directory / "qualify.py"
    spec = importlib.util.spec_from_file_location("p6_candidate_qualify", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("candidate unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if Path(module.receipt.__file__).resolve() != directory / "run_with_receipt.py":
        raise RuntimeError("receipt outside candidate fixture")
    return module


_STUB = r"""
import json, os, subprocess, sys
from pathlib import Path

label = sys.argv[sys.argv.index("--label") + 1]
case = sys.argv[sys.argv.index("--root-control") + 1]
if case != "p6-native-image-build":
    print(f"GREEN {label}: {case} component only; private stub")
    sys.exit(0)
variant = os.environ.get("P6_CONTROL_VARIANT", "complete")
allowed = {"complete", "red", "debt", "missing", "bad_snapshot", "bad_phase", "bad_pytest", "bad_head", "wrong_target", "bad_qualification", "dirty", "infra", "bad_snapshot_nonzero", "missing_namespace", "missing_control", "red_bad_snapshot", "missing_transfer", "bad_transfer_head", "bad_transfer_path", "bad_image_hash", "missing_built", "bad_log_hash"}
if variant not in allowed:
    sys.exit(3)
common = Path(subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True, check=True).stdout.strip()).resolve()
head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
run = common.parent / ".cache/linux-gate" / label / "run-0001"
run.mkdir(parents=True)
red = variant in {"red", "debt", "red_bad_snapshot"}
summary = {
    "target": {"name": "test", "hostname": "trader-test", "host": "root@172.31.0.3"},
    "pytest_leg_accepted": False, "phase_accepted": False, "native_case": case, "head": head,
    "verdict": "RED" if red else "GREEN", "complete": True,
    "qualification": "UNQUALIFIED" if red else "DIAGNOSTIC_NOT_QUALIFYING",
    "namespace_removed": variant != "debt", "steps": {"snapshot-after": {"exit": 0}},
    "root_control": {"case": case},
}
owner = label + "--role-" + "a" * 32
summary["router"] = {"run": owner}
summary["p6_image_transfer"] = {
    "format": "linux-gate.p6-image-transfer.v1", "head": head, "run": owner,
    "logs": {"p6-image-build.log": {"size": 0, "sha256": "d" * 64},
             "p6-image-prune.log": {"size": 0, "sha256": "e" * 64}},
    "archive": {"name": "p6-image.tar", "size": 1, "sha256": "a" * 64,
                "image_id": "sha256:" + "b" * 64,
                "path": str(common.parent / ".cache/integration/p6-image-results" / owner / "p6-image.tar")},
}
summary["root_control"]["observations"] = {"image": {
    "head": head, "image_id": "sha256:" + "b" * 64,
    "archive": {"name": "p6-image.tar", "size": 1, "sha256": "a" * 64},
    "build": {"log": {"sha256": "d" * 64}}, "prune_log_sha256": "e" * 64,
}}
if variant == "missing_built": summary["root_control"].pop("observations")
if variant == "bad_log_hash": summary["p6_image_transfer"]["logs"]["p6-image-build.log"]["sha256"] = "x" * 64
if variant == "missing_transfer": summary.pop("p6_image_transfer")
if variant == "bad_transfer_head": summary["p6_image_transfer"]["head"] = "0" * 40
if variant == "bad_transfer_path": summary["p6_image_transfer"]["archive"]["path"] = "/tmp/not-owned"
if variant == "bad_image_hash": summary["p6_image_transfer"]["archive"]["sha256"] = "x" * 64
if variant == "bad_snapshot": summary["steps"]["snapshot-after"]["exit"] = False
if variant in {"bad_snapshot_nonzero", "red_bad_snapshot"}: summary["steps"]["snapshot-after"]["exit"] = 1
if variant == "missing_namespace": summary.pop("namespace_removed")
if variant == "missing_control": summary["root_control"] = None
if variant == "bad_phase": summary["phase_accepted"] = True
if variant == "bad_pytest": summary["pytest_leg_accepted"] = True
if variant == "bad_head": summary["head"] = "0" * 40
if variant == "wrong_target": summary["target"]["host"] = "root@172.31.0.2"
if variant == "bad_qualification": summary["qualification"] = "NATIVE_GREEN"
if variant == "infra": summary.update(verdict="INFRA", qualification="UNQUALIFIED")
if variant != "missing": (run / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
if variant == "dirty": Path(".gitignore").write_text("dirty original public fixture\n", encoding="utf-8")
if variant == "infra": sys.exit(3)
print(f"{'RED' if red else 'GREEN'} {label}: {case} component only; private stub")
sys.exit(1 if red else 0)
"""


class NativePolicyControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.q = load_candidate()
        cls.r = cls.q.receipt
        cls.private = tempfile.TemporaryDirectory(prefix="p6-workflow-private-")
        cls.root = Path(cls.private.name)
        cls.repo, cls.frozen = cls.root / "repo", cls.root / "frozen"
        cls.repo.mkdir()
        scripts = cls.repo / "scripts"
        scripts.mkdir()
        compile(_STUB, "scripts/linux_gate.py", "exec")
        (scripts / "linux_gate.py").write_text(_STUB, encoding="utf-8")
        (cls.repo / ".gitignore").write_text(".cache/\n", encoding="utf-8")
        cls.git("init", str(cls.repo), cwd=cls.root)
        cls.git("config", "user.name", "P6 private workflow controls")
        cls.git("config", "user.email", "p6-private-control@invalid.example")
        cls.git("add", ".gitignore", "scripts/linux_gate.py")
        cls.git("commit", "-m", "Private diagnostic subject")
        cls.head = cls.git("rev-parse", "HEAD").stdout.strip()
        cls.git("update-ref", "refs/remotes/origin/main", cls.head)
        cls.git("worktree", "add", "--detach", str(cls.frozen), cls.head)
        cls.r.CANON = cls.q.CANON = cls.repo
        cls.pregate_marker = cls.root / "pregate-called"
        pregate = f"from pathlib import Path\nPath({str(cls.pregate_marker)!r}).write_text('called')\nprint('PREGATE GREEN private')\n"
        compile(pregate, "private-pregate", "exec")
        cls.r.PREGATE = cls.root / "private-pregate.py"
        cls.r.PREGATE.write_text(pregate, encoding="utf-8")
        cls.before = cls.r.ident(cls.frozen)
        cls.serial = 0

    @classmethod
    def tearDownClass(cls) -> None:
        cls.private.cleanup()

    @classmethod
    def git(cls, *args: str, cwd: Path | None = None):
        return subprocess.run(
            ["git", "-C", str(cwd or cls.repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )

    def tearDown(self) -> None:
        os.environ.pop("P6_CONTROL_VARIANT", None)
        self.pregate_marker.unlink(missing_ok=True)
        (self.frozen / ".gitignore").write_text(".cache/\n", encoding="utf-8")
        self.assertTrue(self.r.unchanged(self.before, self.r.ident(self.frozen)))

    def label(self) -> str:
        type(self).serial += 1
        return f"P6-DIAG-POLICY-{self.serial:03}"

    def options(self, *extra: str):
        return self.q.options(
            [
                str(self.frozen),
                self.label(),
                "--leg",
                "B",
                "--target",
                "test",
                "--native-case",
                _CASE,
                *extra,
            ]
        )

    def rejected(self, values: list[str]) -> None:
        with (
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as stopped,
        ):
            self.q.options(values)
        self.assertEqual(stopped.exception.code, 2)

    def test_closed_diagnostic_options_and_old_case_maps(self) -> None:
        args = self.options("--diagnostic", "--router-reason", "namespace control")
        self.assertEqual((args.leg, args.target, args.selectors), ("B", "test", []))
        base = [
            str(self.frozen),
            self.label(),
            "--leg",
            "B",
            "--target",
            "test",
            "--native-case",
            _CASE,
        ]
        for extra in ([], ["--diagnostic"], ["--diagnostic", "--router-reason", " "]):
            self.rejected([*base, *extra])
        good = [*base, "--diagnostic", "--router-reason", "namespace control"]
        for suffix in (
            ["--"],
            ["--", "tests/unit/example.py"],
            ["--show-passing-output"],
            ["--focused-proof", "X"],
            ["--native-batch", "x"],
            ["--final-delta", "x"],
            ["--base", "HEAD"],
        ):
            self.rejected([*good, *suffix])
        for flag, value in (
            ("--leg", "A"),
            ("--target", "x86"),
            ("--target", "test2"),
            ("--target", "test3"),
        ):
            changed = list(good)
            changed[changed.index(flag) + 1] = value
            self.rejected(changed)
        self.assertEqual(self.r.native_case_target("ollama-model-store"), "test3")
        self.assertEqual(self.r.native_case_target("brain-b6-composed"), "test2")
        self.assertEqual(
            self.r.NATIVE_CASE_QUALIFICATIONS[_CASE], "DIAGNOSTIC_NOT_QUALIFYING"
        )
        for case, target in (
            ("brain-b6-composed", "test2"),
            ("ollama-model-store", "test3"),
        ):
            ordinary = [
                str(self.frozen),
                self.label(),
                "--leg",
                "B",
                "--target",
                target,
                "--native-case",
                case,
            ]
            self.assertEqual(self.q.options(ordinary).target, target)
            self.rejected([*ordinary, "--diagnostic"])

    def execute(self, variant: str):
        label = self.label()
        output = self.repo / ".cache/integration/diagnostics" / label
        os.environ["P6_CONTROL_VARIANT"] = variant
        self.assertFalse(self.r.ident(self.repo)["detached"])
        code = self.q.main(
            [
                str(self.repo),
                label,
                "--leg",
                "B",
                "--target",
                "test",
                "--native-case",
                _CASE,
                "--diagnostic",
                "--router-reason",
                "namespace control",
            ]
        )
        data = json.loads((output / "result.json").read_text(encoding="utf-8"))
        record = json.loads(
            (self.repo / ".cache/integration/receipts" / f"{label}.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(data["qualification"], "DIAGNOSTIC_NOT_QUALIFYING")
        self.assertEqual(data["pregate_status"], "NOT_RUN_DIAGNOSTIC")
        self.assertEqual(data["router_reason"], "namespace control")
        self.assertFalse(self.pregate_marker.exists())
        self.assertIs(data["before"]["detached"], True)
        self.assertEqual(data["before"]["head"], self.head)
        self.assertEqual(record["scope"], "DIAGNOSTIC_NOT_QUALIFYING")
        archive = Path(data["archive"])
        self.assertEqual(
            hashlib.sha256(archive.read_bytes()).hexdigest(), data["archive_sha256"]
        )
        with zipfile.ZipFile(archive) as zipped:
            self.assertIsNone(zipped.testzip())
        return code, data, record

    def test_actual_private_git_receipt_accepts_only_complete_diagnostic(self) -> None:
        code, data, record = self.execute("complete")
        self.assertEqual(code, 0)
        self.assertEqual(data["status"], "DIAGNOSTIC_COMPLETE")
        self.assertEqual(data["diagnostic"]["observation"], "COMPLETE")
        self.assertIs(data["diagnostic"]["phase_accepted"], False)
        self.assertIs(data["diagnostic"]["pytest_leg_accepted"], False)
        self.assertIs(data["diagnostic"]["namespace_removed"], True)
        self.assertIs(data["native_courier_retired"], True)
        self.assertIs(data["worktree_removed"], True)
        self.assertFalse(Path(data["frozen"]).exists())
        with zipfile.ZipFile(data["archive"]) as zipped:
            self.assertTrue(
                any(name.endswith("summary.json") for name in zipped.namelist())
            )
        self.assertEqual(record["identity"], "PROVEN_CLEAN_AND_UNCHANGED")
        self.assertEqual(record["state"], "TERMINAL")
        self.assertTrue(self.r.unchanged(record["before"], record["after"]))

    def test_red_and_cleanup_debt_are_preserved_without_green_promotion(self) -> None:
        code, data, _record = self.execute("red")
        self.assertNotEqual(code, 0)
        self.assertEqual(data["status"], "DIAGNOSTIC_RED")
        self.assertEqual(data["diagnostic"]["observation"], "RED")
        self.assertEqual(data["diagnostic"]["gate_verdict"], "RED")
        self.assertIs(data["worktree_removed"], True)
        code, data, _record = self.execute("debt")
        self.assertNotEqual(code, 0)
        self.assertEqual(data["diagnostic"]["observation"], "UNKNOWN")
        self.assertEqual(data["diagnostic"]["gate_verdict"], "RED")
        self.assertIs(data["diagnostic"]["namespace_removed"], False)
        self.assertIs(data["worktree_removed"], False)
        self.assertTrue(Path(data["frozen"]).is_dir())
        self.assertTrue(
            (
                self.repo
                / ".cache/linux-gate"
                / data["label"]
                / "run-0001/summary.json"
            ).is_file()
        )

    def test_missing_or_unsafe_terminal_never_becomes_complete(self) -> None:
        for variant in (
            "missing",
            "bad_snapshot",
            "bad_snapshot_nonzero",
            "missing_namespace",
            "missing_control",
            "red_bad_snapshot",
            "bad_phase",
            "bad_pytest",
            "bad_head",
            "wrong_target",
            "bad_qualification",
            "missing_transfer",
            "bad_transfer_head",
            "bad_transfer_path",
            "bad_image_hash",
            "missing_built",
            "bad_log_hash",
            "dirty",
            "infra",
        ):
            with self.subTest(variant=variant):
                code, data, _record = self.execute(variant)
                self.assertNotEqual(code, 0)
                self.assertEqual(data["diagnostic"]["observation"], "UNKNOWN")
                self.assertIs(data["worktree_removed"], False)
                self.assertTrue(Path(data["frozen"]).is_dir())
                if variant == "red_bad_snapshot":
                    self.assertEqual(data["diagnostic"]["gate_verdict"], "RED")
                if variant == "dirty":
                    self.assertEqual(data["identity"], "IDENTITY_UNPROVEN")
                (self.frozen / ".gitignore").write_text(".cache/\n", encoding="utf-8")

    def test_receipt_refuses_bypasses_and_non_detached_source(self) -> None:
        for mutation in (
            "ordinary",
            "target",
            "leg",
            "selector",
            "missing_expected",
            "batch",
        ):
            label = self.label()
            command = self.r.native_case_args(label, _CASE)
            context = {
                "diagnostic": True,
                "expected": self.before,
                "native_case": _CASE,
            }
            if mutation == "ordinary":
                context["diagnostic"] = False
            if mutation == "target":
                command[command.index("--target") + 1] = "test3"
            if mutation == "leg":
                command[command.index("--leg") + 1] = "A"
            if mutation == "selector":
                command += ["--", "tests/unit/example.py"]
            if mutation == "missing_expected":
                context["expected"] = None
            if mutation == "batch":
                context["native_batch"] = {}
            with (
                self.subTest(mutation=mutation),
                self.assertRaises(self.r.ReceiptRefusedError),
            ):
                self.r.run_receipted(self.frozen, label, command, **context)
        label = self.label()
        with self.assertRaises(self.r.ReceiptRefusedError):
            self.r.run_receipted(
                self.repo,
                label,
                self.r.native_case_args(label, _CASE),
                diagnostic=True,
                expected=self.r.ident(self.repo),
                native_case=_CASE,
            )

    def test_old_cases_keep_their_pregate_and_scope_contract(self) -> None:
        for case in ("brain-b6-composed", "ollama-model-store"):
            label = self.label()
            command = self.r.native_case_args(label, case)
            args = {
                "delta": self.head,
                "pre": subprocess.CompletedProcess(
                    [], 0, "PREGATE GREEN private\n", ""
                ),
                "expected": self.before,
                "native_case": case,
            }
            code, record = self.r.run_receipted(self.frozen, label, command, **args)
            self.assertEqual(code, 0)
            self.assertEqual(record["scope"]["target"], self.r.native_case_target(case))
            self.assertIs(record["scope"]["phase_accepted"], False)
            self.assertIs(record["scope"]["pytest_leg_accepted"], False)
            label = self.label()
            args["pre"] = subprocess.CompletedProcess(
                [], 1, "PREGATE RED private\n", ""
            )
            with self.assertRaises(self.r.ReceiptRefusedError):
                self.r.run_receipted(
                    self.frozen, label, self.r.native_case_args(label, case), **args
                )

    def test_old_cli_still_runs_the_official_pregate(self) -> None:
        for case, target in (
            ("brain-b6-composed", "test2"),
            ("ollama-model-store", "test3"),
        ):
            with self.subTest(case=case):
                self.pregate_marker.unlink(missing_ok=True)
                label = self.label()
                code = self.q.main(
                    [
                        str(self.repo),
                        label,
                        "--leg",
                        "B",
                        "--target",
                        target,
                        "--native-case",
                        case,
                    ]
                )
                result = json.loads(
                    (
                        self.repo
                        / ".cache/integration/qualifications"
                        / label
                        / "result.json"
                    ).read_text(encoding="utf-8")
                )
                self.assertTrue(self.pregate_marker.is_file())
                self.assertEqual(result["pregate_exit"], 0)
                self.assertEqual(result["qualification"], "NATIVE_CASE_ONLY")
                self.assertEqual(
                    result["status"], "NATIVE_CASE_TERMINALITY_OR_IDENTITY_UNPROVEN"
                )
                self.assertNotEqual(code, 0)


if __name__ == "__main__":
    if not sys.platform.startswith("linux"):
        raise RuntimeError("Linux-only private Git control")
    unittest.main(verbosity=2)
