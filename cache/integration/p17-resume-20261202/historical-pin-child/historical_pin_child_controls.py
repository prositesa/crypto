"""UNRUN child controls over original public Git; no qualification or phase credit."""

import ast
import copy
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

PARENT_CONTROLLER_SHA256 = "f37df4ca9f8cabd79ba6dfad83d4229cfb80d80604ad02df87b9a623c9004421"
CHILD_SHA256 = "cce22c686eeec6f7c6a211f47434c5061b39e80d4a032a2351541dc534cab084"
TARGET = "src/trader/sys/service/paper_plans.py"
PRODUCT = "e5298ce0fc3ca2a1e6ea387ade833e6d0fc02685"
EXPECTED = "6c2937dad17110b6048c4aecf99ffcc47fd566e989bac2954866749d147d2c2f"
CONTEXTS = (
    (985, ("current_open_position_cash_recovery", "source_sha256")),
    (1607, ("current_time_calibration", "static", "source_sha256")),
    (1645, ("current_time_calibration", "source_review", "product_and_test_hashes")),
)


def controls(repo: Path, subject: Path, original_controls: Path) -> None:
    assert hashlib.sha256(original_controls.read_bytes()).hexdigest() == PARENT_CONTROLLER_SHA256
    assert hashlib.sha256(subject.read_bytes()).hexdigest() == CHILD_SHA256
    # Retain all original old-Git/current-active-pin/edited-record/protected controls.
    original = runpy.run_path(str(original_controls), run_name="parent_p5_controls")
    original["controls"](repo, subject)
    namespace = runpy.run_path(str(subject), run_name="historical_pin_child")
    protected = namespace["PROTECTED_NAME"]
    calls = []

    def read_object(head: str, path: str) -> bytes:
        assert protected.search(path) is None, "protected path reached Git reader"
        calls.append((head, path))
        return namespace["git"](str(repo), "show", f"{head}:{path}", binary=True)

    ledger_path = "docs/evidence/phase-5/exit-evidence.json"
    raw = read_object(namespace["P5_PUBLICATION_HEAD"], ledger_path)
    ledger = json.loads(raw)
    assert ledger["product_head"] == PRODUCT
    assert hashlib.sha256(read_object(PRODUCT, TARGET)).hexdigest() == EXPECTED
    classify = namespace["verified_p5_ledger_pins"]
    pins = classify(ledger_path, raw, read_object)
    for line, fields in CONTEXTS:
        node = ledger
        for field in fields:
            node = node[field]
        assert node[TARGET] == EXPECTED
        assert f'"{TARGET}": "{EXPECTED}"' in raw.decode().splitlines()[line - 1]
        assert pins[line, TARGET] == EXPECTED
        changed = copy.deepcopy(ledger)
        node = changed
        for field in fields:
            node = node[field]
        node[TARGET] = "0" * 64
        assert (
            classify(ledger_path, (json.dumps(changed, indent=2) + "\n").encode(), read_object)
            == {}
        )
    assert classify(ledger_path, raw + b"\n", read_object) == {}

    def wrong_source(head: str, path: str) -> bytes:
        value = read_object(head, path)
        return (
            value + b"\nchanged original source\n" if (head, path) == (PRODUCT, TARGET) else value
        )

    assert classify(ledger_path, raw, wrong_source) == {}

    def wrong_publication(head: str, path: str) -> bytes:
        value = read_object(head, path)
        return value + b"\n" if path == ledger_path else value

    assert classify(ledger_path, raw, wrong_publication) == {}
    before = list(calls)
    assert classify("deploy/router/bootstrap.toml", raw, read_object) == {}
    assert calls == before
    for _line, fields in CONTEXTS:
        changed = copy.deepcopy(ledger)
        node = changed
        for field in fields:
            node = node[field]
        node["deploy/router/bootstrap.toml"] = node.pop(TARGET)
        assert (
            classify(ledger_path, (json.dumps(changed, indent=2) + "\n").encode(), read_object)
            == {}
        )
    # Exercise the unchanged real 5b loop; only the three recorded lines may be notes.
    tree = ast.parse(subject.read_text(encoding="utf8"))
    owner = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_main_with_oracle"
    )
    loops = [
        n
        for n in owner.body
        if isinstance(n, ast.For)
        and any(isinstance(c, ast.Name) and c.id == "p5_ledger_pins" for c in ast.walk(n))
    ]
    assert len(loops) == 1
    changed_digest = hashlib.sha256(
        read_object(PRODUCT, TARGET) + b"\nactive product delta\n"
    ).hexdigest()
    state = {
        **namespace,
        "wt": str(repo),
        "tracked": {ledger_path},
        "blob": {ledger_path: raw}.__getitem__,
        "stale_of": {EXPECTED: TARGET},
        "current": {changed_digest},
        "changed_sha": {TARGET: changed_digest},
        "archived_valid": None,
        "hex64": re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])"),
        "notes": [],
        "failures": [],
    }
    exec(compile(ast.Module(body=loops, type_ignores=[]), str(subject), "exec"), state)
    assert state["failures"] == []
    assert len(state["notes"]) == 3
    assert all(
        any(f"{ledger_path}:{line}:" in note for line, _fields in CONTEXTS)
        for note in state["notes"]
    )
    assert all(note.startswith("CLOSED_P5_EVIDENCE ") for note in state["notes"])


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(
            "usage: historical_pin_child_controls.py PUBLIC_REPO CHILD_SUBJECT ORIGINAL_PARENT_CONTROLLER"
        )
    controls(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
    print("P17_HISTORICAL_THREE_PIN_CHILD_CONTROLS GREEN; workflow-only, not phase acceptance")
