"""Static CTX1..4 observation proposal. No project import/test/mutant execution."""

import ast
import copy
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
H4 = CACHE / "h4-execution"
HERE = Path(__file__).resolve().parent
ORIGINAL = CACHE / "kr1/mutate.py"
REMAINING = H4 / "packs/remaining-reviewed/catalogue.json"
OLD = CACHE / "kr1-independent/campaign-336f8432f63b"
ARCHIVE = CACHE / "linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    path = HERE / name
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return sha(path)


manifest = read(ARCHIVE / "manifest.json")
assert sha(ARCHIVE / "manifest.json") == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630"
assert sha(ORIGINAL) == "c73407e9c7703d1bebbb0f4f7a8ec9f08a7564147809388ef4df3ab8398dbfc2"
input_pins = {str(p): sha(p) for p in (ORIGINAL, REMAINING, OLD / "result.json", OLD / "baseline.xml", ARCHIVE / "manifest.json")}

# Resolve only explicit literal strings/None/tuples and string concatenation.
# This is an AST data reader, never eval/exec/import of the historical runner.
tree = ast.parse(ORIGINAL.read_text(encoding="utf-8"))
constants = {}
cases_node = None
for stmt in tree.body:
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
        name = stmt.targets[0].id
        if name in {"SET", "MONEY", "INPUTS", "ARCH", "ST", "KT", "CT"}:
            constants[name] = ast.literal_eval(stmt.value)
        elif name == "CASES":
            cases_node = stmt.value
assert isinstance(cases_node, ast.List) and len(cases_node.elts) == 20


def literal(node):
    if isinstance(node, ast.Constant) and (isinstance(node.value, str) or node.value is None):
        return node.value
    if isinstance(node, ast.Name) and node.id in constants:
        return constants[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = literal(node.left), literal(node.right)
        assert isinstance(left, str) and isinstance(right, str)
        return left + right
    if isinstance(node, ast.Tuple):
        return tuple(literal(n) for n in node.elts)
    raise ValueError("Not a permitted static original CASES literal")


cases = {i: literal(cases_node.elts[i]) for i in range(16, 20)}
assert [cases[i][0] for i in cases] == ["CTX-1", "CTX-2", "CTX-3", "CTX-4"]
remaining = read(REMAINING)
by_id = {r["origin"]["id"]: r for r in remaining["mutations"] if r["id"].startswith("H4-KR1-second-CTX-")}
historical = {r["id"]: r for r in read(OLD / "result.json")["mutations"] if r["id"].startswith("CTX-")}
assert len(by_id) == len(historical) == 4
source_pins, definitions, texts, functions = {}, {}, {}, {}


def source(path):
    if path not in texts:
        source_pins[path] = sha(SOURCE / path)
        assert source_pins[path] == manifest["files"][path]
        texts[path] = (SOURCE / path).read_text(encoding="utf-8")
        found = {}

        def walk(node, prefix=""):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = prefix + child.name
                    found[name] = child
                    walk(child, name + ".")

        walk(ast.parse(texts[path]))
        definitions[path] = found
    return texts[path]


def record(path, scope):
    text = source(path)
    node = definitions[path][scope]
    key = path + "::" + scope
    if key not in functions:
        first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        functions[key] = {"path": path, "scope": scope, "file_sha256": source_pins[path], "line": node.lineno, "first_line": first, "end_line": node.end_lineno, "ast_sha256": digest(ast.dump(node)), "source": "".join(text.splitlines(keepends=True)[first-1:node.end_lineno]), "assertions": [ast.get_source_segment(text, n) for n in ast.walk(node) if isinstance(n, ast.Assert)]}
    return functions[key]


CAUSES = {
    "CTX-1": {"scope": "FundingCaps.lower", "step": "adverse_hourly_rate(SHORT, funding('-0.01',None), detailed_caps) -> capped_hourly_rate -> FundingCaps.lower -> unary Decimal negation", "valid_inputs": "FundingCaps(max_rate=Decimal('.00123456789'),min_rate=None), inside original test localcontext(prec=2,traps[Inexact]=True)", "mechanism": "copy_negate preserves all coefficient digits without applying context. Unary minus applies ambient precision2 to .00123456789, requires rounding and signals Inexact. The first simple cap need not fail; the second detailed-cap assertion operand is decisive.", "original_expected_contract": "Exact adverse short hourly rate Decimal('.00123456789') even under the deliberately tiny global context; no unsafe cap defaults or changed horizon.", "native_future_frame": "FundingCaps.lower return -self.max_rate when min_rateNone; no test assertion completion at that raised operand"},
    "CTX-2": {"scope": "adverse_hourly_rate", "step": "adverse_hourly_rate(SHORT, observed,CAPS) -> generator sign*capped_hourly_rate(rate,caps)", "valid_inputs": "relative rate Decimal('-.000123456789'), SHORT sign-1, valid original CAPS, same original localcontext precision2/Inexact trap", "mechanism": "Native integer*Fraction is exact and _exact_decimal uses its explicit context. Replacing the Fraction conversion with Decimal multiplication invokes the hostile ambient precision2 and signals Inexact at the first adverse-rate assertion operand.", "original_expected_contract": "Exact positive Decimal('.000123456789') for the valid short rate, independent of global precision.", "native_future_frame": "adverse_hourly_rate generator sign*capped_hourly_rate at the exact edited expression"},
    "CTX-3": {"scope": "venue_position_cap", "step": "venue_position_cap -> size_caps.append(max_open_interest_share*open_interest)", "valid_inputs": "share Decimal('.123456789'), OI Decimal('987.654321'), LONG quantity999,held0,price1,step.000001; source DTOs constructed before entering hostile context", "mechanism": "The exact rational product is121.932631112635269. Decimal multiplication at precision2 must round that product and signals Inexact before the native floor-to-step and return. No invalid cap/quantity or missing quote is introduced.", "original_expected_contract": "Native quantity121.932631 with VENUE_POSITION_CAP, independently bounded by the test's Fraction product within one .000001 step.", "native_future_frame": "venue_position_cap exact size_caps.append at the edited share/OI product"},
    "CTX-4": {"scope": "ceiling_issues", "step": "ceiling_issues(valid fee cap,valid CeilingView) -> fee_cap > ceiling*BPS_PER_UNIT", "valid_inputs": "Kraken f_v Decimal('.001000000001'), fee cap Decimal('10.000000011'), BPS_PER_UNIT10000; localcontext precision2/Inexact trap only around the actual call", "mechanism": "The exact ceiling in bps is10.00000001, below the fee cap by.000000001. Native Fraction comparison is context-free. Decimal multiplication of the detailed ceiling by10000 at precision2 requires rounding and raises Inexact before producing the contradiction list.", "original_expected_contract": "Exactly one native fee-ceiling contradiction for those valid settings/view values, even with hostile ambient precision; no ceiling or technical bound is changed.", "native_future_frame": "ceiling_issues fee-cap condition at the edited Decimal bps conversion"},
}

rows, reviews = [], []
for index, case in cases.items():
    ident, path, old_scope, old, new, test = case
    original = by_id[ident]
    assert original["origin"]["row_index"] == index and original["original_row"]["original_CASES_tuple"] == list(case)
    assert original["path"] == path and original["application"]["old"] == old and original["application"]["new"] == new
    assert original["tests"] == original["primary_nodes"] == [test]
    scope = CAUSES[ident]["scope"]
    assert original["application"]["scope"] == scope
    text = source(path)
    rec = record(path, scope)
    lines = text.splitlines(keepends=True)
    start, stop = sum(map(len, lines[:rec["first_line"]-1])), sum(map(len, lines[:rec["end_line"]]))
    assert text[start:stop].count(old) == text.count(old) == 1
    changed = text[:start] + text[start:stop].replace(old, new, 1) + text[stop:]
    ast.parse(changed)
    compile(changed, path, "exec", dont_inherit=True)  # never execute or import it
    changed_pin = digest(changed)
    assert changed_pin == original["static_syntax"]["candidate_text_sha256"]
    test_path, test_name = test.split("::", 1)
    testrec = record(test_path, test_name)
    assert "context.prec = 2" in testrec["source"] and "context.traps[Inexact] = True" in testrec["source"]
    assert testrec["assertions"]
    old_test = OLD / "baseline" / test_path
    old_tree = ast.parse(old_test.read_text(encoding="utf-8"))
    old_node = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == test_name)
    assert digest(ast.dump(old_node)) == testrec["ast_sha256"]
    xml_path = OLD / (ident + ".xml")
    xml = ET.parse(xml_path).getroot()
    xcases = list(xml.iter("testcase"))
    assert len(xcases) == 1 and xcases[0].get("name") == test_name and xcases[0].get("classname") == test_path[:-3].replace("/", ".")
    failure = xcases[0].find("failure")
    assert failure is not None and xcases[0].find("error") is None and xcases[0].find("skipped") is None
    assert "decimal.Inexact" in (failure.text or "") and "decimal.Inexact" in failure.get("message", "")
    log_path = OLD / (ident + ".log")
    assert "decimal.Inexact" in log_path.read_text(encoding="utf-8")
    old_row = historical[ident]
    assert old_row["causal_kind"] == "decimal.Inexact" and old_row["returncode"] == 1 and old_row["node"] == test
    source_import = old_row["import_pins"]["trader_domain.risk_money" if ident != "CTX-4" else "trader.config.consistency"]
    assert source_import["sha256"] == old_row["mutated_source_sha256"]
    raw = {"source_head": read(OLD / "result.json")["head"], "xml_path": str(xml_path), "xml_sha256": sha(xml_path), "log_path": str(log_path), "log_sha256": sha(log_path), "imports_path": str(OLD / (ident + "-imports.json")), "imports_sha256": sha(OLD / (ident + "-imports.json")), "actual_historical_failure_message": failure.get("message"), "actual_historical_trace": failure.text, "actual_historical_class": "decimal.Inexact", "historical_named_node": test, "old_mutated_source_sha256": old_row["mutated_source_sha256"], "no_current_native_or_kill_credit_donated": True}
    forecast = {"status": "STATIC_CURRENT_FORECAST_NOT_CURRENT_NATIVE_OBSERVATION", "expected_exception": "decimal.Inexact", "expected_message_source_forecast": "[<class 'decimal.Inexact'>]", "rendered_historical_message": failure.get("message"), "expected_phase": "call", "expected_precise_native_cause": CAUSES[ident], "reject_other_failures": ["collection/setup/import failure", "invalid native fixture unrelated to this declared edit", "different arithmetic signal or different call frame", "stale imports/incorrect source bytes", "new assertion or modified Decimal trap/precision"], "automatic_exception_acceptance": False, "current_actual_assertion_expected": False, "later_assertion_completion_not_claimed": True}
    row = copy.deepcopy(original)
    row.update({"base_sha256": source_pins[path], "candidate_mutant_sha256": changed_pin, "status": "READY", "observation_only": True, "disposition": "SOURCE_ELIGIBLE_ORIGINAL_CTX_OBSERVATION_ONLY; root must release fresh native baseline/trial under unchanged strict classifier, then independently qualify this exact causal signal if observed. No blanket decimal.Inexact acceptance and no historical-kill donation.", "forecast": forecast, "fresh_execution_credit": 0, "actual_execution": False, "classifier_decision": "UNCHANGED_STRICT_CLASSIFIER_OBSERVATION_ONLY_ROOT_RELEASE_PENDING"})
    row["primary_causal_review"] = {"status": "ORIGINAL_FINANCIAL_CONTEXT_INDEPENDENCE_WITNESS_REVIEWED", "source_head": manifest["head"], "original_named_selector_and_payload_exact": True, "same_original_test_AST": True, "defined_original_native_inputs": True, "current_numeric_oracle_is_not_an_implementation_mirror": True, "native_trial_pending": True}
    rows.append(row)
    reviews.append({"id": ident, "origin": original["origin"], "original_CASES_tuple": list(case), "original_scope": old_scope, "current_exact_qualified_scope": scope, "qualified_scope_is_only_disambiguation": ident == "CTX-1", "actual_current_anchor_count": 1, "current_base_sha256": source_pins[path], "candidate_mutant_sha256": changed_pin, "current_source_function": path + "::" + scope, "current_named_test_function": test_path + "::" + test_name, "same_original_test_function_AST": True, "test_whole_file_byte_identical_to_historical_baseline": sha(old_test) == source_pins[test_path], "historical_raw_evidence": raw, "current_forecast": forecast, "fresh_native_credit": 0})

for name in ("funding",):
    record("tests/unit/risk/test_kraken_rows.py", name)
for name in ("capped_hourly_rate", "_exact_decimal", "_snap"):
    record("src/trader_domain/risk_money.py", name)
assert len(rows) == len({r["candidate_mutant_sha256"] for r in rows}) == 4
cat_sha = write("catalogue.json", {"schema": "h4-pack-v1", "pack_id": "kr1-ctx4-current-observation", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "mutations": rows, "observation_only": True, "fresh_credit": 0, "original_context_obligations": 4, "strict_classifier_unchanged": True, "root_native_release_pending": True})
source_sha = write("source-and-oracles.json", {"source_pins": source_pins, "functions": functions})
detail_sha = write("ctx4-evidence.json", {"rows": reviews, "historical_raw_evidence_is_not_current_acceptance": True})
review = {"status": "FROZEN4_ORIGINAL_CTX_SOURCE_ELIGIBLE_OBSERVATION_PROPOSALS_NO_EXECUTION", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "inputs_sha256": input_pins, "original_CASE20_only_indexes": [16, 17, 18, 19], "original_CTX_ids": ["CTX-1", "CTX-2", "CTX-3", "CTX-4"], "counts": {"source_eligible_observation_rows": 4, "source_files": 2, "current_original_named_test_functions": 2, "compile_only_in_memory": 4, "new_native_tests_or_mutants_executed": 0, "accepted16_replayed_or_rereviewed": 0, "current_native_acceptance_credit": 0}, "strict_classifier_policy": "Unchanged assertion-only classifier. Causal financial Inexact is not automatically accepted; preserve actual INFRA/actual_assertionfalse raw outcome if later observed and require root exact-row manual review.", "current_vs_historical_evidence": "The original independent336f campaign actually observed decimal.Inexact in the exact original named test calls. Those raw XML/log/import pins justify the forecast only. Current CEF source preserves exact declared anchors and original test AST; fresh native baseline/trial and raw review are pending. No old20 acceptance or historical green is donated.", "narrow_context_contract": "Valid original financial DTOs and inputs are constructed normally. Existing tests intentionally select localcontext precision2 and trap Inexact; current Fraction/copy_negate/explicit-context arithmetic returns exact original literals or an independently checked Fraction step bound. Each proposed original edit reintroduces ambient-context rounding at a specified operation. Test/profile/resource/product limits and context settings are not modified.", "rows": [{"id": r["id"], "path": r["path"], "scope": r["application"]["scope"], "primary_nodes": r["primary_nodes"], "candidate_mutant_sha256": r["candidate_mutant_sha256"]} for r in rows], "source_and_test_pins": source_pins, "artifacts_sha256": {"catalogue.json": cat_sha, "source-and-oracles.json": source_sha, "ctx4-evidence.json": detail_sha}, "activity": {"project_imports": 0, "pytest": 0, "mutant_execution": 0, "Docker_Git_source_test_profile_or_docs_edits": 0, "existing_catalogue_or_raw_edits": 0}, "next": "Root independently releases the four unexecuted current-source observations, retaining exact original selectors and strict classifier, then reviews actual Decimal signal frame/message against these bounded forecasts. Not KR1/H4/Phase4 acceptance."}
review_sha = write("review.json", review)
for path, pin in source_pins.items():
    assert sha(SOURCE / path) == pin
for path, pin in input_pins.items():
    assert sha(Path(path)) == pin
final = {"status": review["status"], "review_sha256": review_sha, "counts": review["counts"], "files_sha256": {name: sha(HERE / name) for name in ("prepare.py", "catalogue.json", "source-and-oracles.json", "ctx4-evidence.json", "review.json")}}
write("pack-finalization.json", final)
print(json.dumps(final))
