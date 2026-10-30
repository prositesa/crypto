from pathlib import Path
import ast
import hashlib
import json

base = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")
source = base / "run_official_core_repair934.py"
assert hashlib.sha256(source.read_bytes()).hexdigest() == "72c6d1cb94b9433e74c911725921a60ddae94ecdf8debb7e08227468bd5f8e3d"
text = source.read_text(encoding="utf-8")
start = text.index("choices = {")
end = text.index("count, selected = choices[phase]", start)
text = text[:start] + '''choices = {
    "fixture": (20, json.loads((base / "account-custody-v1/core-startup-recovery/source-repair/actual-fixture4-repair/first-selectors.json").read_text(encoding="utf-8"))["ARM_failed17_plus_new_fixture_dependency3"]["selectors"]),
}
''' + text[end:]
for old, new in (
    ('sys.argv[1] in ("arch", "changed", "old")', 'sys.argv[1] in ("fixture",)'),
    ("native-repair-934", "native-fixture-repair-a27"),
    ("93409f4e79a931c18eae80b56bee3b863560b0ea", "a27ba466df87857004180125a2b9dd595f58e83c"),
    ("18f1703c66b63e683e8c51c2a2ed12c979ee75c58ad71a3b8b4a32cb25ead989", "dce05ecca68541efb484b50970b54a54df6c39dfa0b120c77c95ba382869794c"),
    ('label = f"P6-ARM-CORE-{phase.upper()}-934"', 'label = "P6-ARM-CORE-FIXTURE-A27"'),
    ("official-arm-{phase}-934", "official-arm-{phase}-a27"),
    ("managed validation copy934", "managed validation copya27"),
):
    assert old in text, old
    text = text.replace(old, new)
old_ast = ast.parse(source.read_text(encoding="utf-8"))
new_ast = ast.parse(text)
functions = lambda tree: {node.name: ast.dump(node, include_attributes=False) for node in tree.body if isinstance(node, ast.FunctionDef)}
assert functions(old_ast) == functions(new_ast)
old_tail = source.read_text(encoding="utf-8").split("result_path = evidence /", 1)[1]
new_tail = text.split("result_path = evidence /", 1)[1]
assert old_tail == new_tail
path = base / "run_official_fixture_a27.py"
assert not path.exists()
path.write_text(text, encoding="utf-8", newline="\n")
receipt = {
    "format": "p6.fixture-a27-official-driver-prepared.v1",
    "source": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    "base_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "all_functions_AST_exact": True, "execution_report_strict_qualification_tail_byte_exact": True,
    "changes": "Only closed phase/selector/path/head/ZIP/label metadata for already claimed ARM20; original failure/source preserved",
    "native": "UNRUN", "head": "a27ba466df87857004180125a2b9dd595f58e83c",
    "ZIP": "dce05ecca68541efb484b50970b54a54df6c39dfa0b120c77c95ba382869794c",
}
evidence = base / "account-custody-v1/core-startup-recovery/source-repair/actual-fixture4-repair"
(evidence / "official-driver-prepared.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(receipt))
