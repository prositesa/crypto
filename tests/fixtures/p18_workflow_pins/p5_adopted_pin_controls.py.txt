"""UNRUN workflow controls; original Git records and actual classifier/scan code.

Run only after Root grants workflow behavior checks. This is not a Linux,
qualification, adoption or phase-acceptance receipt. No source files are changed.
The current-pin controls isolate the actual unchanged 5b loop from _main_with_oracle's AST;
they neither replace its predicates nor launch the rest of pre-gate.
"""

import ast
import copy
import hashlib
import json
import re
import runpy
import sys
from pathlib import Path
from typing import Any, cast


def controls(repo: Path, subject: Path) -> None:
    namespace = runpy.run_path(str(subject), run_name="p5_adopted_pin_subject")
    protected = namespace["PROTECTED_NAME"]

    def read_object(head: str, path: str) -> bytes:
        assert protected.search(path) is None, "protected path reached Git reader"
        return cast("bytes", namespace["git"](str(repo), "show", f"{head}:{path}", binary=True))

    ledger_path = "docs/evidence/phase-5/exit-evidence.json"
    publication = namespace["P5_PUBLICATION_HEAD"]
    raw = read_object(publication, ledger_path)
    ledger = json.loads(raw)
    adoption = ledger["current_closure_result"]["approved_anyio188_adoption"]
    helper = namespace["verified_p5_adopted_sources"]
    classify = namespace["verified_p5_ledger_pins"]
    positive = helper(adoption, read_object)
    assert len(positive) == len(adoption["exact_adopted_files"]) == 13
    pins = classify(ledger_path, raw, read_object)
    for row in adoption["exact_adopted_files"]:
        matches = [
            index
            for index, line in enumerate(raw.decode("utf-8").splitlines(), 1)
            if f'"source_sha256": "{row["source_sha256"]}"' in line
        ]
        assert len(matches) == 1
        assert pins[matches[0], row["path"]] == row["source_sha256"]

    target = "deps/lock-manifest.json"
    position = next(
        index for index, row in enumerate(adoption["exact_adopted_files"]) if row["path"] == target
    )
    current_head = namespace["git"](str(repo), "rev-parse", "HEAD").strip()
    current = read_object(current_head, target)
    old_value = adoption["exact_adopted_files"][position]["source_sha256"]
    assert hashlib.sha256(current).hexdigest() != old_value, (
        "control needs the actual recorder delta"
    )

    wrong_head = copy.deepcopy(adoption)
    wrong_head["source_head"] = current_head
    assert helper(wrong_head, read_object) == {}
    for field, wrong in (
        ("source_blob", "0" * 40),
        ("path", "deps/locks/core.lock"),
        ("source_sha256", "0" * 64),
        ("path", "deploy/router/bootstrap.toml"),
    ):
        changed = copy.deepcopy(adoption)
        changed["exact_adopted_files"][position][field] = wrong
        assert helper(changed, read_object) == {}, field
    duplicate = copy.deepcopy(adoption)
    duplicate["exact_adopted_files"].append(
        copy.deepcopy(duplicate["exact_adopted_files"][position])
    )
    assert helper(duplicate, read_object) == {}

    def wrong_git_bytes(head: str, path: str) -> bytes:
        original = read_object(head, path)
        return original + b"\nwrong source bytes\n" if path == target else original

    assert helper(adoption, wrong_git_bytes) == {}
    assert classify(ledger_path, raw + b"\n", read_object) == {}
    assert classify("deps/lock-manifest.json", current, read_object) == {}
    phase_path = "docs/evidence/phase-5/phase-exit.json"
    phase_pins = classify(phase_path, read_object(publication, phase_path), read_object)
    assert not any(path == target for _line, path in phase_pins)

    # Execute the original 5b loop, retaining its historical exception and refusal branch.
    tree = ast.parse(subject.read_text(encoding="utf-8"))
    scan_owner = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_main_with_oracle"
    )
    loops = [
        node
        for node in scan_owner.body
        if isinstance(node, ast.For)
        and any(
            isinstance(child, ast.Name) and child.id == "p5_ledger_pins" for child in ast.walk(node)
        )
    ]
    assert len(loops) == 1
    scan = compile(ast.Module(body=loops, type_ignores=[]), str(subject), "exec")

    def run_scan(consumer: str, body: bytes, path: str, old: str, new: str) -> dict[str, Any]:
        state = {
            **namespace,
            "wt": str(repo),
            "tracked": {consumer},
            "blob": {consumer: body}.__getitem__,
            "stale_of": {old: path},
            "current": {new},
            "changed_sha": {path: new},
            "archived_valid": None,
            "hex64": re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])"),
            "notes": [],
            "failures": [],
        }
        exec(scan, state)
        return state

    historical = run_scan(ledger_path, raw, target, old_value, hashlib.sha256(current).hexdigest())
    assert historical["failures"] == []
    assert any(note.startswith("CLOSED_P5_EVIDENCE ") for note in historical["notes"])

    consumer = "tests/unit/deploy/test_image_context.py"
    body = read_object(current_head, consumer)
    path = "deploy/router/brain_account_homes.py"
    product = read_object(current_head, path)
    digest = hashlib.sha256(product).hexdigest()
    assert any(
        match.group(1) == "brain_account_homes.py" and match.group(2) == digest
        for match in namespace["PIN"].finditer(body.decode("utf-8"))
    ), "control requires the actual current file pin"
    same = run_scan(consumer, body, path, digest, digest)
    assert same["failures"] == []
    changed_digest = hashlib.sha256(product + b"\nsynthetic changed input\n").hexdigest()
    refused = run_scan(consumer, body, path, digest, changed_digest)
    assert any(
        failure.startswith(f"stale pin {consumer}:") and path in failure
        for failure in refused["failures"]
    )
    assert not any(note.startswith("CLOSED_P5_EVIDENCE ") for note in refused["notes"])


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(
            "usage: p5_adopted_pin_controls.py <public-source-repo> <candidate-pregate.py>"
        )
    controls(Path(sys.argv[1]), Path(sys.argv[2]))
    print("P5_ADOPTED_PIN_CONTROLS GREEN; workflow-only, not phase acceptance")
