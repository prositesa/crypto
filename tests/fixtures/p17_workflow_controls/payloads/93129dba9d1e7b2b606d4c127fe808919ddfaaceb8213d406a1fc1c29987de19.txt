"""UNRUN Linux owner controls for one current-parent browser/Node offer.

Only original P7 simulated Gate children supply telemetry DATA. The fresh
receiver owns actual frozen identity, receipts, archive and cleanup. Nothing
executes Node, Docker, providers or P6 calibration, and no qualification is given.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path
from typing import Any
from unittest.mock import patch

PARENTS = {
    "qualify.py": "a7fcbe9a3f69430dad5aca7ece578c1e9bcf010ce4d4a4bcaded2fdf49fab889",
    "run_with_receipt.py": "d90d74c0d925d719ccc9dbe1dae44cc0a9d714d6c376a2fe9ac974d60ed5a8d8",
}
P7_SHA256 = "2c75db088f7e50afb8b4098ca079ab0f0bf86763d0d48e9e0ca4c66c484ff504"
P6_DIAGNOSTICS = (
    "p6-native-capabilities",
    "p6-native-engine-prerequisite",
    "p6-native-image-build",
    "p6-native-activation-calibration",
)


def namespace_controls(q: Any, baseline: Any) -> None:
    assert q.receipt.NATIVE_CASE_TARGETS == baseline.receipt.NATIVE_CASE_TARGETS
    assert q.receipt.NATIVE_CASE_QUALIFICATIONS == baseline.receipt.NATIVE_CASE_QUALIFICATIONS
    common = ["/original/owned/controller/source", "DEFAULT", "--leg", "B"]
    for rest in ([], ["--browser-case", "portal-claude"]):
        assert vars(q.options([*common, *rest])) == vars(baseline.options([*common, *rest]))
    for case in baseline.receipt.NATIVE_CASE_QUALIFICATIONS:
        argv = [
            *common,
            "--target",
            baseline.receipt.native_case_target(case),
            "--native-case",
            case,
        ]
        if case in P6_DIAGNOSTICS:
            argv += ["--diagnostic", "--router-reason", "controller DATA, no native execution"]
        assert vars(q.options(argv)) == vars(baseline.options(argv))


def mixed_mode_controls(h: Any, base: Any) -> None:
    q, r = h.q, h.r
    for case in P6_DIAGNOSTICS:
        native = [
            str(h.repo),
            "P6-MIX",
            "--leg",
            "B",
            "--target",
            "test",
            "--native-case",
            case,
            "--diagnostic",
            "--router-reason",
            "controller DATA",
        ]
        for selection in (["--node-case", r.NODE_CASE], ["--browser-case", "portal-v2"]):
            base.refuses(lambda: q.options([*native, *selection]), SystemExit)
    base.refuses(
        lambda: q.options([*h.argv("NODE-BROWSER-MIX"), "--browser-case", "portal-v2"]), SystemExit
    )
    # Reuse the qualified P10 dependency DATA. Neither closed mode may hide the
    # other: reject both parser and direct receipt requests before path/Git I/O.
    label = "MIX-NODE-DEPENDENCY"
    image = "sha256:" + "a" * 64
    cutoff = "2026-11-09T00:00:00Z"
    dependency_argv = [
        str(h.repo), label, "--leg", "B", "--target", "x86",
        "--dependency-resolve", "--resolver-image", image,
        "--resolver-cutoff", cutoff, "--node-case", r.NODE_CASE,
    ]
    dependency_command = r.dependency_build_args(label, "x86", image, cutoff)

    def unexpected_io(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("mixed Node/dependency request reached path/Git/child I/O")

    with (
        patch.object(Path, "resolve", unexpected_io),
        patch.object(r, "ident", unexpected_io),
        patch.object(subprocess, "Popen", unexpected_io),
    ):
        base.refuses(lambda: q.options(dependency_argv), SystemExit)
        base.refuses(
            lambda: r.run_receipted(
                h.repo, label, dependency_command, expected=h.source,
                dependency_build=True, node_case=r.NODE_CASE,
            ),
            r.ReceiptRefusedError,
            "CASE_CONFLICT",
        )
    assert not (h.receipts / f"{label}.json").exists()
    manual = h.repo.parent / "actual-mixed-mode-source"
    h.git("worktree", "add", "--detach", str(manual), h.source["head"])
    before = r.ident(manual)
    pre = subprocess.CompletedProcess(
        [sys.executable, "-I", str(r.PREGATE), str(manual), "--base", h.base],
        0,
        "PREGATE GREEN controller fixture\n",
        "",
    )
    cases = []
    for case in (*P6_DIAGNOSTICS, "grok-private-tree-1.0.52"):
        for selected in ({"node_case": r.NODE_CASE}, {"browser_case": "portal-v2"}):
            cases.append(
                (
                    "MIX-" + str(len(cases)),
                    r.native_case_args("MIX-" + str(len(cases)), case),
                    {"native_case": case, "diagnostic": case in P6_DIAGNOSTICS, **selected},
                )
            )
    label = "MIX-NODE-BROWSER"
    cases.append(
        (
            label,
            r.node_case_args(label, r.NODE_CASE),
            {"node_case": r.NODE_CASE, "browser_case": "portal-v2"},
        )
    )
    actual_popen = subprocess.Popen

    def unexpected(command: list[str], *args: Any, **kwargs: Any) -> Any:
        if command[:3] == [sys.executable, "-I", "scripts/linux_gate.py"]:
            raise AssertionError("mixed closed modes launched a Gate child")
        return actual_popen(command, *args, **kwargs)

    with patch.object(subprocess, "Popen", unexpected):
        for label, argv, selected in cases:
            base.refuses(
                lambda: r.run_receipted(
                    manual, label, argv, delta=h.base, pre=pre, expected=before, **selected
                ),
                r.ReceiptRefusedError,
                "CASE_CONFLICT",
            )
            assert not (h.receipts / f"{label}.json").exists()
    assert not (h.gitdir(manual) / "locked").exists()
    h.git("worktree", "remove", str(manual))


def run_controls(offer: Path, original: Path) -> None:
    if sys.platform != "linux":
        raise RuntimeError("P6-admitted Linux controller execution only")
    proposal = json.loads((offer / "proposal.json").read_bytes())
    import importlib.util  # noqa: PLC0415 -- Fixed local controller loader only.

    def load(path: Path, name: str) -> Any:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError("composed owner controller source unavailable")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    assert sha256(original.read_bytes()).hexdigest() == P7_SHA256
    for name, expected in PARENTS.items():
        assert sha256((offer / "parent" / name).read_bytes()).hexdigest() == expected
        candidate = proposal["source_pins"]["_wf/claude-85437152/" + name]
        assert candidate["before_sha256"] == expected
        assert (
            sha256((offer / "workflow" / name).read_bytes()).hexdigest()
            == candidate["candidate_text_sha256"]
        )
    browser = load(offer / "controllers/browser_flow_controls.py", "p17_fresh_browser_controls")
    # Includes the unchanged original P7 matrix, then full fresh portal-v2 matrix.
    browser.run_controls(
        offer / "inputs", offer / "workflow", offer / "parent", original, offer / "proposal.json"
    )
    node = load(offer / "controllers/node_flow_controls.py", "p17_fixed_node_lifecycle_controls")
    q = load(offer / "workflow/qualify.py", "p17_fresh_composed_qualify")
    baseline = load(offer / "parent/qualify.py", "p17_actual_live_parent_qualify")
    namespace_controls(q, baseline)
    base = load(original, "p17_original_p7_mechanics_for_node")
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    with tempfile.TemporaryDirectory(prefix="p17-composed-controller-data-") as directory:
        root = Path(directory)
        pregate = root / "controller_pregate.py"
        compile(node.PREGATE_CODE, "original-controller-pregate", "exec")
        pregate.write_text(node.PREGATE_CODE, encoding="utf-8")
        with (
            patch.object(q, "CANON", root / "repository"),
            patch.object(q.receipt, "CANON", root / "repository"),
            patch.object(q.receipt, "PREGATE", pregate),
            patch.object(q.receipt, "ENV", env),
        ):
            h = node.node_harness(base)(q, root, offer / "inputs", offer)
            mixed_mode_controls(h, base)
            node.admission_controls(h, base)
            node.terminal_controls(h)
            node.post_child_controls(h)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Linux controller DATA only: COMPOSED_OFFER ORIGINAL_P7_HARNESS")
    run_controls(*(Path(value).resolve(strict=True) for value in sys.argv[1:]))
