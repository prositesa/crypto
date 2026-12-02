"""UNRUN Linux workflow controls; simulated Gate children never qualify product/Node/browser."""

from __future__ import annotations

import contextlib
import importlib.util
import json
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

INPUT_RECORD_SHA256 = "fc5bfc5f4d6081be4a5f9c654004cbf94fffe2de0dc32fe6186e68ac50eac2a3"
SOURCE_HEAD = "5bb02bfdf17103d378fdc90192eb68faa19f4431"
MANIFEST_SHA256 = "58f64a09cddf373ea07f27b2d15427f47364f396a9229861ac48b989543b3548"
CASE = "portal-v2"
NODE = "tests/browser/portal_v2.py::test_real_chromium_portal_v2"
SCOPE = "PORTAL_V2_BROWSER_ONLY"


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("pinned workflow module unavailable")
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def run_controls(
    inputs: Path, candidate: Path, parent: Path, original: Path, metadata: Path
) -> None:
    if sys.platform != "linux":
        raise RuntimeError("Linux owner-controlled workflow checks only")
    proposal = json.loads(metadata.read_bytes())
    record_path = metadata.with_name("immutable-inputs.json")
    assert sha256(record_path.read_bytes()).hexdigest() == INPUT_RECORD_SHA256
    pins = json.loads(record_path.read_bytes())
    assert (pins["head"], pins["manifest_sha256"]) == (SOURCE_HEAD, MANIFEST_SHA256)
    for directory, key in ((parent, "before_sha256"), (candidate, "candidate_text_sha256")):
        for name in ("qualify.py", "run_with_receipt.py"):
            expected = proposal["source_pins"]["_wf/claude-85437152/" + name][key]
            assert sha256((directory / name).read_bytes()).hexdigest() == expected
    assert sha256(original.read_bytes()).hexdigest() == proposal["parent_controller"]["sha256"]
    for relative, expected in pins["source_inputs_sha256"].items():
        assert not Path(relative).is_absolute() and ".." not in Path(relative).parts
        assert sha256((inputs / relative).read_bytes()).hexdigest() == expected
    workflow = load(candidate / "qualify.py", "p17_candidate_qualify")
    baseline = load(parent / "qualify.py", "p17_parent_qualify")
    base = load(original, "p17_original_browser_harness")
    assert tuple(workflow.receipt.BROWSER_CASES) == ("portal-claude", CASE)
    assert workflow.receipt.browser_case_spec(CASE) == (NODE, SCOPE)
    assert workflow.receipt.browser_case_args("INPUT", CASE) == [
        "pytest",
        "--leg",
        "B",
        "--label",
        "INPUT",
        "--",
        NODE,
    ]

    original_cli = base.cli_and_receipt_controls
    original_terminal = base.terminal_controls
    original_harness = base.Harness
    old_case, old_node, old_scope = base.CASE, base.NODE, base.SCOPE

    def old_cli(h):
        original_cli(h)
        # Original/default public input bytes, argv and scope remain identical.
        with patch.object(baseline.receipt, "ENV", h.r.ENV):
            assert baseline.receipt.browser_case_args("OLD", old_case) == h.r.browser_case_args(
                "OLD", old_case
            )
            assert baseline.receipt.browser_case_source(h.repo) == h.r.browser_case_source(h.repo)
        assert vars(baseline.options(h.argv("OLD"))) == vars(h.q.options(h.argv("OLD")))
        assert h.r.BROWSER_CASE == old_case and h.r.BROWSER_NODE == old_node
        assert h.r.BROWSER_QUALIFICATION == old_scope
        observations = [
            ("GREEN", ["GREEN OLD: pytest-B"], {"exit": 0, "report": base.report()}),
            (
                "RED",
                ["RED OLD: pytest-B: 1 finding(s)"],
                {
                    "exit": 1,
                    "report": base.report(
                        1,
                        counts={"failed": 1},
                        failures=[base.failure(old_node, "failed", "E AssertionError")],
                    ),
                },
            ),
            (
                "INFRA",
                ["RED OLD: infrastructure startup"],
                {
                    "exit": 1,
                    "report": base.report(
                        1,
                        counts={"failed": 1},
                        failures=[
                            base.failure(
                                old_node,
                                "failed",
                                "BrowserInfrastructureError: PORTAL_BROWSER_INFRA",
                            )
                        ],
                    ),
                },
            ),
        ]
        for verdict, lines, step in observations:
            assert baseline.receipt._browser_report_matches(
                verdict, "OLD", lines, step
            ) == h.r._browser_report_matches(verdict, "OLD", lines, step)

    # Run the complete original P7 matrix first, without changing its constants/bodies.
    with (
        patch.object(base, "load_workflow", lambda: workflow),
        patch.object(base, "cli_and_receipt_controls", old_cli),
        patch.object(sys, "argv", [str(original), str(inputs)]),
    ):
        base.main()

    class V2Harness(original_harness):
        def __init__(self, workflow, root, source_inputs):
            super().__init__(workflow, root, source_inputs)
            copied = []
            for relative in sorted(set(pins["browser_input_paths"]) | set(pins["old_input_paths"])):
                body = (source_inputs / relative).read_bytes()
                assert sha256(body).hexdigest() == pins["source_inputs_sha256"][relative]
                destination = self.repo / relative
                if destination.exists():
                    assert destination.read_bytes() == body
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(body)
                copied.append(relative)
            self.git("add", "--", *copied)
            self.git("commit", "-m", "Exact committed P17 public input DATA")
            self.source = self.r.ident(self.repo)
            assert self.source["status_porcelain"] == []
            self.input_hashes = {
                p: pins["source_inputs_sha256"][p] for p in pins["browser_input_paths"]
            }

        def run(self, label, *, changes=None, **kwargs):
            selected = {"portal_browser_case": CASE, "portal_browser_node": NODE, **(changes or {})}
            return super().run(label, changes=selected, **kwargs)

    @contextlib.contextmanager
    def changed(path: Path, body: bytes):
        original_body = path.read_bytes()
        try:
            path.write_bytes(body)
            yield
        finally:
            path.write_bytes(original_body)

    def v2_cli(h):
        original_cli(h)
        r, q = h.r, h.q
        public = r.browser_case_source(h.repo, CASE)
        assert public["source_inputs_sha256"] == h.input_hashes
        default = r.browser_case_source(h.repo)
        assert default["source_inputs_sha256"] == {
            p: pins["source_inputs_sha256"][p] for p in pins["old_input_paths"]
        }
        aliases = [
            NODE,
            "tests/browser/portal_v2.py",
            "./tests/browser/portal_v2.py",
            "tests/./browser/portal_v2.py::test_real_chromium_portal_v2",
            "tests\\browser\\portal_v2.py::test_real_chromium_portal_v2",
            "/owned/source/tests/browser/portal_v2.py::test_real_chromium_portal_v2",
        ]
        ordinary = [str(h.repo), "MANUAL", "--leg", "B"]
        for alias in aliases:
            assert r.browser_selector(alias)
            base.refuses(lambda alias=alias: q.options([*ordinary, "--", alias]), SystemExit)
            base.refuses(
                lambda alias=alias: q.options([*h.argv("ALIASED"), "--", alias]), SystemExit
            )
        assert not r.browser_selector("tests/browser/portal_v2.py.other")
        base.refuses(
            lambda: r.browser_case_args("UNKNOWN", "portal-v2-contracts"), r.ReceiptRefusedError
        )

        detached = h.repo.parent / "p17-input-controls"
        h.git("worktree", "add", "--detach", str(detached), h.source["head"])
        before = r.ident(detached)
        pre = subprocess.CompletedProcess(
            [sys.executable, "-I", str(r.PREGATE), str(detached), "--base", h.base],
            0,
            "PREGATE GREEN controller fixture\n",
            "",
        )

        def direct(label, command, case=CASE):
            return r.run_receipted(
                detached, label, command, delta=h.base, pre=pre, expected=before, browser_case=case
            )

        launches = h.launches
        for index, alias in enumerate(aliases):
            label = "P17-ALIAS-" + str(index)
            args = ["pytest", "--leg", "B", "--label", label, "--", alias]
            if alias != NODE:
                base.refuses(
                    lambda label=label, args=args: direct(label, args),
                    r.ReceiptRefusedError,
                    "full pre-gate",
                )
            base.refuses(
                lambda label=label, args=args: direct(label + "-RAW", args, None),
                r.ReceiptRefusedError,
                "explicit browser case",
            )
        cases = [
            ("P17-A", ["pytest", "--leg", "A", "--label", "P17-A", "--", NODE]),
            (
                "P17-NATIVE",
                [
                    "router-pytest",
                    "--leg",
                    "B",
                    "--target",
                    "test7",
                    "--label",
                    "P17-NATIVE",
                    "--",
                    NODE,
                ],
            ),
            ("P17-MIXED", ["pytest", "--leg", "B", "--label", "P17-MIXED", "--", NODE, old_node]),
        ]
        for label, args in cases:
            base.refuses(
                lambda label=label, args=args: direct(label, args),
                r.ReceiptRefusedError,
                "full pre-gate",
            )

        source = detached / "frontend/portal/src/learning.ts"
        with changed(source, source.read_bytes() + b"\n// controlled stale source\n"):
            base.refuses(lambda: r.browser_case_source(detached, CASE), r.ReceiptRefusedError)
            base.refuses(
                lambda: direct("P17-DIRTY", r.browser_case_args("P17-DIRTY", CASE)),
                r.ReceiptRefusedError,
                "DIRTY",
            )
        manifest = detached / "frontend/portal/dist/assets.manifest.json"
        with changed(manifest, b"{}\n"):
            base.refuses(lambda: r.browser_case_source(detached, CASE), r.ReceiptRefusedError)
        catalog = detached / "src/trader_dash/portal_bundle.py"
        with changed(catalog, catalog.read_bytes().replace(MANIFEST_SHA256.encode(), b"0" * 64)):
            base.refuses(lambda: r.browser_case_source(detached, CASE), r.ReceiptRefusedError)
        for relative in (
            "tests/security/injection/corpus.jsonl",
            "tests/security/injection/xss_corpus.jsonl",
        ):
            corpus = detached / relative
            with changed(corpus, corpus.read_bytes() + b"\n"):
                captured = r.browser_case_source(detached, CASE)["source_inputs_sha256"]
                assert captured[relative] != h.input_hashes[relative]
                assert {p for p in captured if captured[p] != h.input_hashes[p]} == {relative}
                base.refuses(
                    lambda: direct("P17-CORPUS", r.browser_case_args("P17-CORPUS", CASE)),
                    r.ReceiptRefusedError,
                    "DIRTY",
                )
        assert h.launches == launches

        # A different, clean product identity cannot reuse this original before/pre-gate.
        source.write_bytes(source.read_bytes() + b"\n// new owned committed DATA\n")
        r.git(detached, "add", "--", "frontend/portal/src/learning.ts")
        r.git(detached, "commit", "-m", "Controlled new source identity")
        assert r.ident(detached)["status_porcelain"] == []
        base.refuses(
            lambda: direct("P17-STALE", r.browser_case_args("P17-STALE", CASE)),
            r.ReceiptRefusedError,
            "source changed since pre-gate",
        )
        assert h.launches == launches
        h.git("worktree", "remove", str(detached))

    def v2_terminal(h):
        original_terminal(h)
        mutants = {
            "P17-WRONG-CASE": {"changes": {"portal_browser_case": old_case}},
            "P17-WRONG-NODE": {"changes": {"portal_browser_node": old_node}},
            "P17-MISSING-CASE": {"changes": {"portal_browser_case": None}},
            "P17-OLD-ERROR": {
                "code": 1,
                "verdict": "RED",
                "pytest_result": base.report(
                    1,
                    counts={"failed": 1},
                    failures=[base.failure(old_node, "failed", "E AssertionError")],
                ),
            },
            "P17-OLD-INFRA": {
                "code": 3,
                "verdict": "INFRA",
                "pytest_result": base.report(
                    1,
                    counts={"failed": 1},
                    failures=[
                        base.failure(
                            old_node, "failed", "BrowserInfrastructureError: PORTAL_BROWSER_INFRA"
                        )
                    ],
                ),
            },
        }
        for label, args in mutants.items():
            code, result = h.run(label, **args)
            assert code == 3 and result["browser_case_result"] == base.UNPROVEN
            assert result["qualification"] == "UNQUALIFIED"
            assert result["worktree_removed"] is False

    with (
        patch.object(base, "CASE", CASE),
        patch.object(base, "NODE", NODE),
        patch.object(base, "TEST_FILE", NODE.split("::")[0]),
        patch.object(base, "SCOPE", SCOPE),
        patch.object(base, "Harness", V2Harness),
        patch.object(base, "load_workflow", lambda: workflow),
        patch.object(base, "cli_and_receipt_controls", v2_cli),
        patch.object(base, "terminal_controls", v2_terminal),
        patch.object(sys, "argv", [str(original), str(inputs)]),
    ):
        base.main()


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(
            "Linux usage: controls.py INPUT_ROOT CANDIDATE_WORKFLOW PARENT_WORKFLOW ORIGINAL_P7_HARNESS PROPOSAL_JSON"
        )
    run_controls(*(Path(value).resolve(strict=True) for value in sys.argv[1:]))
    print(
        "P17_WORKFLOW_CONTROLS PASS; simulated children only, no product/browser/Node qualification"
    )
