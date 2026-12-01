# ruff: noqa: INP001, S603, S607, T201, PT009, PT027 -- Standalone stdlib controls; only private Git and the local gate stub execute.
"""Linux-only stdlib controls of copied candidate workflow policy.

Imports only candidate files beside this script. A private Git worktree plus a
small gate stub exercises the real receipt boundary; it never contacts a router
or executes a product/native case. Temporary stub receipts are removed on exit.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType


def load_candidate() -> ModuleType:
    path = Path(__file__).resolve().with_name("qualify.py")
    spec = importlib.util.spec_from_file_location("p8_candidate_qualify", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("candidate module unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if Path(module.receipt.__file__).resolve() != path.with_name("run_with_receipt.py"):
        raise RuntimeError("candidate imported a non-candidate receipt module")
    return module


class NativePolicyControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.q = load_candidate()
        cls.r = cls.q.receipt
        cls.private = tempfile.TemporaryDirectory(prefix="p8-native-policy-control-")
        cls.root = Path(cls.private.name)
        cls.repo = cls.root / "repo"
        cls.frozen = cls.root / "frozen"
        cls.repo.mkdir()
        scripts = cls.repo / "scripts"
        scripts.mkdir()
        stub = (
            "import sys\n"
            "label = sys.argv[sys.argv.index('--label') + 1]\n"
            "case = sys.argv[sys.argv.index('--root-control') + 1]\n"
            "print(f'GREEN {label}: {case} component only; candidate policy stub')\n"
        )
        compile(stub, "scripts/linux_gate.py", "exec")
        (scripts / "linux_gate.py").write_text(stub, encoding="utf-8")
        (cls.repo / ".gitignore").write_text(".cache/\n", encoding="utf-8")
        cls.git("init", str(cls.repo), cwd=cls.root)
        cls.git("config", "user.name", "P8 local workflow controls")
        cls.git("config", "user.email", "p8-local-control@invalid.example")
        cls.git("add", ".gitignore", "scripts/linux_gate.py")
        cls.git("commit", "-m", "Private candidate policy subject")
        cls.head = cls.git("rev-parse", "HEAD").stdout.strip()
        cls.git("worktree", "add", "--detach", str(cls.frozen), cls.head)
        cls.r.CANON = cls.repo
        cls.q.CANON = cls.repo
        cls.before = cls.r.ident(cls.frozen)
        cls.serial = 0

    @classmethod
    def tearDownClass(cls) -> None:
        cls.private.cleanup()

    @classmethod
    def git(cls, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-C", str(cwd or cls.repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )

    def label(self) -> str:
        type(self).serial += 1
        return f"P8-NATIVE-POLICY-{self.serial:03}"

    def options(
        self, case: str = "ollama-model-store", target: str = "test3", *extra: str
    ) -> argparse.Namespace:
        return self.q.options(
            [
                str(self.frozen),
                self.label(),
                "--leg",
                "B",
                "--target",
                target,
                "--native-case",
                case,
                *extra,
            ]
        )

    def refused_options(self, values: list[str]) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
            self.q.options(values)
        self.assertEqual(stopped.exception.code, 2)

    def context(self) -> tuple[str, list[str], dict[str, Any]]:
        label = self.label()
        return (
            label,
            self.r.native_case_args(label, "ollama-model-store"),
            {
                "delta": self.head,
                "pre": subprocess.CompletedProcess(
                    [], 0, "PREGATE GREEN private full context\n", ""
                ),
                "expected": dict(self.before),
                "native_case": "ollama-model-store",
            },
        )

    def test_case_target_map_keeps_every_p7_target(self) -> None:
        self.assertEqual(self.r.NATIVE_CASE_TARGET, "test2")
        self.assertEqual(
            self.r.NATIVE_CASE_TARGETS,
            {
                "brain-cli-approved-installed": "test2",
                "brain-b6-composed": "test2",
                "brain-b6-signin-ttl": "test2",
                "ollama-model-store": "test3",
            },
        )
        self.assertEqual(
            self.r.NATIVE_CASE_QUALIFICATIONS["ollama-model-store"],
            "NATIVE_OLLAMA_MODEL_STORE_COMPONENT_ONLY",
        )
        for case, target in self.r.NATIVE_CASE_TARGETS.items():
            args = self.options(case, target)
            self.assertEqual((args.leg, args.target, args.selectors), ("B", target, []))
            command = self.r.native_case_args(args.label, case)
            self.assertEqual(
                command,
                [
                    "router-pytest",
                    "--leg",
                    "B",
                    "--label",
                    args.label,
                    "--target",
                    target,
                    "--root-control",
                    case,
                ],
            )
            for wrong in {"x86", "test", "test2", "test3"} - {target}:
                self.refused_options(
                    [
                        str(self.frozen),
                        self.label(),
                        "--leg",
                        "B",
                        "--target",
                        wrong,
                        "--native-case",
                        case,
                    ]
                )
        with self.assertRaises(self.r.ReceiptRefusedError):
            self.r.native_case_args(self.label(), "unlisted-native-case")

    def test_no_alternate_leg_selectors_or_extra_modes(self) -> None:
        base = [
            str(self.frozen),
            self.label(),
            "--leg",
            "B",
            "--target",
            "test3",
            "--native-case",
            "ollama-model-store",
        ]
        bad_extras = [
            ["--"],
            ["--", "tests/unit/test_any.py::node"],
            ["--", "-k", "node"],
            ["--diagnostic"],
            ["--router-reason", "reason"],
            ["--show-passing-output"],
            ["--native-batch", "manifest.json"],
            ["--join-native-batch"],
            ["--final-delta", "delta.json"],
            ["--join-final-delta", "delta.json"],
            ["--focused-proof", "P7-ONLY"],
            ["--extra-args", "anything"],
        ]
        for extra in bad_extras:
            self.refused_options([*base, *extra])
        wrong_leg = list(base)
        wrong_leg[wrong_leg.index("--leg") + 1] = "A"
        self.refused_options(wrong_leg)

    def test_existing_install_focused_proof_option_is_preserved(self) -> None:
        args = self.options("brain-cli-approved-installed", "test2", "--focused-proof", "X86-B")
        self.assertEqual(args.focused_proof, ["X86-B"])
        self.assertTrue(callable(self.q.install_focused_proof))
        with self.assertRaises(self.r.ReceiptRefusedError):
            self.q.install_focused_proof(
                self.frozen,
                self.before,
                subprocess.CompletedProcess([], 0, "PREGATE-AFFECTED []\nPREGATE-LEG-A []\n", ""),
                [],
            )

    def test_receipt_accepts_only_closed_command_and_real_clean_identity(self) -> None:
        for case in self.r.NATIVE_CASE_TARGETS:
            label = self.label()
            command = self.r.native_case_args(label, case)
            code, record = self.r.run_receipted(
                self.frozen,
                label,
                command,
                delta=self.head,
                pre=subprocess.CompletedProcess([], 0, "PREGATE GREEN private full context\n", ""),
                expected=self.before,
                native_case=case,
            )
            self.assertEqual(code, 0)
            self.assertEqual(record["scope"]["target"], self.r.NATIVE_CASE_TARGETS[case])
            self.assertFalse(record["scope"]["pytest_leg_accepted"])
            self.assertFalse(record["scope"]["phase_accepted"])
            self.assertEqual(record["identity"], "PROVEN_CLEAN_AND_UNCHANGED")
            self.assertTrue(self.r.unchanged(record["before"], record["after"]))
        gitdir = Path(self.git("rev-parse", "--absolute-git-dir", cwd=self.frozen).stdout.strip())
        self.assertFalse((gitdir / "locked").exists())
        self.assertFalse(any((gitdir / "receipt-runs").iterdir()))

    def test_receipt_rejects_target_leg_nodes_extraargs_and_missing_context(self) -> None:
        for option, value in (("--target", "test2"), ("--leg", "A")):
            label, command, context = self.context()
            command[command.index(option) + 1] = value
            with self.assertRaises(self.r.ReceiptRefusedError):
                self.r.run_receipted(self.frozen, label, command, **context)
        for suffix in (["--"], ["--", "tests/unit/test_any.py::node"], ["--extra-args", "x"]):
            label, command, context = self.context()
            with self.assertRaises(self.r.ReceiptRefusedError):
                self.r.run_receipted(self.frozen, label, [*command, *suffix], **context)
        for name, value in (
            ("pre", None),
            ("expected", None),
            ("diagnostic", True),
            ("native_batch", {}),
            ("batch_part", 0),
            ("final_delta", {}),
        ):
            label, command, context = self.context()
            context[name] = value
            with self.assertRaises(self.r.ReceiptRefusedError):
                self.r.run_receipted(self.frozen, label, command, **context)

    def test_receipt_requires_full_green_pregate_and_source_identity(self) -> None:
        for pre in (
            subprocess.CompletedProcess([], 1, "PREGATE RED private\n", ""),
            subprocess.CompletedProcess([], 0, "PREGATE-AFFECTED []\n", ""),
        ):
            label, command, context = self.context()
            context["pre"] = pre
            with self.assertRaises(self.r.ReceiptRefusedError):
                self.r.run_receipted(self.frozen, label, command, **context)
        label, command, context = self.context()
        context["expected"] = {**self.before, "head": "0" * 40}
        with self.assertRaises(self.r.ReceiptRefusedError):
            self.r.run_receipted(self.frozen, label, command, **context)
        dirty = self.frozen / "uncommitted-public-control.txt"
        dirty.write_text("owned synthetic control", encoding="utf-8")
        try:
            label, command, context = self.context()
            with self.assertRaises(self.r.ReceiptRefusedError):
                self.r.run_receipted(self.frozen, label, command, **context)
        finally:
            dirty.unlink()

    def terminal_fixture(
        self, case: str = "ollama-model-store"
    ) -> tuple[Path, argparse.Namespace, dict[str, Any], dict[str, Any]]:
        label = self.label()
        target = self.r.NATIVE_CASE_TARGETS[case]
        number = "5" if target == "test3" else "4"
        run_dir = self.root / label
        run_dir.mkdir()
        args = argparse.Namespace(label=label, native_case=case, target=target, leg="B")
        run = {
            "state": "TERMINAL",
            "identity": "PROVEN_CLEAN_AND_UNCHANGED",
            "exit": 0,
            "before": self.before,
            "after": dict(self.before),
            "result_lines": [f"GREEN {label}: {case} component only; synthetic terminal control"],
        }
        summary = {
            "target": {
                "name": target,
                "hostname": f"trader-{target}",
                "host": f"root@172.31.0.{number}",
            },
            "pytest_leg_accepted": False,
            "phase_accepted": False,
            "native_case": case,
            "head": self.before["head"],
            "verdict": "GREEN",
            "complete": True,
            "qualification": self.r.NATIVE_CASE_QUALIFICATIONS[case],
            "namespace_removed": True,
            "steps": {"snapshot-after": {"exit": 0}},
            "root_control": {"case": case},
        }
        if case != "ollama-model-store":
            summary.update(
                namespace_removed=True,
                pack={
                    "role_inputs": {
                        "head": self.before["head"],
                        "current_producer": {"tree": self.before["tree"]},
                    }
                },
            )
            summary["root_control"].update(
                source_head=self.before["head"], source_before_after_held=True
            )
        return run_dir, args, run, summary

    def terminal(
        self,
        run_dir: Path,
        args: argparse.Namespace,
        run: dict[str, Any],
        summary: dict[str, Any],
    ) -> tuple[str, bool, str | None]:
        (run_dir / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        return self.q.native_case_terminal(run_dir, args, run)

    def test_terminal_model_store_green_and_red_require_real_lifecycle(self) -> None:
        run_dir, args, run, summary = self.terminal_fixture()
        status, cleanup, digest = self.terminal(run_dir, args, run, summary)
        self.assertEqual((status, cleanup), ("NATIVE_CASE_GREEN", True))
        self.assertEqual(len(digest), 64)
        run["exit"] = 1
        run["result_lines"] = [f"RED {args.label}: ollama-model-store component only; synthetic"]
        summary.update(verdict="RED", qualification="UNQUALIFIED")
        self.assertEqual(self.terminal(run_dir, args, run, summary)[:2], ("NATIVE_CASE_RED", True))

    def test_terminal_rejects_wrong_target_source_cleanup_or_claim(self) -> None:
        run_dir, args, run, summary = self.terminal_fixture()
        bad = []
        for field, value in (
            ("native_case", "other"),
            ("head", "0" * 40),
            ("complete", False),
            ("namespace_removed", False),
            ("pytest_leg_accepted", True),
            ("phase_accepted", True),
            ("qualification", "PHASE_GREEN"),
        ):
            item = copy.deepcopy(summary)
            item[field] = value
            bad.append(item)
        for target in (
            {"name": "test2", "hostname": "trader-test2", "host": "root@172.31.0.4"},
            {"name": "test3", "hostname": "trader-test3", "host": "root@172.31.0.2"},
        ):
            item = copy.deepcopy(summary)
            item["target"] = target
            bad.append(item)
        item = copy.deepcopy(summary)
        item.pop("namespace_removed")
        item["router"] = {"removed": True}
        bad.append(item)
        item = copy.deepcopy(summary)
        item["steps"] = {}
        bad.append(item)
        item = copy.deepcopy(summary)
        item["steps"]["snapshot-after"]["exit"] = 1
        bad.append(item)
        item = copy.deepcopy(summary)
        item["steps"]["snapshot-after"]["exit"] = False
        bad.append(item)
        for item in bad:
            self.assertEqual(
                self.terminal(run_dir, args, run, item)[:2],
                ("NATIVE_CASE_TERMINALITY_OR_IDENTITY_UNPROVEN", False),
            )
        changed_run = copy.deepcopy(run)
        changed_run["after"]["head"] = "0" * 40
        self.assertEqual(
            self.terminal(run_dir, args, changed_run, summary)[:2],
            ("NATIVE_CASE_TERMINALITY_OR_IDENTITY_UNPROVEN", False),
        )

    def test_p7_terminal_role_input_contract_is_unchanged(self) -> None:
        for case in self.r.NATIVE_CASE_TARGETS:
            if case == "ollama-model-store":
                continue
            run_dir, args, run, summary = self.terminal_fixture(case)
            self.assertEqual(
                self.terminal(run_dir, args, run, summary)[:2], ("NATIVE_CASE_GREEN", True)
            )
            summary["pack"]["role_inputs"]["current_producer"]["tree"] = "0" * 40
            self.assertEqual(
                self.terminal(run_dir, args, run, summary)[:2],
                ("NATIVE_CASE_TERMINALITY_OR_IDENTITY_UNPROVEN", False),
            )


def main() -> int:
    if not sys.platform.startswith("linux"):
        raise RuntimeError("controls run only on Linux through the official workflow")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(NativePolicyControls)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(
        json.dumps(
            {
                "controls": result.testsRun,
                "failures": len(result.failures),
                "errors": len(result.errors),
                "candidate_only": True,
                "router_contacted": False,
                "product_or_native_case_executed": False,
            }
        )
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
