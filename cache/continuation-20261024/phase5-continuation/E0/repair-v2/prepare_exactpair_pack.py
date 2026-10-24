"""Cache-only seal of the five original E0 faults on the committed exact-pair tree."""
from pathlib import Path
import ast
import hashlib
import json
import tomllib

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/continuation-20261024/phase5-continuation/E0/repair-v2/exactpair-mutations"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P5-E0-EXACTPAIR"
PROPOSAL = ROOT / ".cache/continuation-20261024/phase5-continuation/E0/repair-v2/mutation-proposal-r2.json"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def save(path, value):
    with path.open("xb") as stream:
        stream.write((json.dumps(value, indent=2, sort_keys=True) + "\n").encode("ascii"))

manifest_raw = (ARCHIVE / "manifest.json").read_bytes()
manifest = json.loads(manifest_raw)
assert manifest["head"] == "e1b4e89e7473f73a7b13d713ff74c683528c0412"
assert manifest["archive_sha256"] == "a993d143d92eb6656d379bb1399a4c8509ea5f5f902055bbfb1b4ecb07d4782d"
original_raw = PROPOSAL.read_bytes()
original = json.loads(original_raw)
assert len(original["mutations"]) == 5
rows = []
for index, source_row in enumerate(original["mutations"]):
    row = dict(source_row)
    raw = (ARCHIVE / "source" / row["path"]).read_bytes()
    assert sha(raw) == row["base_sha256"] == manifest["files"][row["path"]]
    app = row["application"]
    text = raw.decode("utf-8")
    assert app["scope"] is None and text.count(app["old"]) == 1
    changed = text.replace(app["old"], app["new"], 1).encode("utf-8")
    assert sha(changed) == row["candidate_mutant_sha256"]
    if row["path"].endswith(".py"):
        ast.parse(changed, filename=row["path"])
    elif row["path"].endswith(".toml"):
        tomllib.loads(changed.decode("utf-8"))
    for selector in row["primary_nodes"]:
        rel, function = selector.split("::", 1)
        function = function.split("[", 1)[0]
        test_raw = (ARCHIVE / "source" / rel).read_bytes()
        assert sha(test_raw) == manifest["files"][rel]
        tree = ast.parse(test_raw)
        assert any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function for node in tree.body)
    row.update(status="READY", description=row["original_plan_payload_mapping"],
               disposition="Original E0 obligation; prepared source-only. Fresh native baseline, named call assertion, restored green and manual review required; no H4 own-credit.",
               origin={"task":"P5-E0", "id":row["id"], "catalogue":str(PROPOSAL), "sha256":sha(original_raw), "row_index":index},
               recheck_restored=True)
    rows.append(row)

OUT.mkdir(parents=True, exist_ok=False)
pack = {"schema":"h4-pack-v1", "pack_id":"P5-E0-EXACTPAIR", "source_head":manifest["head"],
        "source_manifest_sha256":sha(manifest_raw), "source_archive_sha256":manifest["archive_sha256"],
        "mutations":rows, "scope":"P5 E0 original five obligations; strict unchanged H4 driver reuse only, zero H4 own mutation credit."}
save(OUT / "catalogue.json", pack)
one = ARCHIVE / "P5-E0-EXACTPAIR-ONE"
result = json.loads((one / "result.json").read_bytes())
assert result["exit"] == 0 and result["source_unchanged"]
save(OUT / "preparation.json", {"status":"NORMALIZED_NOT_NATIVE_EXECUTED", "source_head":manifest["head"],
    "source_files":len(manifest["files"]), "manifest_sha256":sha(manifest_raw),
    "catalogue_sha256":sha((OUT / "catalogue.json").read_bytes()),
    "proposal_sha256":sha(original_raw), "failed_node_recheck":{"result":str(one / "result.json"), "sha256":sha((one / "result.json").read_bytes()), "native_passed":1, "source_unchanged":True},
    "reused_repair2_passes":28, "preserved_original_baseline":{"passed":321,"failed":7},
    "native_mutant_runs":0, "credit":0})
print(json.dumps({"catalogue":str(OUT / "catalogue.json"),"catalogue_sha256":sha((OUT / "catalogue.json").read_bytes()),"manifest_sha256":sha(manifest_raw),"status":"NORMALIZED_NOT_EXECUTED"}))
