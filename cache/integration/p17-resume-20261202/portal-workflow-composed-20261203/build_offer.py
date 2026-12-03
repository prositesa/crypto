"""Static cache composition only; no product/controller imports or execution."""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORKTREE = Path("C:/Users/NSDAA/.codex/worktrees/phase17-closure/CRYPTO")
CACHE = ROOT / ".cache/integration/p17-resume-20261202"
OFFER = CACHE / "portal-workflow-composed-20261203"
CURRENT = {
    "qualify.py": "1c77adb7ee7fda6e12426556f2b7a5b24b9c5edd384380e4882174de0932a6c5",
    "run_with_receipt.py": "11b80bd44d2ecc0471125469c08ba1a318247533b233529ea2f9d1560865e274",
}
INPUT_MANIFEST = "6784ddbd0ec12e2f6121547b196df88babc34a13cdf03e728779a947812b761d"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write(name: str, raw: bytes) -> None:
    path = OFFER / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def edits(before: list[str], after: list[str]) -> list[tuple[int, int, list[str]]]:
    return [
        (a, b, after[x:y])
        for tag, a, b, x, y in difflib.SequenceMatcher(
            None, before, after, autojunk=False
        ).get_opcodes()
        if tag != "equal"
    ]


def overlaps(a: int, b: int, x: int, y: int) -> bool:
    return a == b == x == y or max(a, x) < min(b, y) or a == b and x < a < y or x == y and a < x < b


def compose(name: str) -> tuple[bytes, dict]:
    before = (CACHE / "portal-v2-workflow/parent" / name).read_text(encoding="utf-8")
    raw = (ROOT / "_wf/claude-85437152" / name).read_bytes()
    assert digest(raw) == CURRENT[name]
    write("parent/" + name, raw)
    sources = {
        "current_p6": raw.decode("utf-8"),
        "browser": (CACHE / "portal-v2-workflow/candidate" / name).read_text(encoding="utf-8"),
        "node": (CACHE / "portal-node-workflow/workflow" / name).read_text(encoding="utf-8"),
    }
    original = before.splitlines(keepends=True)
    selected = []
    counts = {}
    for owner, text in sources.items():
        additions = edits(original, text.splitlines(keepends=True))
        counts[owner] = len(additions)
        for a, b, body in additions:
            if any(a == x and b == y and body == other for x, y, other, _ in selected):
                continue
            for x, y, other, prior in selected:
                assert not overlaps(a, b, x, y), (name, owner, prior, a, b, x, y)
            selected.append((a, b, body, owner))
    result = original[:]
    for a, b, body, _owner in sorted(selected, reverse=True):
        result[a:b] = body
    text = "".join(result)
    if name == "run_with_receipt.py":
        anchor = "    valid_label(label)\n    wt = wt.resolve()\n"
        assert text.count(anchor) == 1
        text = text.replace(
            anchor,
            """    valid_label(label)
    if (
        (node_case is not None and (browser_case is not None or native_case is not None))
        or (browser_case is not None and native_case is not None)
    ):
        raise ReceiptRefusedError(
            "CASE_CONFLICT: Node, browser and native cases require separate closed invocations"
        )
    wt = wt.resolve()
""",
        )
    if name == "run_with_receipt.py":
        text = receipt_layout(text)
    compile(text, name, "exec", dont_inherit=True)
    return text.encode("utf-8"), {
        "non_overlapping_content_edits": counts,
        "automatic_conflicts": [],
        "explicit_resolution": "early named Node/browser/native pair refusal before allocation/child",
    }


def named(text: bytes) -> dict[str, ast.AST]:
    return {
        n.name: n for n in ast.parse(text).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    }


def receipt_layout(text: str) -> str:
    """Format only the added closed validator; preserve every expression AST."""
    text = text.replace(
        "def _portal_v2_inputs(wt: Path) -> dict[str, str]:\n",
        "def _portal_v2_inputs(wt: Path) -> dict[str, str]:  # noqa: C901 -- One complete frozen bundle validation/refusal boundary.\n",
    ).replace(
        "def browser_case_terminal(wt: Path, label: str, run: dict[str, Any]) -> dict[str, Any]:\n",
        "def browser_case_terminal(wt: Path, label: str, run: dict[str, Any]) -> dict[str, Any]:  # noqa: PLR0911 -- Each unproven boundary retains UNKNOWN.\n",
    )
    before = ast.dump(ast.parse(text), include_attributes=False)
    long_regex = 'r"(?:assets/[A-Za-z0-9_.-]+\\.(?:js|css)|fonts/[a-z][a-z0-9-]{0,63}-[a-f0-9]{64}\\.(?:ttf|woff2)|licenses/[A-Za-z0-9_.-]+|index\\.html|THIRD-PARTY-NOTICES\\.txt)"'
    split_regex = 'r"(?:assets/[A-Za-z0-9_.-]+\\.(?:js|css)|"\n                    r"fonts/[a-z][a-z0-9-]{0,63}-[a-f0-9]{64}\\.(?:ttf|woff2)|"\n                    r"licenses/[A-Za-z0-9_.-]+|index\\.html|THIRD-PARTY-NOTICES\\.txt)"'
    assert text.count(long_regex) == 1
    text = text.replace(long_regex, split_regex)
    node = named(text.encode("utf-8"))["_portal_v2_inputs"]
    lines = text.splitlines(keepends=True)
    for statement in ast.walk(node):
        if (
            isinstance(statement, ast.Raise)
            and isinstance(statement.exc, ast.Call)
            and isinstance(statement.exc.func, ast.Name)
            and statement.exc.func.id == "ValueError"
        ):
            lines[statement.lineno - 1] = (
                lines[statement.lineno - 1].rstrip("\r\n")
                + "  # noqa: TRY301 -- Normalize this closed source refusal below.\n"
            )
    body = "".join(lines[node.lineno - 1 : node.end_lineno])
    formatted = subprocess.run(
        [
            "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe",
            "format",
            "--no-cache",
            "--stdin-filename",
            "run_with_receipt.py",
            "-",
        ],
        input=body.encode("utf-8"),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout.decode("utf-8")
    lines[node.lineno - 1 : node.end_lineno] = [formatted]
    result = "".join(lines)
    # Ruff relocates a multiline raise's noqa to its closing parenthesis. Keep
    # this one fixed long refusal on its own explicitly scoped original line.
    lines = result.splitlines(keepends=True)
    function = named(result.encode("utf-8"))["_portal_v2_inputs"]
    multiline = [
        item
        for item in ast.walk(function)
        if isinstance(item, ast.Raise)
        and isinstance(item.exc, ast.Call)
        and isinstance(item.exc.func, ast.Name)
        and item.exc.func.id == "ValueError"
        and item.end_lineno > item.lineno
    ]
    for item in sorted(multiline, key=lambda row: row.lineno, reverse=True):
        message = ast.literal_eval(item.exc.args[0])
        lines[item.lineno - 1 : item.end_lineno] = [
            " " * item.col_offset
            + "raise ValueError("
            + json.dumps(message)
            + ")  # noqa: E501, TRY301  # fmt: skip\n"
        ]
    result = "".join(lines)
    assert ast.dump(ast.parse(result), include_attributes=False) == before
    return result


def lifecycle_library(raw: bytes) -> bytes:
    """Reuse fixed control bodies without offering the old-parent CLI entry."""
    tree = ast.parse(raw)
    lines = raw.decode("utf-8").splitlines(keepends=True)
    remove = []
    for node in tree.body:
        obsolete = (
            isinstance(node, ast.FunctionDef)
            and node.name in {"load", "verify_parent", "run_controls"}
            or isinstance(node, ast.Import)
            and any(a.name in {"importlib.util", "tempfile"} for a in node.names)
            or isinstance(node, ast.Assign)
            and any(
                isinstance(t, ast.Name)
                and t.id in {"SEALED_MANIFEST", "P7_HARNESS", "CANONICAL_PARENTS"}
                for t in node.targets
            )
            or isinstance(node, ast.If)
            and "__name__" in ast.unparse(node.test)
        )
        if obsolete:
            remove.append((node.lineno - 1, node.end_lineno))
    for start, end in reversed(remove):
        del lines[start:end]
    result = "".join(lines).encode("utf-8")
    result = subprocess.run(
        [
            "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe",
            "format",
            "--no-cache",
            "--stdin-filename",
            "node_flow_controls.py",
            "-",
        ],
        input=result,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout
    before, after = named(raw), named(result)
    for name in after:
        assert ast.dump(before[name], include_attributes=False) == ast.dump(
            after[name], include_attributes=False
        )
    return result


def main() -> None:
    packet = CACHE / "portal-c9d8-inputs"
    raw = (packet / "packet.manifest.json").read_bytes()
    assert digest(raw) == INPUT_MANIFEST
    for name, pin in json.loads(raw)["files"].items():
        body = (packet / name).read_bytes()
        assert len(body) == pin["bytes"] and digest(body) == pin["sha256"]
    source_pins, composition, preserve = {}, {}, {}
    for name in CURRENT:
        candidate, details = compose(name)
        write("workflow/" + name, candidate)
        source_pins["_wf/claude-85437152/" + name] = {
            "before_sha256": CURRENT[name],
            "candidate_text_sha256": digest(candidate),
        }
        composition[name] = details
        old_nodes = named((OFFER / "parent" / name).read_bytes())
        new_nodes = named(candidate)
        allowed = (
            {"options", "archive_logs", "main"}
            if name == "qualify.py"
            else {
                "browser_case_args",
                "browser_case_source",
                "browser_case_terminal",
                "_browser_report_matches",
                "run_receipted",
            }
        )
        unchanged = [key for key in old_nodes if key not in allowed]
        for key in unchanged:
            assert ast.dump(old_nodes[key], include_attributes=False) == ast.dump(
                new_nodes[key], include_attributes=False
            ), key
        preserve[name] = {
            "unchanged_original_nodes": unchanged,
            "changed_existing_nodes": sorted(allowed),
        }
    # Preserve the actual current Gate; splice only the three named Node deltas.
    gate = (WORKTREE / "scripts/linux_gate.py").read_bytes()
    write("parent/scripts/linux_gate.py", gate)
    text = gate.decode("utf-8")
    anchor = '    lock.add_argument("--uploaded-prior-to", metavar="UTC_INSTANT")\n'
    assert text.count(anchor) == 1 and '"portal-node-contracts"' not in text
    text = text.replace(
        anchor,
        anchor
        + '    node = commands.add_parser("portal-node-contracts", help="offline x86 Node component")\n    node.add_argument("--label", required=True)\n',
    )
    donor = (CACHE / "portal-node-workflow/source/scripts/linux_gate.py").read_text(
        encoding="utf-8"
    )
    nodes = named(donor.encode("utf-8"))
    lines = donor.splitlines(keepends=True)
    module = nodes["_portal_node_module"]
    fragment = "".join(lines[module.lineno - 1 : module.end_lineno]) + "\n\n"
    anchor = "def _dispatch(args: argparse.Namespace) -> int:\n"
    assert text.count(anchor) == 1
    text = text.replace(
        anchor,
        fragment
        + "def _dispatch(args: argparse.Namespace) -> int:  # noqa: PLR0911 -- Finite closed dispatch.\n",
    )
    dispatch = nodes["_dispatch"]
    branch = next(
        n
        for n in dispatch.body
        if isinstance(n, ast.If)
        and ast.unparse(n.test) == "args.command == 'portal-node-contracts'"
    )
    fragment = "".join(lines[branch.lineno - 1 : branch.end_lineno])
    anchor = "    job = _router_job_of(args)\n"
    assert text.count(anchor) == 1
    text = text.replace(anchor, fragment + anchor)
    compile(text, "scripts/linux_gate.py", "exec", dont_inherit=True)
    write("source/scripts/linux_gate.py", text.encode("utf-8"))
    source_pins["scripts/linux_gate.py"] = {
        "before_sha256": digest(gate),
        "candidate_text_sha256": digest(text.encode("utf-8")),
    }
    for relative in (
        "scripts/linux_portal_node_control.py",
        "scripts/linux-portal-node-runner.Dockerfile",
    ):
        write("source/" + relative, (CACHE / "portal-node-workflow/source" / relative).read_bytes())
    write(
        "source/tests/unit/scaffold/test_portal_node_case.py",
        (CACHE / "portal-node-workflow/controllers/test_portal_node_case.py").read_bytes(),
    )
    profile_name = "deps/profiles/portal-v2-node-amd64.json"
    parent_profile = (CACHE / "portal-node-workflow/source" / profile_name).read_bytes()
    delta = json.loads((packet / "node-profile-input-delta.json").read_bytes())
    assert digest(parent_profile) == delta["parent_profile_sha256"]
    profile = json.loads(parent_profile)
    profile.update(delta["replace_profile_data_fields"])
    profile["control"]["sha256"] = digest(
        (OFFER / "source/scripts/linux_portal_node_control.py").read_bytes()
    )
    assert profile["dockerfile"]["sha256"] == digest(
        (OFFER / "source/scripts/linux-portal-node-runner.Dockerfile").read_bytes()
    )
    write("source/" + profile_name, (json.dumps(profile, indent=2) + "\n").encode("utf-8"))
    record = json.loads((CACHE / "portal-v2-workflow/immutable-inputs.json").read_bytes())
    record.update(
        json.loads((packet / "browser-receipt-input-delta.json").read_bytes())[
            "replace_immutable_record_fields"
        ]
    )
    record_body = (json.dumps(record, indent=2) + "\n").encode("utf-8")
    assert digest(record_body) == "99b2bb8b03f930b9ad29955a7f551cae3b72839d8fed1cb333cd667c9aaeedfa"
    write("immutable-inputs.json", record_body)
    # Reuse proven controller mechanics; rebind only fresh fixture metadata.
    browser = (CACHE / "portal-v2-workflow/portal_v2_workflow_controls.py").read_text(
        encoding="utf-8"
    )
    browser = (
        browser.replace(
            "fc5bfc5f4d6081be4a5f9c654004cbf94fffe2de0dc32fe6186e68ac50eac2a3", digest(record_body)
        )
        .replace("5bb02bfdf17103d378fdc90192eb68faa19f4431", record["head"])
        .replace(
            "58f64a09cddf373ea07f27b2d15427f47364f396a9229861ac48b989543b3548",
            record["manifest_sha256"],
        )
    )
    write("controllers/browser_flow_controls.py", browser.encode("utf-8"))
    write(
        "controllers/node_flow_controls.py",
        lifecycle_library(
            (
                CACHE
                / "portal-node-workflow-controls-crlf-child/controllers/node_receipt_flow_controls.py"
            ).read_bytes()
        ),
    )
    # Export only the closed public fixture union; binary bytes are never normalized.
    required = {**record["source_inputs_sha256"], **profile["source_inputs_sha256"]}
    entries = json.loads((packet / "inputs.manifest.json").read_bytes())["files"]
    assert len(required) == 92
    for relative, expected in required.items():
        row = entries[relative]
        assert row["mode"] == "100644" and row["sha256"] == expected
        body = subprocess.run(
            ["git", "cat-file", "blob", row["git_blob"]],
            cwd=WORKTREE,
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
        assert digest(body) == expected and len(body) == row["bytes"]
        write("inputs/" + relative, body)
    proposal = {
        "status": "CACHE_COMPOSED_OFFER_NO_ADOPTION_ALL_BEHAVIOR_UNRUN",
        "source_pins": source_pins,
        "parent_controller": {
            "path": str(
                CACHE / "../p7-browser-20261202/workflow-candidate/browser_workflow_harness.py"
            ),
            "sha256": "2c75db088f7e50afb8b4098ca079ab0f0bf86763d0d48e9e0ca4c66c484ff504",
        },
        "composition": composition,
        "original_node_preservation": preserve,
        "inputs": {
            "packet_manifest_sha256": INPUT_MANIFEST,
            "capture_head": record["head"],
            "role": "INPUT_PROVENANCE_ONLY",
            "node_product": 85,
            "browser": 83,
            "fixture_record": 88,
            "exported_controller_union": 92,
            "unique_capture_git_inputs": 93,
        },
        "mode_conflicts": [
            "Node/browser",
            "Node/native including all four P6 diagnostics",
            "browser/native including activation-calibration",
        ],
        "behavior": "UNRUN",
        "source_accepted": False,
        "phase_accepted": False,
        "canonical_written": False,
    }
    write("proposal.json", (json.dumps(proposal, indent=2) + "\n").encode("utf-8"))
    print(
        json.dumps(
            {
                "workflow": source_pins,
                "inputs": len(required),
                "preserved_p6_nodes": preserve["qualify.py"]["unchanged_original_nodes"],
            }
        )
    )


if __name__ == "__main__":
    main()
