"""Cache-only pre-run refinement; retain reviewed original wrapper bytes."""
from __future__ import annotations

import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
TARGET = HERE / "check_market_source_linux.py"
EXPECTED = "a5c345f01dac59e6b9b920c2a82472f3e081e74a0a89fb4b4ab3d2bf4cd2ce66"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_new(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def main() -> None:
    before = TARGET.read_bytes()
    assert sha(before) == EXPECTED
    tree = ast.parse(before)
    modules: tuple[str, ...] | None = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "TEST_MODULES"
            for target in node.targets
        ):
            modules = ast.literal_eval(node.value)
    assert modules is not None and len(modules) == 95
    # The XML module-only mapping is valid only for this exact finite scope.
    classes = {
        path: [node.name for node in ast.walk(ast.parse((ROOT / path).read_bytes()))
               if isinstance(node, ast.ClassDef) and node.name.startswith("Test")]
        for path in modules
    }
    assert not any(classes.values()), classes
    old = "    result['complete'] = result['exit'] == 0 and proof['pytest_exit'] == 0 and (counts['tests'] == len(proof['collected']) > 0) and (counts['failures'] == counts['errors'] == counts['skipped'] == 0)"
    new = "\n".join((
        "    xml_ids = [case.attrib['classname'].replace('.', '/') + '.py::' + case.attrib['name'] for case in cases]",
        "    exact_cases = len(set(proof['collected'])) == counts['tests'] > 0 and len(set(xml_ids)) == counts['tests'] and sorted(xml_ids) == sorted(proof['collected'])",
        "    result['identities_complete'] = exact_cases",
        "    result['complete'] = result['exit'] == 0 and proof['pytest_exit'] == 0 and exact_cases and (counts['failures'] == counts['errors'] == counts['skipped'] == 0)",
    ))
    text = before.decode("utf-8")
    assert text.count(old) == 1
    after = text.replace(old, new).encode("utf-8")
    ast.parse(after)
    history = HERE / "market-source-runner-history" / "before-linux-xml-identity"
    history.mkdir(exist_ok=False)
    (history / TARGET.name).write_bytes(before)
    scope_path = HERE / "market-source-runner-scope.json"
    scope_before = scope_path.read_bytes()
    scope = json.loads(scope_before)
    assert scope["wrappers"]["linux"]["sha256"] == EXPECTED
    (history / scope_path.name).write_bytes(scope_before)
    TARGET.write_bytes(after)
    scope["wrappers"]["linux"]["sha256"] = sha(after)
    scope["status"] = "PREPARED_PENDING_FINAL_ROOT_PEER_REVIEW_AND_SOURCE_TEST_FREEZE"
    scope_path.write_text(json.dumps(scope, indent=2) + "\n", encoding="utf-8")
    receipt = {
        "utc": datetime.now(UTC).isoformat(),
        "action": "Cache wrapper only: require unique exact JUnit/collected case identity before acceptance",
        "helper_sha256": sha(Path(__file__).read_bytes()),
        "before": EXPECTED,
        "after": sha(after),
        "test_modules": len(modules),
        "test_classes": {path: names for path, names in classes.items() if names},
        "runtime_tests": False,
        "product_mutations": False,
    }
    write_new(history / "receipt.json", receipt)
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
