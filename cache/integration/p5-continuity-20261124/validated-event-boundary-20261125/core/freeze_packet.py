"""Freeze exact source-only proposal and its creation/boundary/inverse proof."""

import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "133d45fe0875ecf1bbc0aec685bcd00c6223d156"
CLAIM = "eeaabd5b5f22e186d5d42a76ddbe71d176cd1189"
PATHS = (
    "src/trader/store/repos/paper_risk.py",
    "tests/unit/store/test_publish_validates_once.py",
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def node_at(tree: ast.AST, name: str) -> ast.FunctionDef:
    return next(node for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef) and node.name == name)


def inverse_apply(text: str, patch: str) -> str:
    lines = text.splitlines(True)
    out: list[str] = []
    pos = 0
    chunk = patch.splitlines(True)
    at = 2
    while at < len(chunk):
        header = re.fullmatch(r"@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@\n", chunk[at])
        assert header is not None, chunk[at]
        start = int(header[1]) - 1
        out.extend(lines[pos:start])
        pos = start
        at += 1
        while at < len(chunk) and not chunk[at].startswith("@@ "):
            action, value = chunk[at][0], chunk[at][1:]
            assert action in " +-"
            if action in " -":
                assert lines[pos] == value
                pos += 1
            if action in " +":
                out.append(value)
            at += 1
    out.extend(lines[pos:])
    return "".join(out)


old = (HERE / "paper_risk.original.py").read_bytes()
new = (HERE / "paper_risk.candidate.py").read_bytes()
test_old = (HERE / "test_publish_validates_once.original.py").read_bytes()
test_new = (HERE / "test_publish_validates_once.candidate.py").read_bytes()
old_tree, new_tree = ast.parse(old), ast.parse(new)
old_test_tree, new_test_tree = ast.parse(test_old), ast.parse(test_new)
inverse = (HERE / "inverse.patch").read_text()
parts = re.split(r"(?=--- a/)", inverse)
assert len(parts) == 3 and parts[0] == ""
assert inverse_apply(new.decode(), parts[1]).encode() == old
assert inverse_apply(test_new.decode(), parts[2]).encode() == test_old

# Removing only the obsolete encoder and restoring the two caller statements is
# enough to recover the whole source AST, not merely a selected method's AST.
encoded = node_at(old_tree, "_paper_risk_event_encoded_pair")
restored = ast.parse(new)
old_event_class = next(node for node in old_tree.body
                       if isinstance(node, ast.ClassDef) and node.name == "PaperRiskEvent")
restored_event_class = next(node for node in restored.body
                            if isinstance(node, ast.ClassDef) and node.name == "PaperRiskEvent")
node_at(restored_event_class, "to_bytes").body = node_at(old_event_class, "to_bytes").body
publish_old = node_at(old_tree, "publish_pending")
publish_new = node_at(restored, "publish_pending")
old_with = next(node for node in publish_old.body if isinstance(node, ast.With))
new_with = next(node for node in publish_new.body if isinstance(node, ast.With))
assert dump(ast.Module(body=old_with.body[1:], type_ignores=[])) == dump(
    ast.Module(body=new_with.body[1:], type_ignores=[]))
new_with.body[0] = old_with.body[0]
insert_at = next(i for i, item in enumerate(old_tree.body) if item is encoded)
restored.body.insert(insert_at, encoded)
assert dump(restored) == dump(old_tree)
assert dump(node_at(new_tree, "_paper_risk_event_from_bytes_full")) == dump(
    node_at(old_tree, "_paper_risk_event_from_bytes_full"))
new_event_class = next(node for node in new_tree.body
                      if isinstance(node, ast.ClassDef) and node.name == "PaperRiskEvent")
assert dump(node_at(new_event_class, "from_bytes")) == dump(
    node_at(old_event_class, "from_bytes"))

old_asserts = [dump(node) for node in ast.walk(old_test_tree) if isinstance(node, ast.Assert)]
new_asserts = [dump(node) for node in ast.walk(new_test_tree) if isinstance(node, ast.Assert)]
canceled_count = dump(ast.parse("assert validation_counts == [1, 1]").body[0])
assert old_asserts.count(canceled_count) == 1
assert [node for node in old_asserts if node != canceled_count] == new_asserts
old_raises = [dump(node) for node in ast.walk(old_test_tree) if isinstance(node, ast.With)
              and any("pytest.raises" in ast.unparse(item.context_expr) for item in node.items)]
new_raises = [dump(node) for node in ast.walk(new_test_tree) if isinstance(node, ast.With)
              and any("pytest.raises" in ast.unparse(item.context_expr) for item in node.items)]
assert old_raises == new_raises
old_call = next(node for node in ast.walk(node_at(old_test_tree, "observed_publish"))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "publish")
new_call = next(node for node in ast.walk(node_at(new_test_tree, "observed_publish"))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "publish")
assert dump(old_call) == dump(new_call)

event_class = next(node for node in old_tree.body
                   if isinstance(node, ast.ClassDef) and node.name == "PaperRiskEvent")
fields = {node.target.id: ast.unparse(node.annotation) for node in event_class.body
          if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)}
assert len(fields) == 18
constructors: list[dict[str, object]] = []
contexts: dict[str, str] = {}
for path in ("src/trader/store/repos/paper.py", "src/trader/store/repos/paper_protection.py",
             "src/trader/store/repos/paper_risk.py"):
    data = old if path.endswith("paper_risk.py") else (HERE / "contracts" / Path(path).name).read_bytes()
    contexts[path] = digest(data)
    tree = ast.parse(data)
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "PaperRiskEvent"):
            continue
        parent = parents.get(node)
        while parent is not None and not isinstance(parent, ast.FunctionDef):
            parent = parents.get(parent)
        supplied = {item.arg: ast.unparse(item.value) for item in node.keywords}
        assert set(supplied) == set(fields)
        constructors.append({"path": path, "line": node.lineno,
                             "producer": None if parent is None else parent.name,
                             "all_18_fields_explicit": True, "fields": supplied})
assert len(constructors) == 8
grep = subprocess.run(["git", "grep", "-n", "PaperRiskEvent", BASE, "--", "src"],
                      cwd=ROOT, check=True, capture_output=True).stdout
(HERE / "production-event-references.txt").write_bytes(grep)
assert {line.split(":")[1] for line in grep.decode().splitlines()} == set(contexts)

copies = [
    {"producer": "paper.py::_after_retired_economic", "sites": [1635, 2458],
     "field_domains": {
         "parent_publication_id": "economic.event_id: actual SHA256 outbox_pending id; freshly same-FULL replayed ECONOMIC publication",
         "policy_sha256": "cut.policy_sha256: strict Digest on validated replayed PaperFinancialCut",
         "economic_event_id": "economic.value.economic_event_id: strict Digest on validated ECONOMIC PaperRiskEvent",
         "economic_audit_sequence": "economic.value.economic_audit_sequence: strict positive integer on that same replayed event",
         "economic_cut_sha256": "sha256(encode_financial(cut)).hexdigest(): exact 64 lowercase hexadecimal digest",
     },
     "real_checks_retained": "_retire_reservation_economic requires actual transaction/latest Saved+ledger and runs _sync on own rows; parent SQL CAS and _economic physically check event id/kind/audit/cut bytes/hash/policy again in publish_pending."},
    {"producer": "paper.py::_publish_native_decision", "line": 2460,
     "field_domains": {"risk_audit_sequences": "tuple returned by append_records_pending: checked original risk records, same actual AuditLog/Writer transaction, each returned head.sequence is head+1 after original INSERT, in strictly increasing append order"},
     "real_checks_retained": "_check_audited_records rereads every original record/audit action/book/component/database/hash/payload; successor audit head and sequence-before-publication checks still run. No parsed external sequence list is trusted here."},
]
field_domains = {
    "format": "Every constructor supplies the exact v2 literal; never updated.",
    "operation": "Every constructor supplies the declared literal, or a closed work-kind conditional selecting ENTRY/LIFECYCLE/RISK; never updated.",
    "parent_publication_id": "Strict constructor validated current outbox digest or GENESIS None; only internal economic-copy replacement described below.",
    "policy_sha256": "Strict constructor Digest from validated cut; internal economic-copy replacement only.",
    "economic_event_id": "Strict constructor Digest from current validated publication or actual SHA256 outbox row; internal economic-copy replacement only.",
    "economic_audit_sequence": "Strict constructor positive integer from validated publication or actual audited financial row; internal economic-copy replacement only.",
    "economic_cut_sha256": "Strict constructor Digest from SHA256 of existing exact financial codec; internal economic-copy replacement only.",
    "risk_codec": "Closed ROOT/STEP/UNCHANGED literal; never updated.",
    "risk_json": "None or original ASCII root/step bytes; original constructor canonical/hash/codec checks execute; never updated.",
    "risk_payload_sha256": "None or SHA256 of the same original root/step bytes, constructor bound to risk_json; never updated.",
    "risk_audit_sequences": "Every constructor supplies empty tuple; only original append_records_pending inserts actual generated sequence tuple as below.",
    "dispatch_previous_sha256": "None or actual previous dispatch text SHA256, constructor Digest; never updated.",
    "dispatch_json": "None or existing canonical_bytes(record.body()).decode('ascii'); constructor strict dispatch/canonical/scope/plan agreement validators execute; never updated.",
    "effects": "Every constructor supplies {}, model field max_length=0; never updated. In-process mutation of this otherwise empty DATA is a canceled forgery subject, not a real incoming-input boundary.",
    "order_previous_sha256": "None or actual old order text SHA256; constructor Digest; never updated.",
    "order_json": "None or original OrderRecord codec JSON canonicalized by existing producer; strict constructor validates order/dispatch binding; never updated.",
    "order_evidence_json": "None or existing note_payload evidence canonical JSON; strict constructor validates Evidence/canonical/original note agreement; never updated.",
    "plan_origin_json": "None or original prepared entry/observed/query/SYSTEM/protection origin text; constructor executes unchanged corresponding strict validator plus wire/approval/economic association; never updated.",
}
assert set(field_domains) == set(fields)

main = Path("C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages/pydantic/main.py")
main_bytes = main.read_bytes()
main_ast = ast.parse(main_bytes)
base_model = next(node for node in main_ast.body
                  if isinstance(node, ast.ClassDef) and node.name == "BaseModel")
pydantic_contracts = {}
for name in ("__init__", "model_copy", "model_dump", "model_validate_json"):
    node = next(node for node in base_model.body if isinstance(node, ast.FunctionDef)
                and node.name == name)
    pydantic_contracts[name] = {"line": node.lineno,
                               "ast_sha256": digest(dump(node).encode())}
(HERE / "pydantic-contract-source.txt").write_text("\n\n".join(
    ast.get_source_segment(main_bytes.decode(), next(node for node in base_model.body
                          if isinstance(node, ast.FunctionDef) and node.name == name)) or ""
    for name in pydantic_contracts
) + "\n")

static = json.loads((HERE / "static01/results.json").read_text())
assert static["mypy"] == 0 and static["owned_fresh_cache_removed"]
assert all(row["ruff"] == row["format"] == 0 for row in static["files"].values())
proof = {
    "status": "CACHE_ONLY_SOURCE_AND_GENUINE_BEHAVIOR_PROPOSAL_NO_RUNTIME",
    "base": BASE, "claim": CLAIM,
    "subject": "Redundant own-event exact-class authentication and JSON revalidation; strict first construction and durable external-byte parsing remain.",
    "measurement": "Actual current JOURNAL publish_pending ~293-297ms thread CPU is an aggregate, not the isolated removed parse cost. No saving/5s guarantee or speedup attribution.",
    "whole_module_inverse": "Both inverse patches applied in memory recover EXACT original bytes. Source AST exactly restored by only the removed helper and two caller statements; all other module AST held.",
    "publisher_real_checks": "Everything after the encoding assignment is AST-exact inside original transaction/read_budget, including SQL parent CAS/_economic/setting/observed/query/verified-head/_next_machine/risk/audited-record/successor-head and original loads/audit/outbox/FULL. No I/O/Clock/currentness/authority is cached or removed.",
    "constructors": constructors, "constructor_count": len(constructors),
    "all_production_references": "git grep result retained; PaperRiskEvent appears in exactly these three production modules, no imported alias or alternate factory elsewhere. Eight explicit constructors all supply all 18 declared fields.",
    "declared_fields": fields, "field_domains": field_domains,
    "actual_updating_copies": copies,
    "other_copies": "PaperRiskEvent.from_bytes's model_copy(deep=True) has no update and only detaches already strictly decoded DATA. Other model_copy calls operate on NativePaperSource, financial inputs or request DTOs, not PaperRiskEvent; no production model_construct event path exists.",
    "real_incoming_boundaries": "All original constructor validators remain exact: closed_bindings/order_bindings/evidence_bindings/origin_bindings and supplied-DATA nested codecs/approval.verify. Persisted/outbox/recovery bytes always use unchanged from_bytes/full strict parser plus exact canonical-byte check. Updating copies introduce only internal already-validated/generated coordinates, never replacement external risk/dispatch/order/evidence/origin input.",
    "wire_equivalence": "All 18 declared values are literal/string/digest/nullable-string/strict-int/tuple-of-int plus constrained empty effects. No Decimal/float/custom model or field serializer/computed field exists; validators return self without field writes. Original JSON roundtrip reconstructs identical values; canonical_bytes(model_dump(mode='json')) therefore yields identical bytes for every genuine valid constructed or described internal copy. Embedded JSON remains unchanged strings; no normalization/tolerance is added.",
    "pydantic": {"source": str(main), "sha256": digest(main_bytes),
                 "contracts": pydantic_contracts,
                 "meaning": "BaseModel.__init__ validates keyword DATA via validate_python. model_copy explicitly does not validate updates; the only two event update producers have field-domain and independent physical checks above. model_dump only serializes current declared values. No new trust flag/context bypass/model_construct is added."},
    "removed_guard": "type(value) is PaperRiskEvent authenticated the already-owned DTO's exact class immediately before redundant JSON revalidation; it protected no Writer/Task/resource/SQL/current financial boundary. Removed only here under existing user §1a; other original real producer and external schema checks held.",
    "test": {"old_node": "test_publish_pending_validates_the_given_event_once",
             "new_node": "test_publish_pending_preserves_validated_bytes_through_full_and_replay",
             "removed": "Only temporary classmethod spy/count, its list and final [1,1] assertion/comment; no forged DATA or replacement tests.",
             "assertions_held": len(new_asserts), "external_raises_held": len(new_raises),
             "proof": "Every original assert except explicit canceled count is AST-exact in original order; both external raises/body exact; actual publisher call args exact once. Same genuine E4 original Writer/FULL/rollback/committed GENESIS/restore scenario, SQL raw/hash/kind/audit and from_bytes canonical/strict-invalid external bytes remain.",
             "real_fixture": "contracts/test_e4_paper.py is exact current source; uses functional setup waits and original physical Writer closure. No product Clock/deadline or acceptance collector change."},
    "contexts": contexts, "static": "static01 GREEN2: AST/Ruff --no-cache via stdin/format/strict mypy; fresh owned canonical cache removed; no product imports/tests or official runtime by author.",
    "acceptance": "Root lightweight functional09cf/market observer retirement and all actual5s/6s/freshness/FULL/recovery/money/Task/OS joins held. Root whole frozen PG/SAME review/genuine changed publisher+Fill/LIFE/native controls pending; all18 phase exits OPEN.",
}
(HERE / "source-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
(HERE / "lesson.txt").write_text(
    "Validate incoming event DATA at strict construction and durable from_bytes; do not JSON-revalidate an already validated frozen DTO to defend against own-program forgery. Before removing such a fence, enumerate actual updating copies and prove each changed internal field's validated/generated domain and retained physical checks. Keep real Writer publication/rollback/audit/hash/recovery and malformed-byte controls; retire mirrored validator-spy counts. Aggregate publish CPU does not prove an isolated saving.\n"
)
files = {}
for path in sorted(HERE.rglob("*")):
    if path.is_file() and path.name != "final-delivery.json":
        files[str(path.resolve())] = {"sha256": digest(path.read_bytes()), "bytes": path.stat().st_size}
manifest = {
    "status": "FROZEN_CACHE_PROPOSAL_STATIC_GREEN_NO_RUNTIME", "base": BASE, "claim": CLAIM,
    "proposed_paths": list(PATHS), "files": files,
    "source_sha256": digest(new), "test_sha256": digest(test_new),
    "patch_sha256": digest((HERE / "candidate.patch").read_bytes()),
    "inverse_sha256": digest((HERE / "inverse.patch").read_bytes()),
    "proof_sha256": digest((HERE / "source-proof.json").read_bytes()),
    "pending": "Root tracked contextual adoption, exact combined whole PG/review/actual genuine publisher+Fill/LIFE/native. No saving or 5s acceptance claim.",
}
(HERE / "final-delivery.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(json.dumps({"path": str(HERE / "final-delivery.json"),
                  "sha256": digest((HERE / "final-delivery.json").read_bytes()),
                  "proof_sha256": manifest["proof_sha256"]}, indent=2))
