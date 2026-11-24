"""Adapt our existing static-only workflow helpers as files, with exact anchors."""
import ast
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Owned helper adaptation cwd differs")
OLD = ROOT.parent / "protection-prelude-20261125/.cache/protection-prelude-20261125"
static = (OLD / "direct_static.py").read_text(encoding="utf-8")
static = static.replace("tests/unit/service/test_native_paper_fill_protection.py", "tests/unit/service/test_native_paper_protection.py")
static = static.replace("ca2aaa0ea64240644c64dd40ac854f3e92e2700b39f419e56cf779035a7368a7", "d9db86dd3de176f5da125b999b9bd9e45b8b14eb8cd686ad835de4db8d54aec9")
static = static.replace("mypy-p5-prelude-actual-", "mypy-p5-retirement-test-actual-")
ast.parse(static)
(HERE / "direct_static.py").write_text(static, encoding="utf-8", newline="\n")
gate = (OLD / "full_pregate.py").read_text(encoding="utf-8")
for before, after in (
    ("04759646e33bc9a295fd161429615ec1bff716a3", "d9589a886ed72ed608646f548b5ecccdcfbe53ac"),
    ("PG-P5-PRELUDE-", "PG-P5-RETIRE-TEST-"),
    ("protection-prelude-20261125", "runtime-retirement-test-20261125"),
    ("owned_prelude_static_workflow", "owned_retirement_test_workflow"),
):
    if before not in gate:
        raise RuntimeError("Expected old official workflow anchor")
    gate = gate.replace(before, after)
ast.parse(gate)
(HERE / "full_pregate.py").write_text(gate, encoding="utf-8", newline="\n")
