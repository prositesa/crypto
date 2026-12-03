"""UNRUN Linux controller DATA: actual sealed Node receipt/qualifier flow.

Reuse the unchanged P7 harness's real isolated Git/frozen/pre-gate/lock/child
mechanics. Only its Gate child is simulated. No Docker/Node runs, image evidence,
real test counts, product qualification or source acceptance are manufactured.
The sealed parent and canonical workflow remain read-only on every path.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from hashlib import sha256
from pathlib import Path
from typing import Any
from unittest.mock import patch

SEALED_MANIFEST = "f515cf9b817dfdc6a0b354ef357740e089c8859ca5dbe9196298ce7645c97666"
P7_HARNESS = "2c75db088f7e50afb8b4098ca079ab0f0bf86763d0d48e9e0ca4c66c484ff504"
CANONICAL_PARENTS = {
    "run_with_receipt.py": "635ce7ad2ad974bed956a0907785faa24ca7ea89fc74fcbea66f767a41b86530",
    "qualify.py": "2bc349c94e09557e67d52578e017157f73ba6f90d981edc832c419c80cc2863d",
}
CASE = "portal-v2-contracts"
QUALIFICATION = "PORTAL_V2_NODE_CONTRACTS_ONLY"
PROFILE = "deps/profiles/portal-v2-node-amd64.json"
DOCKERFILE = "scripts/linux-portal-node-runner.Dockerfile"
CONTROL = "scripts/linux_portal_node_control.py"
UNKNOWN = {"verdict": "UNKNOWN", "proven": False, "qualification": "UNQUALIFIED"}
PREGATE_CODE = (
    "import sys\n"
    "assert len(sys.argv) == 4 and sys.argv[2] == '--base'\n"
    "print('PREGATE GREEN controller fixture')\n"
)
compile(PREGATE_CODE, "original-controller-pregate", "exec")


def load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("pinned controller source unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def pinned(path: Path, expected: str) -> bytes:
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == expected, str(path)
    return raw


def verify_parent(sealed: Path, original: Path, baseline: Path) -> dict[str, Any]:
    manifest = json.loads(pinned(sealed / "packet.manifest.json", SEALED_MANIFEST))
    assert len(manifest["files"]) == 20
    for relative, row in manifest["files"].items():
        assert not Path(relative).is_absolute() and ".." not in Path(relative).parts
        assert len(pinned(sealed / relative, row["sha256"])) == row["bytes"]
    pinned(original, P7_HARNESS)
    for name, expected in CANONICAL_PARENTS.items():
        pinned(baseline / name, expected)
    return manifest


def tap_data(count: int, failed: int = 0) -> str:
    """Simulated child counts, explicitly not the actual Node corpus outcome."""
    return (
        f"TAP version 13\n1..{count}\n# tests {count}\n# suites 0\n"
        f"# pass {count - failed}\n# fail {failed}\n# cancelled 0\n# skipped 0\n# todo 0\n"
    )


def node_harness(base: Any) -> type:
    class NodeHarness(base.Harness):
        def __init__(self, workflow: Any, root: Path, inputs: Path, sealed: Path) -> None:
            # Original P7 constructor, Git ownership and browser inputs unchanged.
            super().__init__(workflow, root, inputs)
            profile = json.loads((sealed / "source" / PROFILE).read_bytes())
            node_inputs = dict(profile["source_inputs_sha256"])
            for relative in (PROFILE, DOCKERFILE, CONTROL):
                raw = (sealed / "source" / relative).read_bytes()
                target = self.repo / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                node_inputs[relative] = sha256(raw).hexdigest()
                self.git("add", "--", relative)
            for relative, expected in profile["source_inputs_sha256"].items():
                raw = pinned(inputs / relative, expected)
                assert b"\r\n" not in raw, relative
                target = self.repo / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                self.git("add", "--", relative)
            self.git("commit", "-m", "Pinned Node controller public source inputs")
            self.source = self.r.ident(self.repo)
            assert not self.source["status_porcelain"]
            self.helper = self.r._node_control(self.repo)
            body, self.profile, _ = self.helper.profile_at(self.repo)
            self.node_inputs = node_inputs
            self.node_image = {
                "tag": "trader-linux-portal-node-test:0123456789ab",
                "id": "sha256:" + "f" * 64,
                "parent_id": self.profile["parent"]["id"],
                "profile_sha256": sha256(body).hexdigest(),
                "kind": "DEVELOPMENT_NODE_ONLY",
            }
            self.observed_markers: dict[str, tuple[Path, Path]] = {}

        def argv(self, label: str) -> list[str]:
            return [
                str(self.repo),
                label,
                "--node-case",
                CASE,
                "--leg",
                "B",
                "--target",
                "x86",
                "--base",
                self.base,
            ]

        def telemetry(self, selected_red: bool) -> dict[str, Any]:
            steps = {}
            for name, argv in self.helper.commands(self.profile).items():
                failed = int(selected_red and name == "contracts")
                output = (
                    tap_data(95 if name == "untrusted-text" else 1, failed)
                    if name in {"contracts", "untrusted-text"}
                    else "v26.5.1\n"
                    if name == "node-version"
                    else "11.17.0\n"
                    if name == "npm-version"
                    else "controller fixed-step DATA\n"
                )
                step = {
                    "argv": list(argv),
                    "exit": failed,
                    "output_sha256": sha256(output.encode("utf-8")).hexdigest(),
                    "output_bytes": len(output.encode("utf-8")),
                }
                if name in {"contracts", "untrusted-text"}:
                    step["tap"] = self.helper.tap(output, failed)
                steps[name] = step
            return {
                "case": CASE,
                "qualification": "UNQUALIFIED" if selected_red else QUALIFICATION,
                "profile_sha256": self.node_image["profile_sha256"],
                "machine": "x86_64",
                "portal_node": self.node_image,
                "sessions_closed": True,
                "container_removed": True,
                "auto_remove_requested": True,
                "timed_out": False,
                "container_exit": int(selected_red),
                "source_inputs_sha256": self.profile["source_inputs_sha256"],
                "rebuilt": {
                    "exact_bytes": True,
                    "manifest_sha256": self.profile["source_inputs_sha256"][
                        "frontend/portal/dist/assets.manifest.json"
                    ],
                    "catalog_sha256": self.profile["source_inputs_sha256"][
                        "src/trader_dash/portal_bundle.py"
                    ],
                },
                "steps": steps,
            }

        def run(
            self,
            label: str,
            *,
            selected_red: bool = False,
            changes: dict[str, Any] | None = None,
            marker: str | None = None,
            write_summary: bool = True,
        ) -> tuple[int, dict[str, Any]]:
            telemetry = self.telemetry(selected_red)
            telemetry.update(changes or {})
            verdict = "RED" if selected_red else "GREEN"
            original_write = self.r.write_json

            def write(path: Path, value: Any) -> None:
                if path == self.summary(label):
                    # Adapt only the original simulated Gate output DATA. Every
                    # source/receipt/terminal/archive/cleanup function stays real.
                    value = {k: v for k, v in value.items() if k != "portal_browser"}
                    gitdir = self.gitdir(self.frozen(label))
                    marks = list((gitdir / "receipt-runs").iterdir())
                    assert len(marks) == 1
                    self.observed_markers[label] = (gitdir, marks[0])
                original_write(path, value)

            with (
                patch.object(
                    base, "gate_argv", lambda current: self.r.node_case_args(current, CASE)
                ),
                patch.object(self.r, "write_json", write),
            ):
                result = super().run(
                    label,
                    code=int(selected_red),
                    verdict=verdict,
                    changes=telemetry,
                    marker=marker
                    if marker is not None
                    else f"{verdict} {label}: portal-node-contracts {verdict}",
                    write_summary=write_summary,
                )
            if label not in self.observed_markers and self.frozen(label).exists():
                gitdir = self.gitdir(self.frozen(label))
                marks = list((gitdir / "receipt-runs").iterdir())
                assert len(marks) == 1
                self.observed_markers[label] = (gitdir, marks[0])
            return result

    return NodeHarness


def admission_controls(h: Any, base: Any) -> None:
    manual = h.repo.parent / "node-manual-detached"
    h.git("worktree", "add", "--detach", str(manual), h.source["head"])
    before = h.r.ident(manual)
    pre = subprocess.CompletedProcess(
        [sys.executable, "-I", str(h.r.PREGATE), str(manual), "--base", h.base],
        0,
        "PREGATE GREEN controller fixture\n",
        "",
    )
    actual_popen = subprocess.Popen

    def unexpected(command: list[str], *args: Any, **kwargs: Any) -> Any:
        if command[:3] == [sys.executable, "-I", "scripts/linux_gate.py"]:
            raise AssertionError("closed admission refusal launched a Gate child")
        return actual_popen(command, *args, **kwargs)

    variants = {
        "NODE-ADMIT-NO-PRE": {"pre": None},
        "NODE-ADMIT-NO-ID": {"expected": None},
        "NODE-ADMIT-NO-BASE": {"delta": None},
        "NODE-ADMIT-ALIAS": {"node_case": "portal-v2"},
        "NODE-ADMIT-UNMARKED": {"node_case": None},
        "NODE-ADMIT-DIAG": {"diagnostic": True},
        "NODE-ADMIT-BROWSER": {"browser_case": "portal-claude"},
        "NODE-ADMIT-NATIVE": {"native_case": "brain-cli-approved-installed"},
        "NODE-ADMIT-BATCH": {"native_batch": {}},
        "NODE-ADMIT-PARTIAL": {
            "pre": subprocess.CompletedProcess([*pre.args, "--affected-only"], 0, pre.stdout, "")
        },
        "NODE-ADMIT-RED-PRE": {
            "pre": subprocess.CompletedProcess(pre.args, 1, "PREGATE RED controller fixture\n", "")
        },
    }
    with patch.object(subprocess, "Popen", unexpected):
        for label, override in variants.items():
            settings = {"delta": h.base, "pre": pre, "expected": before, "node_case": CASE}
            base.refuses(
                lambda: h.r.run_receipted(
                    manual, label, h.r.node_case_args(label, CASE), **(settings | override)
                ),
                h.r.ReceiptRefusedError,
            )
            assert not (h.receipts / f"{label}.json").exists()
    assert not (h.gitdir(manual) / "locked").exists()
    h.git("worktree", "remove", str(manual))


def assert_retained(h: Any, label: str, result: dict[str, Any]) -> None:
    assert result["node_case_result"] == UNKNOWN
    assert result["qualification"] == "UNQUALIFIED"
    assert result["pytest_leg_accepted"] is result["phase_accepted"] is False
    assert result["worktree_removed"] is False
    assert h.frozen(label).is_dir()
    gitdir, mark = h.observed_markers[label]
    assert mark.name == f"{label}-{os.getpid()}"
    assert json.loads(mark.read_bytes()) == {"owner_pid": os.getpid(), "child_pid": 4242}
    assert (gitdir / "locked").read_text(encoding="utf-8").strip() == f"receipt run {label}"
    child = json.loads((h.receipts / f"{label}.json").read_bytes())
    assert child["node_case_result"] == UNKNOWN
    assert child["state"] == "TERMINAL"
    assert child["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"


def terminal_controls(h: Any) -> None:
    for label, selected_red, expected in (("NODE-GREEN", False, 0), ("NODE-PRODUCT-RED", True, 1)):
        code, result = h.run(label, selected_red=selected_red)
        assert code == expected
        assert result["status"] == ("RED" if selected_red else "GREEN")
        assert result["qualification"] == ("UNQUALIFIED" if selected_red else QUALIFICATION)
        assert result["pytest_leg_accepted"] is result["phase_accepted"] is False
        assert result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
        assert result["worktree_removed"] is True
        assert not h.frozen(label).exists()
        proof = result["node_case_result"]
        assert proof["proven"] is True and proof["portal_node"] == h.node_image
        with zipfile.ZipFile(h.verify_archive(label, result)) as saved:
            raw = saved.read(proof["summary_member"])
            assert sha256(raw).hexdigest() == proof["summary_sha256"]
            summary = json.loads(raw)
            assert summary["label"] == label and summary["head"] == h.source["head"]
            assert summary["steps"]["contracts"]["tap"]["fail"] == expected
            child = json.loads(saved.read(f"receipts/{label}.json"))
            assert child["node_case_result"] == proof
            assert child["command"][1:] == h.r.node_case_args(label, CASE)
            assert child["scope"]["source_inputs_sha256"] == h.node_inputs
            assert child["scope"]["portal_node_expected"] == {
                k: v for k, v in h.node_image.items() if k not in {"tag", "id"}
            }
            assert child["scope"]["node_case"] == CASE
            assert child["scope"]["target"] == "x86"
            assert (
                child["scope"]["pytest_leg_accepted"] is child["scope"]["phase_accepted"] is False
            )
            assert h.r.unchanged(child["before"], child["after"])
            assert child["before"]["head"] == h.source["head"]
            assert child["before"]["tree"] == h.source["tree"]

    unknown = {
        "NODE-CONTAINER-UNKNOWN": {"container_removed": False},
        "NODE-SESSIONS-UNKNOWN": {"sessions_closed": False},
        "NODE-LABEL-CHANGED": {"label": "OTHER"},
        "NODE-HEAD-CHANGED": {"head": h.base},
        "NODE-MACHINE-CHANGED": {"machine": "aarch64"},
        "NODE-SOURCE-CHANGED": {"source_inputs_sha256": {}},
        "NODE-MANIFEST-CHANGED": {
            "rebuilt": {**h.telemetry(False)["rebuilt"], "manifest_sha256": "0" * 64}
        },
        "NODE-CATALOG-CHANGED": {
            "rebuilt": {**h.telemetry(False)["rebuilt"], "catalog_sha256": "0" * 64}
        },
    }
    for key, value in (
        ("profile_sha256", "0" * 64),
        ("parent_id", "sha256:" + "0" * 64),
        ("id", h.node_image["parent_id"]),
        ("kind", "PRODUCTION"),
        ("tag", "foreign-image"),
    ):
        unknown["NODE-IMAGE-" + key.upper()] = {"portal_node": {**h.node_image, key: value}}
    for label, changes in unknown.items():
        code, result = h.run(label, changes=changes)
        assert code == 3
        assert_retained(h, label, result)
    label = "NODE-DOUBLE-MARKER"
    code, result = h.run(
        label,
        marker=f"GREEN {label}: portal-node-contracts GREEN\nGREEN {label}: portal-node-contracts GREEN",
    )
    assert code == 3
    assert_retained(h, label, result)
    label = "NODE-MISSING-SUMMARY"
    code, result = h.run(label, write_summary=False)
    assert code == 3
    assert_retained(h, label, result)


def post_child_controls(h: Any) -> None:
    original_case, original_archive, original_cleanup = h.q.node_case, h.q.archive_logs, h.q.cleanup

    def dirt(frozen: Path, *args: Any, **kwargs: Any) -> Any:
        result = original_case(frozen, *args, **kwargs)
        path = frozen / "frontend/portal/tests/entry.ts"
        path.write_bytes(path.read_bytes() + b"\n// owned post-child fixture change\n")
        return result

    def fail_after(frozen: Path, *args: Any, **kwargs: Any) -> Any:
        original_case(frozen, *args, **kwargs)
        raise OSError("owned post-child fixture failure")

    def changed_summary(*args: Any, **kwargs: Any) -> Any:
        path = h.summary("NODE-ARCHIVE-SUMMARY")
        path.write_bytes(path.read_bytes() + b"\n")
        return original_archive(*args, **kwargs)

    def held(frozen: Path, *args: Any, **kwargs: Any) -> Any:
        h.git("worktree", "lock", "--reason", "independent Node fixture owner", str(frozen))
        return original_cleanup(frozen, *args, **kwargs)

    faults = (
        ("NODE-POST-SOURCE", "node_case", dirt, "IDENTITY_UNPROVEN", ""),
        ("NODE-POST-ERROR", "node_case", fail_after, "ERROR", ""),
        (
            "NODE-ARCHIVE-SUMMARY",
            "archive_logs",
            changed_summary,
            "NODE_CASE_PRESERVATION_UNPROVEN",
            "Node summary changed",
        ),
        (
            "NODE-CLEANUP-LOCK",
            "cleanup",
            held,
            "NODE_CASE_PRESERVATION_UNPROVEN",
            "worktree lock/run markers exist",
        ),
    )
    for label, seam, fault, status, detail in faults:
        with patch.object(h.q, seam, fault):
            code, result = h.run(label)
        assert code == 3 and result["status"] == status
        assert result["node_case_result"] == UNKNOWN
        assert result["qualification"] == "UNQUALIFIED"
        assert result["node_child_result"]["proven"] is True
        assert result["node_child_result"]["verdict"] == "GREEN"
        assert result["worktree_removed"] is False and h.frozen(label).is_dir()
        assert detail in result.get("preservation_error", "")
        child = json.loads((h.receipts / f"{label}.json").read_bytes())
        assert child["node_case_result"] == result["node_child_result"]
    assert "owned post-child fixture failure" in h.result("NODE-POST-ERROR")["error"]
    assert not h.archive("NODE-ARCHIVE-SUMMARY").exists()
    lock = h.gitdir(h.frozen("NODE-CLEANUP-LOCK")) / "locked"
    assert lock.read_text(encoding="utf-8").strip() == "independent Node fixture owner"
    h.verify_archive("NODE-CLEANUP-LOCK", h.result("NODE-CLEANUP-LOCK"))

    original_write = zipfile.ZipFile.write
    label = "NODE-ARCHIVE-SOURCE-BYTES"

    def mutate_after_copy(
        archive: Any, filename: Any, arcname: Any = None, *args: Any, **kwargs: Any
    ) -> Any:
        result = original_write(archive, filename, arcname, *args, **kwargs)
        if arcname == "linux-gate/run-0001/summary.json":
            path = h.summary(label)
            path.write_bytes(path.read_bytes() + b"\n")
        return result

    with patch.object(zipfile.ZipFile, "write", mutate_after_copy):
        code, result = h.run(label)
    assert code == 3 and result["status"] == "NODE_CASE_PRESERVATION_UNPROVEN"
    assert "archive/source byte verification failed" in result["preservation_error"]
    assert result["worktree_removed"] is False
    assert result["node_case_result"] == UNKNOWN
    assert result["node_child_result"]["proven"] is True


def run_controls(sealed: Path, inputs: Path, original: Path, baseline: Path) -> None:
    if sys.platform != "linux":
        raise RuntimeError("owner-admitted Linux controller execution only")
    verify_parent(sealed, original, baseline)
    workflow = load(sealed / "workflow/qualify.py", "p17_sealed_node_flow_qualify")
    base = load(original, "p17_unchanged_p7_browser_harness")
    parser = load(
        sealed / "controllers/node_workflow_controls.py", "p17_sealed_node_parser_controls"
    )
    parser.run_controls(sealed / "workflow", baseline)
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    with tempfile.TemporaryDirectory(prefix="p17-node-controller-data-") as directory:
        root = Path(directory)
        pregate = root / "controller_pregate.py"
        pregate.write_text(PREGATE_CODE, encoding="utf-8")
        for kind in ("original-browser", "node"):
            area = root / kind
            area.mkdir()
            with (
                patch.object(workflow, "CANON", area / "repository"),
                patch.object(workflow.receipt, "CANON", area / "repository"),
                patch.object(workflow.receipt, "PREGATE", pregate),
                patch.object(workflow.receipt, "ENV", env),
            ):
                if kind == "original-browser":
                    h = base.Harness(workflow, area, inputs)
                    base.cli_and_receipt_controls(h)
                    base.terminal_controls(h)
                    base.collision_controls(h)
                    base.post_child_fault_controls(h)
                else:
                    h = node_harness(base)(workflow, area, inputs, sealed)
                    admission_controls(h, base)
                    terminal_controls(h)
                    post_child_controls(h)
        # Re-read the sealed member census after controller cleanup/fault paths.
        verify_parent(sealed, original, baseline)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(
            "Linux controller DATA only: SEALED INPUTS ORIGINAL_P7_HARNESS CANONICAL_PARENT"
        )
    run_controls(*(Path(value).resolve(strict=True) for value in sys.argv[1:]))
