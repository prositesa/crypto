"""AST/raw-byte author proof only; no project/test import, build, archive or native run."""
import ast
import base64
import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-native-release-facts"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "native-release-root-control-source3-author-v1"
C = E / "checkpoint-005-final-source3"
source3 = ["scripts/linux_gate.py", "scripts/linux_si9_root_control.py",
           "tests/unit/scaffold/test_linux_gate_router.py"]
docs2 = ["AGENTS.md", "docs/spec/mistakes-ledger.md"]
sha = lambda value: hashlib.sha256(value).hexdigest()


def document(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def git(*arguments):
    return subprocess.run(["git", *arguments], cwd=W, check=True, capture_output=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout


def parts(data):
    text = data.decode("utf-8")
    lines = text.splitlines(keepends=True)
    tree = ast.parse(text)
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            start = min([node.lineno, *[x.lineno for x in node.decorator_list]])
            result[node.name] = "".join(lines[start - 1:node.end_lineno])
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            result[node.target.id] = "".join(lines[node.lineno - 1:node.end_lineno])
    return tree, result


before = {name: (E / "checkpoint-000-before-source3" / name).read_bytes() for name in source3}
current = {name: (W / name).read_bytes() for name in source3 + docs2}
trees, old_parts, new_parts = {}, {}, {}
for name in source3:
    _tree, old_parts[name] = parts(before[name])
    trees[name], new_parts[name] = parts(current[name])
changed = {name: sorted(key for key in old_parts[name] if old_parts[name][key] != new_parts[name][key])
           for name in source3}
new = {name: sorted(set(new_parts[name]) - set(old_parts[name])) for name in source3}

# Finite whole-module inverse: remove only declared added blocks/constants, restore declared
# old owning definitions/constants; the resulting bytes must equal the immutable original.
inverse = current[source3[0]].decode("utf-8")
for start, end in [
    ("def _release_prefix_absence(", "def _root_role_uncertain("),
    ("_PUBLIC_SOURCE_FILE_LIMIT: Final", "def _role_host_artifact("),
    ("def _release_prepare_courier(", "_ROOT_ROLE_MKRUN: Final"),
    ("def _root_role_case(", "def router_role_inner_main("),
    ("def _release_child_findings(", "def router_findings("),
]:
    a, b = inverse.index(start), inverse.index(end, inverse.index(start))
    inverse = inverse[:a] + inverse[b:]
for key in ("RELEASE_NATIVE_CASE", "RELEASE_MIN_EPOCH", "RELEASE_MAX_EPOCH"):
    inverse = inverse.replace(new_parts[source3[0]][key], "", 1)
for key in changed[source3[0]]:
    assert new_parts[source3[0]][key] in inverse, ("gate inverse definition missing", key)
    inverse = inverse.replace(new_parts[source3[0]][key], old_parts[source3[0]][key], 1)
assert inverse.encode("utf-8") == before[source3[0]], "GATE_WHOLE_BYTE_INVERSE"

inverse = current[source3[1]].decode("utf-8")
a, b = inverse.index('RELEASE_CASE = "release-native-observe-hold"'), inverse.index("def _child(")
inverse = inverse[:a] + inverse[b:]
for line in ("import io\n", "import tarfile\n", "import tomllib\n", "from types import ModuleType\n"):
    inverse = inverse.replace(line, "", 1)
inverse = inverse.replace("from typing import Any, Protocol, cast", "from typing import Any, cast", 1)
for key in changed[source3[1]]:
    inverse = inverse.replace(new_parts[source3[1]][key], old_parts[source3[1]][key], 1)
assert inverse.encode("utf-8") == before[source3[1]], "ROOT_CONTROL_WHOLE_BYTE_INVERSE"

assert changed[source3[2]] == ["_host_reader_git_data"], changed[source3[2]]
inverse = current[source3[2]].decode("utf-8").replace(
    new_parts[source3[2]]["_host_reader_git_data"], old_parts[source3[2]]["_host_reader_git_data"], 1)
assert inverse.startswith(before[source3[2]].decode("utf-8")), "ORIGINAL_SCAFFOLD_PREFIX_INVERSE"
for name in docs2:
    original = (E / "checkpoint-doc2-before-lessons" / name).read_bytes()
    assert current[name].startswith(original), ("DOC2_NOT_APPEND_ONLY", name)

claim = document(B / "native-release-root-control-source3-claim-v1/CLAIM.json")
assert all(sha((R / name).read_bytes()) == pin for name, pin in claim["effective5"].items())
product9 = document(E / "CURRENT_BEFORE_PRODUCT9_PINS.json")["product9"]
assert all(sha((W / name).read_bytes()) == pin for name, pin in product9.items())
static = document(E / "static-008-final-source3/RESULT.json")
data = document(E / "data-007-final-source3/RESULT.json")
pins3 = {name: sha(current[name]) for name in source3}
assert static["source3"] == data["source3"] == pins3
assert all(check["exit"] == 0 for check in static["checks"]) and data["passed"] == 50


def literal(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, (ast.Tuple, ast.List)):
        values = [literal(x) for x in node.elts]
        return tuple(values) if isinstance(node, ast.Tuple) else values
    if isinstance(node, ast.Dict):
        return {literal(k): literal(v) for k, v in zip(node.keys, node.values, strict=True)}
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mult)):
        a, b = literal(node.left), literal(node.right)
        result = a + b if isinstance(node.op, ast.Add) else a * b
        assert not isinstance(result, (str, bytes, list, tuple)) or len(result) <= 65536
        return result
    raise ValueError("UNSUPPORTED_LITERAL " + ast.dump(node))


def encoded(value):
    if isinstance(value, bytes):
        return {"bytes_base64": base64.b64encode(value).decode("ascii")}
    if isinstance(value, (list, tuple)):
        return [encoded(x) for x in value]
    if isinstance(value, dict):
        return {str(k): encoded(v) for k, v in value.items()}
    return value


selectors, census = [], []
for node in trees[source3[2]].body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
        continue
    for mark in node.decorator_list:
        if isinstance(mark, ast.Call) and isinstance(mark.func, ast.Attribute) and mark.func.attr == "parametrize":
            names = literal(mark.args[0])
            assert "request" not in ([x.strip() for x in names.split(",")] if isinstance(names, str) else names)
    if node.name not in new[source3[2]]:
        continue
    selector = source3[2] + "::" + node.name
    count, parameters = 1, []
    for mark in node.decorator_list:
        if isinstance(mark, ast.Call) and isinstance(mark.func, ast.Attribute) and mark.func.attr == "parametrize":
            values = literal(mark.args[1])
            count *= len(values)
            parameters.append({"names": literal(mark.args[0]), "values": encoded(values),
                               "explicit_ids": [encoded(literal(k.value)) for k in mark.keywords if k.arg == "ids"]})
    selectors.append(selector)
    census.append({"selector": selector, "literal_cases": count, "parameters": parameters})

importers = ["tests/unit/scaffold/test_linux_gate.py", "tests/unit/scaffold/test_linux_gate_serial.py",
             "tests/unit/scaffold/test_linux_gate_router.py", "tests/unit/scaffold/test_linux_si9_root_control.py",
             "tests/unit/scaffold/test_root_namespace_view.py", "tests/safebox/gate/test_si5c_system.py"]
consumer_pins = {name: sha((W / name).read_bytes()) for name in importers}
baseline = document(B / "native-release-source10-current-pregate-v1/BEFORE.json")
assert len(baseline["files"]) == 2546
metadata_raw = git("ls-files", "--stage", "-z")
metadata = {}
denied_metadata = []
for row in metadata_raw.rstrip(b"\0").split(b"\0"):
    fields, raw_name = row.split(b"\t", 1)
    mode, oid, stage = fields.decode("ascii").split(" ")
    name = raw_name.decode("utf-8")
    assert mode in {"100644", "100755"} and stage == "0"
    # Names/OIDs only: refuse before constructing/statting/reading any protected filesystem path.
    assert name != "deploy/router/bootstrap.toml", "PROTECTED_NAME_METADATA_STOP"
    if oid == "007735c8c2f6a76bc7e5788597dbf8b32228b47f":
        denied_metadata.append({"name": name, "mode": mode, "oid": oid, "status": "UNREAD_UNQUALIFIED_DENIED_OID", "sha256": None})
    metadata[name] = {"mode": mode, "index_oid": oid}
assert set(metadata) == set(baseline["files"])
allowed = set(source3 + docs2 + ["docs/HANDOFF.md"])
assert set(git("diff", "--name-only", "65cf846ff8d953ec838b6e84f4109b7cd9662c36").decode("utf-8").splitlines()) <= allowed
assert all(row["index_oid"] == baseline["files"][name]["git_blob"]
           for name, row in metadata.items() if name not in allowed)

public_inputs = ["requirements.lock", "requirements-dev.lock", "pyproject.toml",
                 "scripts/deploy/build_bundle.py", "scripts/deploy/build_sbox_bootstrap.py",
                 "scripts/deploy/build_image_context.py", "deploy/router/release_manifest.py",
                 "deploy/router/supervisor.py", "deploy/router/supervisor_image.py",
                 "deploy/router/trader_release.py", "deploy/router/Dockerfile",
                 "deps/locks/safebox.lock", "src/trader/adapters/binance/trade_endpoints.py",
                 "src/trader/adapters/bybit/trade_endpoints.py", "src/trader/adapters/okx/trade_endpoints.py"]
input_pins = {name: sha((W / name).read_bytes()) for name in public_inputs}
proof = {
    "status": "SOURCE3_DOC2_CODE_STATIC_DATA_COMPLETE_REVIEW_OPEN_CURRENT_NATIVE_COHORT_HOLD",
    "source3": pins3, "docs2": {name: sha(current[name]) for name in docs2},
    "full_metadata_count": len(metadata), "admitted_count": len(metadata)-len(denied_metadata),
    "denied_metadata_ONLY": denied_metadata,
    "current_native_cohort_input_debt": "Original context producer requires public bootstrap.example.toml, currently denied by trustedOID007735. No body/stat/hash/copy/archive; new case refuses before blobs/build. Original owner must qualify a lawful current public template/input or verify deny-evidence correction outside3; no whitelist or invented input. Native/current cohort NOT_READY.",
    "changed_original_owning_definitions_constants": changed, "added_owning_definitions_constants": new,
    "whole_gate_inverse_exact": True, "whole_root_control_inverse_exact": True,
    "original_scaffold_byte_prefix_inverse_exact_except_fixture": True,
    "original_test_bodies_decorators_oracles_unchanged": True,
    "original_old_writer_bytes_exact": old_parts[source3[0]]["write_pack"] == new_parts[source3[0]]["write_pack"],
    "original_32MiB_OwnedPrefix_bytes_exact": old_parts[source3[1]]["_OwnedPrefix"] == new_parts[source3[1]]["_OwnedPrefix"],
    "doc2_append_only": True, "effective5": claim["effective5"], "product9_current_source10_pins_held": product9,
    "public_producer_input_pins": input_pins, "direct_script_importers": consumer_pins,
    "importer_effect": "New closed choice and stdlib-only declarations; other helpers/RouterParts/default floors held. Existing host-reader fake Git fixture gains complete metadata/OID closure, all old test bodies fixed. Importer/architecture/current scope is UNRUN and needs original affected gate qualification; no155 replay.",
    "new_pytest_functions": len(selectors), "new_literal_cases": sum(x["literal_cases"] for x in census),
    "pytest": "ALL_UNRUN; literal functions/names/parameters AST validated, pytest still judges dynamic IDs/collection",
    "static_sha256": sha((E / "static-008-final-source3/RESULT.json").read_bytes()),
    "data50_sha256": sha((E / "data-007-final-source3/RESULT.json").read_bytes()),
    "historical_stage1": {"head": "e8829340c534ccafbe317faf34e0bff22377627f", "CP": "ce08a33be346b6217ccdcecd06ce48816f5caed356f9e1a41ae6a4c17ef78cc0", "DATA20": "BOUNDED_ONLY", "review_OPEN2": "84b5909a735ef0ba3b41a95591b6517548bebd44183bf8e0f859fd3e649366e9", "retagged": False},
    "child_API_audit": {"frozen005_review": "14719aac9baf69068b4cf88a450478b8584d3a483f46702267677ebd61e19c55", "before_OPEN2": ["Root dev-lock/backend identity only child-enforced", "aggregate input limit checked after materialization"], "after_author_disposition": ["_release_backend actual original lock parser at both child+Root qualifier; source-controlled metadata + new causal tests", "complete closed source/lock wheel-name/count inventory then remaining aggregate cap passed into fstat pre-read guard for each member/bundle; new actual-copy-route small DATA control"], "independent_re_review": "OPEN"},
    "open1_after": "Both old/all-public and new/filtered entry paths use admitted immutable OIDs -> fresh public-only snapshot -> unchanged write_pack/venv_key(snapshot); final immutable source recapture. No mutable ROOT content fallback. Windows artifact helper independently seals all-public metadata and loads admitted OIDs before helper import.",
    "open2_after": "Actual metadata loader supplies finite trusted opaque deny OID from8845e821/26720f94 and unions all current refused-name OIDs; actual loader alias-only control passes with no forbidden body provided or queried.",
    "native_preflight_debt": "Actual pre-existing /scratch Root-owned nonwritable ancestry, target aarch64/glibc2.41/CP3148, backend/locked wheel availability, all real Root/UID/caps/pidfd/FD/owned cleanup/native context/interpreter/current bundle/partialHOLD are UNPROVEN. Old/data-s design remains historical UNQUALIFIED. No native build/network/SSH/Root window granted.",
    "limits": "Original Root courier/source0700; new nonce parent0755/spot1000:0700 under pre-existing Root scratch, no global base mutation. Fixed readonly source5/publicpack6 only, timer3 closed pre-drop/groups0/caps0/NNP1; one180s controller and one2s containment. Original declared TEST ranges0/0 never observed schemas, actual None/HOLD only. Exact qualified bundle512/member128 leaves only, other leaves and old purposes32; no caller/prefix-wide limit.",
    "all_native_runtime": "ALL_UNRUN", "full_L10_Phase6": "OPEN",
}
write(E / "SOURCE3_FINAL_PROOF.json", proof)
write(E / "SOURCE3_SELECTORS.json", selectors)
write(E / "SOURCE3_CENSUS.json", census)
write(E / "SOURCE3_PUBLIC_ORIGINAL_INPUT_PINS.json", input_pins)
write(E / "SOURCE3_IMPORTERS.json", {"pins": consumer_pins, "qualification": proof["importer_effect"]})
C.mkdir(exist_ok=False)
for name, data_bytes in current.items():
    path = C / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data_bytes)
for name in public_inputs:
    path = C / "public-original-inputs" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((W / name).read_bytes())
checkpoint = {"at": datetime.now(UTC).isoformat(), "status": proof["status"], "source3": pins3,
              "docs2": proof["docs2"], "original_public_inputs": input_pins, "effective5": claim["effective5"],
              "proof_sha256": sha((E / "SOURCE3_FINAL_PROOF.json").read_bytes()),
              "selectors_sha256": sha((E / "SOURCE3_SELECTORS.json").read_bytes()),
              "census_sha256": sha((E / "SOURCE3_CENSUS.json").read_bytes()),
              "static_sha256": proof["static_sha256"], "data50_sha256": proof["data50_sha256"],
              "new_functions": len(selectors), "literal_cases": proof["new_literal_cases"],
              "runtime": "ALL_UNRUN", "integrated_review": "OPEN", "all_public_inputs": "PUBLIC_INPUT_MANIFEST.json follows final HANDOFF bytes; fullmetadata2546/admitted2545, denied template row UNREAD_UNQUALIFIED/no borrowed SHA. Unchanged admitted OID/SHA reused from source10 original PGf4b99, six changed current public rows bound separately. Current native cohort HOLD missing required public template; no native/whole gate result."}
write(C / "CHECKPOINT.json", checkpoint)
print(json.dumps({"checkpoint_sha256": sha((C / "CHECKPOINT.json").read_bytes()),
                  "proof_sha256": checkpoint["proof_sha256"], "source3": pins3, "docs2": proof["docs2"],
                  "new_functions": len(selectors), "literal_cases": proof["new_literal_cases"],
                  "changed": changed}, ensure_ascii=False))
