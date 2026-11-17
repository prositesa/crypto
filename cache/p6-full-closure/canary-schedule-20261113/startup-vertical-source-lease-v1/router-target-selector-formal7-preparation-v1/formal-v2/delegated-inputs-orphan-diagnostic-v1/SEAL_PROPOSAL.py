from pathlib import Path
import ast
import hashlib
import json

P = Path(__file__).parent
base = (P.parent / "DELEGATED_INPUTS.py").read_bytes()
new = (P / "PROPOSED_DELEGATED_INPUTS.py").read_bytes()
assert hashlib.sha256(base).hexdigest() == "1ea4266d7a81917b168b02f3150b591de1079dbc7c76713f1b6859a9a9ed70e5"
old_text, new_text = base.decode("utf-8"), new.decode("utf-8")
start = old_text.index("def distribution_capture(candidates):\n")
end = old_text.index("def optional_orjson(candidates):\n", start)
replacement_start = new_text.index("class PackageProgress:\n")
replacement_end = new_text.index("def optional_orjson(candidates):\n", replacement_start)
inverse = new_text[:replacement_start] + old_text[start:end] + new_text[replacement_end:]
before = '    result["packages"], result["compiled_caches"] = distribution_capture(candidates)\n'
after = '    result["packages"], result["compiled_caches"], result["bytecode_namespaces"] = distribution_capture(candidates, output.with_suffix(".package-progress.jsonl"))\n'
assert inverse.count(after) == 1
inverse = inverse.replace(after, before)
assert inverse.encode("utf-8") == base
old_nodes = {node.name: node for node in ast.parse(old_text).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_nodes = {node.name: node for node in ast.parse(new_text).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
changed = sorted(name for name in old_nodes if ast.dump(old_nodes[name], include_attributes=False) != ast.dump(new_nodes[name], include_attributes=False))
assert changed == ["capture", "distribution_capture"]
result = {
    "status": "PROPOSAL_ONLY_NOT_ADOPTED_OR_EXECUTED",
    "source_sha256": hashlib.sha256(new).hexdigest(),
    "base_sha256": hashlib.sha256(base).hexdigest(),
    "whole_byte_inverse_exact": True,
    "changed_existing_definitions": changed,
    "new_definitions": sorted(set(new_nodes) - set(old_nodes)),
    "inert_controls": json.loads((P / "INERT_PROPOSAL_RESULT.json").read_text(encoding="utf-8")),
    "diagnostic_evidence": {name: hashlib.sha256((P / name).read_bytes()).hexdigest()
                            for name in ("RESULT.json", "RESULT_REMAINDER.json", "OWNERS.json")},
    "diagnosis": "The first blocked pyc has an existing authenticated-by-RECORD Hypothesis source outside the fixed13 execution namespace. The top-level shared __pycache__ census reached six such paths. No missing-source or orphan exception is used.",
    "new_policy": "Integrity of static source/data/native files from every installed RECORD; pyc source/header/code authentication remains in the selected13 namespace. Unselected tagged cache records retain actual source owner data and no claim of global unreachability.",
    "progress": "Append-only BEGIN, per-package static completion, per-selected-pyc completion, outside-namespace classification, ERROR and distribution terminal frames. Partial facts are reusable only after the same frozen input/lease is qualified; the reader is not an automatic hash bypass.",
    "limits": ["Original failed run has no retained per-package hashes; none is reconstructed or retrospectively accepted", "No package body read/hash, capture, PG, native, Docker or project Git was rerun for this diagnosis/proposal", "Independent review and parent adoption required before actual capture"],
}
with (P / "PROPOSAL.json").open("x", encoding="utf-8") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps({"source_sha256": result["source_sha256"], "changed": changed,
                  "controls": len(result["inert_controls"]["controls"]),
                  "proposal_sha256": hashlib.sha256((P / "PROPOSAL.json").read_bytes()).hexdigest()}))
