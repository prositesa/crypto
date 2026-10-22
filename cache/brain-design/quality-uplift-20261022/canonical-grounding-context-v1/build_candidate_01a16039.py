"""Build only the root-granted four-file canonical namespace cache candidate."""

from pathlib import Path
import ast
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
repo = here.parents[3]
parent = here.parent / "precall-grounded-context-v1"
grounding_parent = repo / ".cache/ai-tools/provider-subscription-audit-20261021/grounded-transport-v1"
grant_path = here.parent / "canonical-grounding-context-root-cache-scope.json"
grant_raw = grant_path.read_bytes()
assert hashlib.sha256(grant_raw).hexdigest() == "2a18e68a8963f9a70434c7d4762ef1f2474aa4a5a08cd4b5311322545864e70b"
grant = json.loads(grant_raw)
source = here / "source"
assert not source.exists()
source.mkdir()
parent_packet = json.loads((parent / "packet.json").read_bytes())
excluded = {
    "src/trader_harness/providers/context.py",
    "src/trader_harness/providers/grounding.py",
    "tests/test_grounded_context.py",
}
origins = {}
for rel, expected in parent_packet["source_pins"].items():
    path = parent / "source" / rel
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    if rel in excluded:
        continue
    target = source / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    origins[rel] = {"path": path.relative_to(repo).as_posix(), "sha256": expected}

mapping = [
    (grounding_parent / "source/src/trader_harness/providers/grounding.py",
     "src/trader_domain/brain_grounding.py", "grounding_source_sha256", []),
    (parent / "source/src/trader_harness/providers/context.py",
     "src/trader_domain/brain_context.py", "context_source_sha256", [
         ("from trader_harness.providers.grounding import (", "from trader_domain.brain_grounding import (")]),
    (grounding_parent / "source/tests/test_grounded_transport.py",
     "tests/unit/brain/test_brain_grounding.py", "grounding_test_sha256", [
         ("from trader_harness.providers import grounding", "from trader_domain import brain_grounding as grounding"),
         ("from trader_harness.providers.grounding import ", "from trader_domain.brain_grounding import ")]),
    (parent / "source/tests/test_grounded_context.py",
     "tests/unit/brain/test_brain_context.py", "context_test_sha256", [
         ("from trader_harness.providers import context, grounding", "from trader_domain import brain_context as context, brain_grounding as grounding"),
         ("from trader_harness.providers.context import (", "from trader_domain.brain_context import ("),
         ("from trader_harness.providers.grounding import ", "from trader_domain.brain_grounding import ")]),
]
history = here / "history/namespace-draft-source4"
history.mkdir(parents=True)
changes = []
for original, rel, grant_key, replacements in mapping:
    raw = original.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == grant["parents"][grant_key]
    text = raw.decode("utf-8")
    for before, after in replacements:
        assert text.count(before) == 1
        text = text.replace(before, after)
    ast.parse(text)
    target = source / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode("utf-8"))
    snapshot = history / rel
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    snapshot.write_bytes(target.read_bytes())
    changes.append({"path": rel, "origin": original.relative_to(repo).as_posix(),
                    "original_sha256": hashlib.sha256(raw).hexdigest(),
                    "initial_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                    "replacements": replacements})
assert set(p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()) == set(origins) | {x[1] for x in mapping}
assert len(origins) == 29
assert not (source / "src/trader_harness/providers/context.py").exists()
assert not (source / "src/trader_harness/providers/grounding.py").exists()
assert hashlib.sha256((source / "src/trader_harness/providers/dispatch.py").read_bytes()).hexdigest() == grant["parents"]["dispatch_fixture_sha256"]
(here / "origins.json").write_bytes((json.dumps({"base29": origins, "new4": changes,
    "grant": {"path": grant_path.relative_to(repo).as_posix(), "sha256": hashlib.sha256(grant_raw).hexdigest()},
    "dispatch_scope": "unchanged test fixture only; no production import edge"}, indent=2) + "\n").encode("utf-8"))

arch = here / "architecture-helpers"
architecture_files = [
    "tests/__init__.py", "tests/architecture/__init__.py", "tests/architecture/rules/__init__.py",
    "tests/architecture/rules/sources.py", "tests/architecture/rules/imports.py",
    "tests/architecture/rules/hygiene.py", "tests/architecture/rules/scope.py",
]
arch_pins = {}
for rel in architecture_files:
    raw = (repo / rel).read_bytes()
    target = arch / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    arch_pins[rel] = hashlib.sha256(raw).hexdigest()
(here / "architecture-helper-pins.json").write_bytes((json.dumps(arch_pins, indent=2) + "\n").encode("utf-8"))
shutil.copyfile(parent / "pytest.ini", here / "pytest.ini")
print(json.dumps({"base": len(origins), "new": len(changes), "source_files": 33,
                  "initial_four": {r["path"]: r["initial_sha256"] for r in changes}}, sort_keys=True))
