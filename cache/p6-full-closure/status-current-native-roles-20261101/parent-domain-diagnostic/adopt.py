"""Adopt immutable diagnostic sources into a fresh SDK, retaining nominal verdicts."""

from pathlib import Path
import ast
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OLD = ROOT / "parent-product-repair"
AUTHOR = ROOT / "fixture-domain-diagnostic"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


ready = json.loads((AUTHOR / "READY.json").read_text(encoding="utf-8"))
assert sha(AUTHOR / "READY.json") == "f5bbc5e337113285a05066f6612e859dae93dbc035111501aac2d3ef4758f59f"
for name, pin in ready["files"].items():
    assert sha(AUTHOR / "files" / name) == pin
roles = HERE / "roles"
assert not roles.exists()
roles.mkdir()
for name in ("native_status_roles.py", "prepare_fixture.py"):
    (roles / name).write_bytes((AUTHOR / "files" / name).read_bytes())
(HERE / "runner.py").write_bytes((AUTHOR / "files/runner-timing-proposal.py").read_bytes())
(HERE / "container_driver.py").write_bytes((OLD / "container_driver.py").read_bytes())
prepare = (OLD / "prepare.py").read_text(encoding="utf-8")
old_pin = "6ac195a396e52776ef66a45f8c2956967110546e31ed7f8de80e2dbc94ddc6eb"
assert prepare.count(old_pin) == 1
prepare = prepare.replace(old_pin, ready["files"]["native_status_roles.py"])
old_location = 'HERE.parent / "files" / name'
assert prepare.count(old_location) == 1
prepare = prepare.replace(old_location, 'HERE / "roles" / name')
(HERE / "prepare.py").write_text(prepare, encoding="utf-8", newline="\n")
judge = (OLD / "judge.py").read_text(encoding="utf-8")
assert judge.count("def judge(") == 1
judge = judge.replace("def judge(", "def _nominal_judge(")
extension = (HERE / "judge_extension.txt").read_text(encoding="utf-8")
(HERE / "judge.py").write_text(judge + extension, encoding="utf-8", newline="\n")
before_ast = ast.parse((OLD / "judge.py").read_text(encoding="utf-8"))
after_ast = ast.parse((HERE / "judge.py").read_text(encoding="utf-8"))
for node in before_ast.body:
    if isinstance(node, ast.FunctionDef):
        name = "_nominal_judge" if node.name == "judge" else node.name
        matching = [n for n in after_ast.body if isinstance(n, ast.FunctionDef) and n.name == name]
        assert len(matching) == 1
        node.name = name
        assert ast.dump(node, include_attributes=False) == ast.dump(matching[0], include_attributes=False)
record = {
    "old_sources_unchanged": True,
    "nominal_judge_all_definitions_AST_exact_except_function_name": True,
    "prepare_changes": ["immutable role SHA", "new owned roles directory"],
    "runner_is_author_reviewed_timing_proposal_exact": True,
    "sources": {name: sha(HERE / name) for name in ("runner.py", "judge.py", "prepare.py", "container_driver.py")},
    "roles": {name: sha(roles / name) for name in ("native_status_roles.py", "prepare_fixture.py")},
    "author_READY_sha256": sha(AUTHOR / "READY.json"),
    "old_parent_sources": {name: sha(OLD / name) for name in ("runner.py", "judge.py", "prepare.py", "container_driver.py")},
    "native_executed": False,
    "phase_closed": False,
}
(HERE / "ADOPTION-PROOF.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record))
