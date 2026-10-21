"""Preserve prior candidate; correct only one externally retained wipe oracle."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import shutil

here = Path(__file__).resolve().parent
folder = here / "retained-wipe-oracle-v2"
folder.mkdir()
source = folder / "source"
shutil.copytree(here / "source", source)
path = source / "tests/safebox/vault/test_key_intake.py"
original = path.read_text(encoding="utf-8")
old = "    assert captured[0] is allocated[0]\n"
assert original.count(old) == 1
replacement = """    assert sum(key is allocated[0] for key in captured) == 1
    assert allocated[0].is_wiped
    assert allocated[0]._buffer == bytes(32)
    with pytest.raises(VaultKeyWipedError):
        with allocated[0].view():
            pytest.fail("a retained partial key must already be wiped")
"""
new = original.replace(old, replacement)
begin = new.index("def test_a_valid_current_key_is_wiped_when_next_key_parse_fails(")
end = new.index("\ndef test_intake_is_frozen", begin)
function = new[begin:end]
before = "    fd = _pipe(_payload(_text(_CURRENT), \"bad-next\"))\n"
assert function.count(before) == 1
function = function.replace(before, "    unrelated = VaultKey(_NEXT)\n" + before)
before = "        intake = read_key_intake(fd)\n"
assert function.count(before) == 1
function = function.replace(before, "        del unrelated  # Global wipe capture may also see an unrelated destructor.\n" + before)
new = new[:begin] + function + new[end:]
path.write_text(new, encoding="utf-8")
oldtree, newtree = ast.parse(original), ast.parse(new)
target = "test_a_valid_current_key_is_wiped_when_next_key_parse_fails"
oldfn = next(n for n in oldtree.body if isinstance(n, ast.FunctionDef) and n.name == target)
norm = copy.deepcopy(newtree)
norm.body = [copy.deepcopy(oldfn) if isinstance(n, ast.FunctionDef) and n.name == target else n for n in norm.body]
assert ast.dump(norm, include_attributes=False) == ast.dump(oldtree, include_attributes=False)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
oldpins = {p.relative_to(here / "source").as_posix(): sha(p) for p in (here / "source").rglob("*") if p.is_file()}
newpins = {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
changed = [p for p in oldpins if oldpins[p] != newpins[p]]
assert changed == ["tests/safebox/vault/test_key_intake.py"]
(folder / "pins.json").write_text(json.dumps(newpins, indent=2) + "\n", encoding="utf-8")
(folder / "reuse-proof.json").write_text(json.dumps({
    "old_packet_sha256": sha(here / "packet.json"), "old_candidate_pins": oldpins,
    "new_candidate_pins": newpins, "changed_paths": changed, "changed_AST_functions": [target],
    "all_production_bytes_exact": True, "all_other_test_AST_exact": True,
    "preserved_failed_ARM64": "../arm64-extension-run0001/receipt.json",
    "correction": "Exactly one capture matching the retained allocated object, that object's wiped/zero state and view refusal. Unrelated destructor deliberately precedes intake; all other prior assertions remain.",
    "not_an_implementation_change_or_new_policy": True,
}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"source": str(source), "changed_test_sha256": sha(path), "production_vaultkey_sha256": sha(source / "src/trader_safebox/vault/vaultkey.py")}))
