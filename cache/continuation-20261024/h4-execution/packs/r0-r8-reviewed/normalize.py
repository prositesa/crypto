"""Cache-only protocol normalization; never import or execute project code."""

import ast
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path


ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
PACKS = ROOT / ".cache/continuation-20261024/h4-execution/packs"
INPUT = PACKS / "r0-r8"
HERE = PACKS / "r0-r8-reviewed"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P4-RESIDUAL-CLOSURE"
SOURCE = ARCHIVE / "source"
EXPECTED_HEAD = "0431127aa1b6b7889d03898bb63f9b39ac77c50a"
EXPECTED_MANIFEST = "efd6797be804bd34b48c1dc3e067d61d723ac0d56acfd7f2e7fcdff0d914ac12"
EXPECTED_CATALOGUE = "728a08ac38deb6238d48f68ef301a40f030cee470c0c2c5e1ca2b3fe8b5df8d8"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return digest(path.read_bytes())


def write_json(name, value):
    path = HERE / name
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return sha(path)


def scope_nodes(text):
    found = {}

    def walk(node, prefix=()):
        for item in ast.iter_child_nodes(node):
            if isinstance(item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified = (*prefix, item.name)
                found.setdefault(".".join(qualified), []).append(item)
                walk(item, qualified)
            else:
                walk(item, prefix)

    walk(ast.parse(text))
    return found


HERE.mkdir(parents=True, exist_ok=True)
input_bytes = (INPUT / "catalogue.json").read_bytes()
mapping_bytes = (INPUT / "semantic-mappings.proposed.json").read_bytes()
manifest_bytes = (ARCHIVE / "manifest.json").read_bytes()
assert digest(input_bytes) == EXPECTED_CATALOGUE
assert digest(manifest_bytes) == EXPECTED_MANIFEST
original = json.loads(input_bytes)
mapping = json.loads(mapping_bytes)
manifest = json.loads(manifest_bytes)
assert manifest["head"] == EXPECTED_HEAD
assert len(manifest["files"]) == 1257
assert len(original["mutations"]) == 206
proposed_ids = {row["id"] for row in mapping["proposals"]}
compile_ids = set(mapping["compile_import_sensitive_review_required"])
assert len(proposed_ids) == 24
assert len(compile_ids) == 8
assert not proposed_ids & compile_ids

# Preserve old catalogue and remap rationale byte for byte in the new cache pack.
(HERE / "original-catalogue.json").write_bytes(input_bytes)
(HERE / "semantic-mappings.proposed.json").write_bytes(mapping_bytes)

texts = {}
nodes = {}
pins = {}


def source_file(path):
    if path not in texts:
        data = (SOURCE / path).read_bytes()
        current_sha = digest(data)
        assert current_sha == manifest["files"][path], path
        texts[path] = data.decode("utf-8").replace("\r\n", "\n")
        pins[path] = current_sha
    return texts[path]


def node_map(path):
    if path not in nodes:
        nodes[path] = scope_nodes(source_file(path))
    return nodes[path]


rows = []
checks = []
current_oracles = {}
for saved in original["mutations"]:
    row = copy.deepcopy(saved)
    path = row["path"]
    text = source_file(path)
    assert pins[path] == saved["base_sha256"], (row["id"], "target changed")
    application = row["application"]
    assert application["kind"] == "scoped_replace"
    assert application["expected_matches"] == 1
    selected = text
    scope = application["scope"]
    if scope:
        candidates = node_map(path).get(scope, [])
        assert len(candidates) == 1, (row["id"], "scope missing/ambiguous", scope)
        node = candidates[0]
        selected = "".join(text.splitlines(keepends=True)[node.lineno - 1 : node.end_lineno])
        scope_sha = digest(ast.dump(node).encode("utf-8"))
        assert scope_sha == saved["current_scope"]["ast_sha256"], row["id"]
        row["current_scope"] = {
            "qualified": scope,
            "line": node.lineno,
            "end_line": node.end_lineno,
            "ast_sha256": scope_sha,
        }
    assert selected.count(application["old"]) == 1, row["id"]
    assert row["tests"] == row["primary_nodes"] and row["primary_nodes"], row["id"]
    assert all("::" in selector for selector in row["tests"]), row["id"]
    assert row["expected_assertion"] == {"any_message_contains": []}, row["id"]
    assert len(row["test_oracles"]) == len(row["primary_nodes"]), row["id"]
    for oracle in row["test_oracles"]:
        selector = oracle["selector"]
        test_path, qualified = selector.split("::")
        source_file(test_path)
        assert pins[test_path] == oracle["path_sha256"], (row["id"], "test changed")
        candidates = node_map(test_path).get(qualified, [])
        assert len(candidates) == 1, (row["id"], "primary missing/ambiguous", selector)
        node = candidates[0]
        function_sha = digest(ast.dump(node).encode("utf-8"))
        assert function_sha == oracle["function_ast_sha256"], (row["id"], selector)
        assert oracle["assertions"] or oracle["pytest_raises"], (row["id"], "no saved oracle")
        assert selector in row["primary_nodes"]
        current_oracles[selector] = {
            "path_sha256": pins[test_path],
            "function_ast_sha256": function_sha,
            "function_line": node.lineno,
            "assertions": oracle["assertions"],
            "pytest_raises": oracle["pytest_raises"],
            "local_test_helper_closure": oracle["local_test_helper_closure"],
            "proof_basis": "Identical saved whole-file bytes and named function AST; reused saved assertion/helper witness, no execution.",
        }

    reasons = []
    if row["id"] in proposed_ids:
        reasons.append("PENDING_ROOT_REVIEW_OF_PRESERVED_SEMANTIC_OR_SCOPED_MAPPING")
    if row["id"] in compile_ids:
        reasons.append("PENDING_COMPILE_IMPORT_SENSITIVE_GUARD_REVIEW_NO_IMPORT_FAILURE_CREDIT")
    if reasons:
        row["status"] = "BLOCKED"
        row["disposition"] = "; ".join(reasons) + ". Current pins, exact scoped anchor and named assertion references remain preserved; no execution authorized or credited."
    else:
        assert row["semantic_mapping"]["mapping_kind"] == "EXACT_ORIGINAL_UNIQUE_ANCHOR"
        row["status"] = "READY"
        row["disposition"] = "STATIC_PROTOCOL_READY_ONLY: exact original anchor, unchanged target/test bytes and named assertion witness retained on corrected source. Requires root release and a fresh strict-harness GREEN baseline before any mutant; no historical kill is donated."
    row["protocol_normalization"] = {
        "original_status": saved["status"],
        "original_disposition": saved["disposition"],
        "source_binding": EXPECTED_HEAD,
        "unchanged_target_and_test_bytes": True,
        "unique_scoped_anchor": True,
        "saved_named_assertion_ast_reused": True,
        "blocking_reasons": reasons,
        "execution_authorized": False,
        "new_h4_own_credit": 0,
    }
    row["current_anchor_count"] = 1
    row["whole_file_current_anchor_count"] = text.count(application["old"])
    row["base_sha256"] = pins[path]
    row["execution_credit"] = 0
    rows.append(row)
    checks.append({
        "id": row["id"],
        "status": row["status"],
        "path": path,
        "base_sha256": pins[path],
        "scope": scope,
        "anchor_count": 1,
        "primary_nodes": row["primary_nodes"],
        "blocking_reasons": reasons,
    })

original_tables = []
for table in original["original_tables"]:
    path = ROOT / table["path"]
    assert sha(path) == table["sha256"], table["path"]
    original_tables.append(copy.deepcopy(table))

assert [row["id"] for row in rows] == [row["id"] for row in original["mutations"]]
assert Counter(row["status"] for row in rows) == {"READY": 174, "BLOCKED": 32}
assert len(current_oracles) == 206
assert len([row for row in rows if row["origin"]["task"] == "R8"]) == 27
assert original_tables[-1]["path"] == ".cache/p4-impl/R8/mutation-final/mutations.json"
assert original_tables[-1]["rows"] == 27
summary = {
    "original_rows_preserved": 206,
    "ready_static_protocol_only": 174,
    "blocked_semantic_or_scoped_proposals": 24,
    "blocked_compile_import_sensitive": 8,
    "blocked_total": 32,
    "r8_final_rows": 27,
    "renamed_selector_rows_preserved": 3,
    "unique_exact_scoped_anchors": 206,
    "distinct_named_primary_selectors": len(current_oracles),
    "source_and_oracle_pin_mismatches": [],
    "source_files_read_for_protocol": len(pins),
    "fresh_baselines": 0,
    "mutants_executed": 0,
    "pytest_runs": 0,
    "new_own20_credit": 0,
    "historical_kills_credited": 0,
}
catalogue = {
    "schema": "h4-pack-v1",
    "pack_id": "r0-r8-reviewed",
    "source_head": manifest["head"],
    "source_manifest_sha256": digest(manifest_bytes),
    "source_archive_sha256": manifest["archive_sha256"],
    "source_files": len(manifest["files"]),
    "status": "STATIC_NORMALIZED_174_READY_32_BLOCKED_EXECUTION_UNRELEASED",
    "origin_catalogue": {
        "path": str(INPUT / "catalogue.json"),
        "sha256": digest(input_bytes),
        "preserved_copy": "original-catalogue.json",
        "original_source_head": original["source_head"],
        "original_status": original["status"],
    },
    "original_tables": original_tables,
    "mutations": rows,
    "summary": summary,
    "limitations": [
        "READY describes static protocol preparation only. Root has not released this pack for execution or accepted any H4 kill.",
        "All 24 previously proposed semantic/scoped mappings remain BLOCKED; root confirmed no earlier approval exists.",
        "All eight compile/import-sensitive rows remain BLOCKED pending guard review; import/compile/collection errors never qualify as kills.",
        "Empty assertion markers require an actual designated-primary call-phase AssertionError or DID NOT RAISE, GREEN baseline, same inventory, zero errors, valid source/import pins, byte-exact restoration and independent causal review.",
        "Original 206 rows and nine source-table provenances remain represented; R8 uses FINAL27, never the earlier18.",
        "Three existing renamed selector mappings are retained with their saved amendment/oracle rationales; no selector was rewritten here.",
        "R2-M4/M4b retain distinct caller oracles for their shared canonical-sort kernel and are not new own20 designs.",
        "Residual234 GREEN proves source closure only; it is not this pack's baseline or mutation acceptance.",
        "Historical campaign reports and saved witness ASTs are reused only as preparation rationale, not donated execution credit.",
    ],
}
catalogue_sha = write_json("catalogue.json", catalogue)
checks_sha = write_json("normalization-checks.json", checks)
oracles_sha = write_json("current-test-oracles.json", current_oracles)
pins_sha = write_json("current-source-pins.json", pins)
write_json("review-queue.json", {
    "status": "ROOT_REVIEW_PENDING_NO_EXECUTION",
    "semantic_or_scoped_proposals": [row for row in checks if row["id"] in proposed_ids],
    "compile_import_sensitive": [row for row in checks if row["id"] in compile_ids],
    "preserved_mapping_notes": "semantic-mappings.proposed.json",
    "preserved_mapping_notes_sha256": digest(mapping_bytes),
    "selector_renames": mapping["renamed_primary_selectors"],
    "no_additional_semantic_mapping_attempted": True,
})
receipt = {
    "status": "FROZEN_CACHE_ONLY_PROTOCOL_NORMALIZATION_NO_EXECUTION",
    "source": {
        "path": str(SOURCE),
        "head": manifest["head"],
        "manifest_sha256": digest(manifest_bytes),
        "archive_sha256": manifest["archive_sha256"],
        "file_count": len(manifest["files"]),
    },
    "summary": summary,
    "catalogue_sha256": catalogue_sha,
    "normalization_checks_sha256": checks_sha,
    "current_test_oracles_sha256": oracles_sha,
    "current_source_pins_sha256": pins_sha,
    "preserved_original_catalogue_sha256": sha(HERE / "original-catalogue.json"),
    "preserved_mapping_notes_sha256": sha(HERE / "semantic-mappings.proposed.json"),
    "original_catalogue_unchanged": sha(INPUT / "catalogue.json") == EXPECTED_CATALOGUE,
    "original_mapping_notes_unchanged": sha(INPUT / "semantic-mappings.proposed.json") == digest(mapping_bytes),
    "original_source_table_hashes_verified": original_tables,
    "generator_sha256": sha(Path(__file__)),
    "activity": {
        "stdlib_file_json_hash_ast_only": True,
        "project_imports": 0,
        "tests": 0,
        "mutants": 0,
        "docker": 0,
        "git": 0,
        "source_or_handoff_edits": 0,
    },
    "generator_preparation_note": "First stdlib-only generator pass stopped at an overly specific R8FINAL task-label assertion. Original rows correctly use task R8 and catalogue mutation-final; the metadata assertion was corrected to that retained provenance and27 rows. No catalogue was emitted by that interrupted pass; no project code/test/mutant executed.",
    "next_step": "Root review the preserved24 mapping proposals and8 sensitive guards, then explicitly release only accepted rows under the strict harness with fresh baselines. No broad old-campaign re-audit or repeated native work is required by this normalization.",
}
receipt_sha = write_json("receipt.json", receipt)
print(json.dumps({"status": receipt["status"], "summary": summary, "catalogue_sha256": catalogue_sha, "receipt_sha256": receipt_sha}))
