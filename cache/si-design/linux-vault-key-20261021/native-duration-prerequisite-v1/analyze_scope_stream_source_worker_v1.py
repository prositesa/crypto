"""Finite source/AST complexity diagnosis only; never import or invoke a scanner."""

import ast
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "docs/HANDOFF.md").is_file())
PRIVATE = HERE / "runtime-source"
OUT = HERE / "scope-stream-source-complexity-diagnosis-worker-v1.json"
assert not OUT.exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
read = lambda path: json.loads(path.read_bytes())


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": sha(raw), "bytes": len(raw)}


relative_paths = [
    "tests/architecture/rules/scope.py", "tests/architecture/rules/sources.py",
    "tests/architecture/test_tripwires.py", "tests/unit/boundary/test_scope_rule.py",
    "tests/unit/boundary/test_scope_mv_rule.py",
]
source_rows, trees, snapshots = [], {}, {}
for relative in relative_paths:
    current, private = ROOT / relative, PRIVATE / relative
    now, old = current.read_bytes(), private.read_bytes()
    snapshots[current] = now
    snapshots[private] = old
    trees[relative] = ast.parse(now)
    source_rows.append({"path": relative, "actual": pin(current), "private": pin(private),
        "raw_exact": now == old,
        "whole_AST_including_locations_exact": ast.dump(ast.parse(now), include_attributes=True) == ast.dump(ast.parse(old), include_attributes=True)})
assert source_rows[0]["raw_exact"] and source_rows[1]["raw_exact"]
assert source_rows[3]["raw_exact"] and source_rows[4]["raw_exact"]
assert source_rows[0]["actual"]["sha256"] == "0b271d39497bb9e557ee4e2f1254b6368c422b0391d76c58c788dc7976f9b043"
scope_tree = trees[relative_paths[0]]
scope_fns = {n.name: n for n in scope_tree.body if isinstance(n, ast.FunctionDef)}
identifier_table = next(n for n in scope_tree.body if isinstance(n, ast.AnnAssign)
    and isinstance(n.target, ast.Name) and n.target.id == "_IDENTIFIER_FIELDS")
assert isinstance(identifier_table.value, ast.Tuple) and len(identifier_table.value.elts) == 16
scope_entry_name = "test_step_1b_scope_law_holds_in_src"
now_entry = next(n for n in trees[relative_paths[2]].body if isinstance(n, ast.FunctionDef) and n.name == scope_entry_name)
old_entry = next(n for n in ast.parse(snapshots[PRIVATE / relative_paths[2]]).body
    if isinstance(n, ast.FunctionDef) and n.name == scope_entry_name)
assert dump(now_entry) == dump(old_entry)
anchors = []
for relative, names in (
    (relative_paths[0], ["_docstring_ids", "_identifiers", "_joined", "_folded", "_stream_literal_hit",
        "_receiver_words", "_http_call_findings", "_stream_findings", "scan_scope_law", "apply_grants", "unused_grants"]),
    (relative_paths[1], ["scan_files", "scan_text", "Violation"]),
    (relative_paths[2], [scope_entry_name, "test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach",
        "test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it"]),
):
    for name in names:
        node = next(n for n in trees[relative].body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name)
        anchors.append({"path": relative, "name": name, "line": node.lineno,
            "end_line": node.end_lineno, "whole_AST_sha256": sha(dump(node).encode())})
constant_names = ["_IDENTIFIER_FIELDS", "_STREAM_IDENTIFIER", "_STREAM_STRING", "_STREAM_WRITE_PATH",
                  "_STREAM_WRITE_NAME", "_STREAM_WRITE_VERBS", "ALL_GRANTS"]
for name in constant_names:
    matches = [n for n in scope_tree.body if (
        isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == name) or (
        isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))]
    if matches:
        node = matches[0]
        anchors.append({"path": relative_paths[0], "name": name, "line": node.lineno,
            "end_line": node.end_lineno, "whole_AST_sha256": sha(dump(node).encode())})
controls = [
    "test_a_stream_snippet_is_flagged_by_the_stream_rule_alone",
    "test_a_stream_look_alike_is_not_flagged",
    "test_a_stream_finding_names_the_token_and_the_line",
    "test_a_stream_literal_is_shortened_in_the_finding",
    "test_a_nested_docstring_is_prose_but_the_same_token_in_code_is_not",
    "test_a_string_statement_that_is_not_a_docstring_is_scanned",
    "test_the_stream_rule_leaves_the_network_url_and_trade_tables_alone",
    "test_a_grant_does_not_cover_a_different_file_rule_or_text",
    "test_a_breach_in_a_granted_file_is_still_a_finding",
    "test_the_grants_apply_in_order_and_keep_the_order_of_the_findings",
]
control_rows = []
for name in controls:
    node = next(n for n in trees[relative_paths[3]].body if isinstance(n, ast.FunctionDef) and n.name == name)
    control_rows.append({"path": relative_paths[3], "name": name, "line": node.lineno,
        "whole_AST_sha256": sha(dump(node).encode())})
for name in (
    "test_every_venue_write_path_and_every_read_on_a_write_path_is_a_stream_finding",
    "test_every_trade_websocket_method_is_a_stream_finding",
    "test_every_bulk_or_batch_write_name_is_a_stream_finding",
    "test_the_reads_of_the_two_venues_stay_clean",
    "test_every_post_path_of_the_okx_doc_copy_is_a_stream_finding",
    "test_a_base_path_a_traversal_and_any_unlisted_path_are_stream_findings",
):
    node = next(n for n in trees[relative_paths[4]].body if isinstance(n, ast.FunctionDef) and n.name == name)
    control_rows.append({"path": relative_paths[4], "name": name, "line": node.lineno,
        "whole_AST_sha256": sha(dump(node).encode())})
fixture_counts = {}
for name in ("STREAM_VIOLATING", "STREAM_CLEAN"):
    node = next(n for n in trees[relative_paths[3]].body if isinstance(n, ast.AnnAssign)
        and isinstance(n.target, ast.Name) and n.target.id == name)
    assert isinstance(node.value, ast.List)
    fixture_counts[name] = len(node.value.elts)
epoch = HERE / "scope-stage-runtime/epoch-1792664267269334200"
receipt = read(epoch / "arm64-A-SCOPE/receipt.json")
terminal = read(epoch / "terminal.json")
stderr = (epoch / "arm64-A-SCOPE/stderr.txt").read_bytes()
assert receipt["exit"] == 124 and receipt["timed_out"]
assert receipt["successful_unique_vv_nodeids"] == []
assert [f["stage"] for f in receipt["stage_fences"]] == ["PYTEST_ENTER"]
assert b"line 920 in _stream_findings" in stderr and b"line 935 in scan_scope_law" in stderr
assert b"line 69 in scan_files" in stderr and b"line 157 in test_step_1b_scope_law_holds_in_src" in stderr
peer = HERE / "scope-stage-runtime-completed-independent-execution-peer-r11-v1.json"
assert sha(peer.read_bytes()) == "0064f8c5958a048bf99f6ce2fa5008a8e755fe3a564b3e5a748f023349e16db8"
report = {
    "status": "SOURCE_ONLY_REPEATED_WORK_AND_BOUNDED_OPTIMIZATION_DIRECTION_NOT_LATENCY_CAUSE_OR_IMPLEMENTATION_GRANT",
    "author": "worker_failure_review / SAME R11 /01a16039",
    "completed_sample_basis": {
        "terminal": pin(epoch / "terminal.json"), "receipt": pin(epoch / "arm64-A-SCOPE/receipt.json"),
        "stderr": pin(epoch / "arm64-A-SCOPE/stderr.txt"), "execution_peer": pin(peer),
        "observed": "Only ARM-A SCOPE attempted; hard300 timeout124,0 successful vv, only PYTEST_ENTER fence. One120s faulthandler stack sampled _stream_findings920 -> scan_scope_law935 -> scan_files69 -> private tripwire157. B unstarted; no PASS or latency-cause inference.",
        "sample_limits": "Stack lacks current node/module/iteration count or time distribution. It does not prove that this line, type dispatch, constant folding, emulation, filesystem or any other factor exhausted300s. Metadata receipt error after absent result is not a second independent product failure.",
    },
    "source_current_private_comparison": source_rows,
    "specific_SCOPE_entry": {
        "whole_function_AST_without_locations_exact": True,
        "actual_lines": [now_entry.lineno, now_entry.end_lineno],
        "private_lines": [old_entry.lineno, old_entry.end_lineno],
        "tripwires_whole_file_raw_or_location_AST_not_claimed_exact": True,
        "meaning": "scope.py, sources.py and both relevant boundary modules are current/private raw+locationAST exact. Entire tripwires differs under duration overlay, but this SCOPE function body/docstring/decorators/arguments are identical excluding shifted locations.",
    },
    "call_graph": [
        "Selected tripwire invokes scan_files(scan_scope_law,SRC_CODE) once, then apply_grants and render.",
        "scan_files reads/parses each selected source file and calls scan_scope_law once for that tree; returns globally sorted findings.",
        "scan_scope_law runs existing import/dynamic/literal/name/environment stages, then _stream_findings, then sorted(set(findings)). No policy/grant change is needed to optimize an internal calculation.",
        "Two other whole-suite tripwires also call scan_scope_law, but they are not selected in this one-case diagnostic. Their repeated corpus scans are not claimed as work performed by this attempt.",
    ],
    "concrete_repeated_work": [
        {
            "site": "scope.py808-819,893-923",
            "fact": "Every node yielded by the main ast.walk invokes _identifiers. It always tests all16 _IDENTIFIER_FIELDS kinds without break, then tests Global/Nonlocal and MatchClass, including operator/context/constant nodes that have no identifier.",
            "complexity": "For N yielded nodes,16N table isinstance checks plus2N special-kind checks, live field extraction and string matching. Linear for fixed16, with avoidable repeated classification by node type; no measured fraction or speedup is asserted.",
        },
        {
            "site": "scope.py895-909,646-653",
            "fact": "_stream_findings performs a docstring ast.walk, a second walk for folded_children, and its main walk. The earlier literal stage separately discovers the same docstring IDs and performs its own walks. All are finite linear passes, separate from recursive folding.",
            "complexity": "Three AST traversals inside _stream_findings before fold/expression work; avoid calling this an infinite loop. Sharing traversals/cross-stage results would broaden the change and is not the recommended first slice.",
        },
        {
            "site": "scope.py830-840,896-900,882",
            "fact": "The folded_children comprehension calls recursive _folded on every BinOp, only to test non-None; nested Add subtrees are repeatedly re-evaluated. Main top-level folds and HTTP method arguments may evaluate overlapping expressions again.",
            "complexity": "A left-deep k-term Add chain can cause Theta(k^2) recursive node visits across all BinOp fold probes; constant string/bytes concatenation additionally copies intermediate prefixes (up to cubic total copied characters for unit-length terms across those repeated full folds). This is a mathematical worst-case construction, not a finding that such a chain caused this sample.",
            "defer": "Memoizing full folded strings may retain quadratic text and change memory behavior. A future separate foldability/type-only analysis needs its own proof. Do not combine it blindly with the first type-dispatch optimization.",
        },
    ],
    "recommended_future_minimal_scope_not_granted": {
        "paths_exactly": ["tests/architecture/rules/scope.py", "tests/unit/boundary/test_scope_rule.py"],
        "direction": "First bounded cache prototype: per-_stream_findings invocation, cache only the ordered applicable _IDENTIFIER_FIELDS field-name groups for exact stock parser-produced AST classes, rather than redoing16 class tests for every node. Extract current identifier values afresh for every node and retain Global/Nonlocal/MatchClass append order. Use the original uncached isinstance loop for foreign AST subclasses/nonstock types; never treat a class name or __module__ string alone as native origin.",
        "touch_only": "Private _identifiers/_stream_findings plumbing and a finite private type-classification helper if genuinely needed, plus appended meaningful controls in the existing boundary module. Root must review exact helper/API delta before implementation. No global scanner result cache or business/Clock state.",
        "complexity_target": "For native parsed nodes, at most16K type-classification checks per invocation plus O(N) cache access/live extraction, with K distinct native node types and O(K) metadata memory. Foreign fallback retains old behavior. This is a structural work bound, not a runtime/300s or performance guarantee.",
        "must_preserve": [
            "Every matching field row and its original table order; alias.name before alias.asname, filtered str values, names/rest captures/MatchClass kwd_attrs and duplicates.",
            "_stream_findings raw finding order, details and lines; scan_scope_law sorted dedup output, all other rules and grant matching unchanged.",
            "Regex patterns, identifier/verb tables, docstring/prose behavior, folded_children suppression, _folded semantics, f-string treatment, HTTP write detection and venue default-deny tables byte/AST exact.",
            "No source-code exemptions, allowlist/grant widening, budget changes, file skipping, new Clock/profiler probes or changing SCOPE's selected source set.",
        ],
        "semantic_guard": "If exact stock-type caching cannot retain foreign/subclass behavior with a small explicit fallback, stop for root review; do not silently replace isinstance with type equality. Do not cache returned identifier strings by type, which would donate one node's names to another.",
    },
    "existing_controls_to_reuse_without_running_now": {
        "fixture_rows_source_count_only_not_collected_or_executed": fixture_counts,
        "roles": [
            "STREAM_VIOLATING includes all named identifier forms, Global/Nonlocal, exception/import aliases, MatchClass keywords, type parameters, split/bytes/f-string tokens, and direct/indirect HTTP write calls.",
            "STREAM_CLEAN protects docstrings/prose/whitespace, lower-case harmless lookalikes, folded harmless strings, read methods and nonHTTP receivers.",
            "Manual line/detail/truncation and grant-order/negative-grant tests protect more than rule-set equality; preserve every original assertion and parameter.",
            "Multi-venue negative/default-deny fixtures including142 OKX POST paths and traversal/unlisted variants remain unchanged regression dependencies; no new exemptions.",
        ],
        "anchors": control_rows,
    },
    "new_controls_to_propose_only": [
        "Exact ordered _identifiers outputs for every native table kind and special Global/Nonlocal/MatchClass, including empty/None alias fields, repeated names and multiple live instances of the same type with different names.",
        "Differential ordered raw Violation tuples against a frozen original reference across the existing stream positive/negative corpus; keep manual expected line/detail cases as an independent oracle rather than relying only on a copied implementation.",
        "Native-only type-classification counter bound once per distinct type, and fresh independent invocation cache; no wall-time threshold or benchmark masquerading as correctness.",
        "Foreign/subclass AST fallback, including combined matching fields if representable, preserves original isinstance behavior rather than skipping a donated type merely for an optimization.",
        "Mixed nested/folded/f-string/docstring/HTTP samples retain exact raw order and final dedup/sorting; this first slice must not change folding or path-deny behavior.",
    ],
    "anchors": anchors,
    "not_done": ["No scanner/rule/product import", "No scanner invocation, collection, tests, static rerun, benchmark or profiler", "No candidate, source/test/actual/HANDOFF/SAME2/Git/sync/router edits", "No current whole partial log read or new private job"],
    "next": "Root review this source-only direction. Any optimization needs a separate bounded cache claim/grant, exact source/test delta, independent semantic/negative controls and later ordinary unchanged-budget execution. Current timeout cause and future speed remain UNKNOWN.",
}
for path, before in snapshots.items():
    assert path.read_bytes() == before
OUT.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode("ascii"))
print(json.dumps({"path": str(OUT), "sha256": sha(OUT.read_bytes()), "source_files_read_only": len(relative_paths)}))
