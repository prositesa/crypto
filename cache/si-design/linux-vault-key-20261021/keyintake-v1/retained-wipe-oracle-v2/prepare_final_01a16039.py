"""Keep successful behavioral epoch; normalize only LF and equivalent with grouping."""
import ast
import hashlib
import json
from pathlib import Path
import shutil

here = Path(__file__).resolve().parent
final = here / "final"
final.mkdir()
source = final / "source"
shutil.copytree(here / "source", source)
path = source / "tests/safebox/vault/test_key_intake.py"
old = path.read_text(encoding="utf-8")
before = """    with pytest.raises(VaultKeyWipedError):
        with allocated[0].view():
            pytest.fail("a retained partial key must already be wiped")
"""
after = """    with pytest.raises(VaultKeyWipedError), allocated[0].view():
        pytest.fail("a retained partial key must already be wiped")
"""
assert old.count(before) == 1
new = old.replace(before, after)
path.write_bytes(new.encode("utf-8"))

class WithGrouping(ast.NodeTransformer):
    def visit_With(self, node):
        self.generic_visit(node)
        while len(node.body) == 1 and isinstance(node.body[0], ast.With):
            inner = node.body[0]
            assert node.type_comment is inner.type_comment is None
            node.items.extend(inner.items)
            node.body = inner.body
        return node

normalize = lambda text: ast.dump(WithGrouping().visit(ast.parse(text)), include_attributes=False)
assert normalize(old) == normalize(new)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
oldpins = json.loads((here / "pins.json").read_bytes())
pins = {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
assert [p for p in oldpins if oldpins[p] != pins[p]] == ["tests/safebox/vault/test_key_intake.py"]
(final / "pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
(final / "reuse-proof.json").write_text(json.dumps({
    "behavioral_pins": oldpins, "final_pins": pins,
    "only_byte_path_changed": "tests/safebox/vault/test_key_intake.py",
    "only_AST_change": "Nested with A: with B: BODY grouped into equivalent with A, B: BODY",
    "context_expression_order_enter_exit_and_body_AST_exact_after_grouping": True,
    "LF_conversion": True, "all_production_raw_exact": True,
    "no_new_assertion_oracle_or_import_change": True,
    "behavioral_evidence_reuse_scope": "AMD retained-oracle1A/B, ARM44A/B and explicit-wipe mutant per architecture at29a2; not raw-exact final-test-byte runtime or full553 claim",
}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"final_test_sha256": sha(path), "production_sha256": sha(source / "src/trader_safebox/vault/vaultkey.py")}))
