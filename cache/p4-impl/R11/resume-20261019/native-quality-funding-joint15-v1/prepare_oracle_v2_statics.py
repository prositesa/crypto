"""Cache-only oracle formatting and statics; never product imports or tests."""
import ast
from collections import Counter
from copy import deepcopy
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
OLD = HERE / "test-oracle-repair-v1"
OUT = HERE / "test-oracle-repair-v2"
TARGET = "tests/unit/binance_market/test_coin_m_funding_history.py"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
digest = lambda b: hashlib.sha256(b).hexdigest()
load = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n, include_attributes=False)
assert not OUT.exists()
assert sha(OLD/"packet.json") == "5ccd4fa6d1643a5e1c136f04bfeb5ad261fa6d1a832a0790599b36d0f6a63ec8"
old = load(OLD/"packet.json")
original = (ROOT/TARGET).read_bytes()
assert digest(original) == old["preimage_sha256"] == "7109a7b4952a83848cc111fe9493efe2ecb1622de17692b8955cb1931e4693eb"
v1 = (ROOT/old["candidate"]).read_bytes()
assert digest(v1) == "b037cacc0fea32a542ec89cd9ea838e0cf122cdf5322809c49d94c7df4edce33"
assert all(sha(ROOT/n)==d for n,d in old["source14_unchanged_selective_pins_now"].items())
OUT.mkdir()
(OUT/"statics").mkdir()
tools = []
def run(name, command, payload=None, cwd=ROOT):
    result = subprocess.run(command, input=payload, cwd=cwd, capture_output=True, timeout=300)
    row = {"name":name,"command":command,"cwd":str(cwd),"input_sha256":digest(payload) if payload is not None else None,"exit":result.returncode}
    for channel in ("stdout","stderr"):
        path = OUT/"statics"/(name+"."+channel)
        path.write_bytes(getattr(result,channel))
        row[channel] = path.relative_to(OUT).as_posix()
        row[channel+"_sha256"] = sha(path)
    tools.append(row)
    return result
ruff = str(ROOT/".venv/Scripts/ruff.exe")
formatted = run("ruff-format-operation",[ruff,"format","--no-cache","--stdin-filename",TARGET,"-"],v1)
assert formatted.returncode == 0
v2 = formatted.stdout
assert dump(ast.parse(v1)) == dump(ast.parse(v2))
candidate = OUT/"candidate"/TARGET
candidate.parent.mkdir(parents=True)
candidate.write_bytes(v2)
print(json.dumps({"phase":"FORMATTED_CANDIDATE","candidate_sha256":digest(v2),"bytes_changed":v1!=v2}),flush=True)
for name,flags in (("ruff-check",["check"]),("ruff-format-check",["format","--check"])):
    result = run(name,[ruff,*flags,"--no-cache","--stdin-filename",TARGET,"-"],v2)
    assert result.returncode == 0
basefile = HERE.parent/"coin-m-funding-history-v1/mypy-v6-final/receipt.json"
base = load(basefile)
assert len(base["pins"]) == 153
native4 = {
 "src/trader_domain/market_source.py":"347589cf82e35a2c18e75064168a4afdb95fc3d571329e1966d0963376111c6b",
 "src/trader/risk/market_source.py":"1efbf77070e2b1d80aacd2375ced8061f153ba3b6cb6336428628a90ee7272ef",
 "src/trader/admin/ctl/market_source.py":"e7014c4dffbab170e8f3daad178fd9633badc8910779ec10ade43e08841771db",
 "src/trader/marketdata/publisher.py":"c71dae3eaee5c3ab659758811c28467aa222652f0851576279f919590fab8369"}
closure = OUT/"closure"
closure_pins,changed = {},{}
for name,row in base["pins"].items():
    actual = (ROOT/name).read_bytes()
    h = digest(actual)
    if h != row["sha256"]:
        assert native4[name] == h
        changed[name] = {"old_static":row["sha256"],"current_adopted15":h}
    data = v2 if name == TARGET else actual
    dest = closure/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(data)
    closure_pins[name] = {"sha256":digest(data),"actual_before_sha256":h,"candidate_overlay":name==TARGET}
assert set(changed) == set(native4)
config = (ROOT/"pyproject.toml").read_bytes()
(closure/"pyproject.toml").write_bytes(config)
command = [str(ROOT/".venv/Scripts/python.exe"),"-I","-B","-m","mypy","--strict","--follow-imports=silent","--cache-dir",str(OUT/"mypy-cache"),TARGET]
strict = run("mypy-strict-changed-test",command,cwd=closure)
assert strict.returncode == 0
for name,row in closure_pins.items():
    assert sha(closure/name)==row["sha256"] and sha(ROOT/name)==row["actual_before_sha256"]
assert (ROOT/TARGET).read_bytes()==original and candidate.read_bytes()==v2
assert sha(ROOT/"pyproject.toml")==digest(config)
assert all(sha(ROOT/n)==d for n,d in old["source14_unchanged_selective_pins_now"].items())
proof1 = load(OLD/"inverse-ast-and-byte-proof.json")
inverse = {row["new"]:row["old"] for row in proof1["changes"]}
normalized = deepcopy(ast.parse(v2))
matches = []
for node in ast.walk(normalized):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=="pytest" and node.func.attr=="raises":
        for keyword in node.keywords:
            if keyword.arg=="match" and isinstance(keyword.value,ast.Constant) and keyword.value.value in inverse:
                matches.append(keyword.value.value)
                keyword.value.value = inverse[keyword.value.value]
assert len(matches)==5 and Counter(matches)==Counter(row["new"] for row in proof1["changes"])
assert dump(normalized)==dump(ast.parse(original))
assert Counter(dump(n) for n in ast.walk(ast.parse(v2)) if isinstance(n,ast.Assert))==Counter(dump(n) for n in ast.walk(ast.parse(original)) if isinstance(n,ast.Assert))
proof = {"status":"FORMAT_ONLY_V1_TO_V2_PLUS_EXACT_FIVE_MATCH_CONSTANT_INVERSE","original_sha256":digest(original),"v1_sha256":digest(v1),"v2_sha256":digest(v2),"v1_to_v2_whole_AST_exact":True,"five_constant_inverse_whole_AST_to_original_exact":True,"all_assertions_decorators_parameter_cases_exact":True,"changes":proof1["changes"],"v1_proof_sha256":sha(OLD/"inverse-ast-and-byte-proof.json")}
(OUT/"inverse-ast-proof.json").write_text(json.dumps(proof,indent=2)+"\n")
for name,a,b in (("v1-to-v2-format-only.diff",v1,v2),("original-to-v2-five-literals-and-format.diff",original,v2)):
    text = "".join(difflib.unified_diff(a.decode().splitlines(True),b.decode().splitlines(True),fromfile="before/"+TARGET,tofile="after/"+TARGET))
    (OUT/name).write_text(text,encoding="utf-8",newline="")
for name in ("exact-seven-failed-node-selectors.json","exact-seven-failed-node-selectors.txt"):
    (OUT/name).write_bytes((OLD/name).read_bytes())
receipt = {"status":"CACHE_CHANGED_TEST_FORMAT_AND_STATICS_ALL_EXIT0","target":TARGET,"candidate_sha256":digest(v2),"tools":tools,"closure153_pins":closure_pins,"original_closure_receipt_sha256":sha(basefile),"native4_updates_to_actual_adopted15":changed,"pyproject_sha256":digest(config),"strict_scope":"changed test only; --strict --follow-imports=silent; same153 allowed paths with current adopted15 bytes and one candidate overlay","other14_actual_source_unchanged":True,"functional_product_import_or_collect_or_pytest":False,"helper_sha256":sha(Path(__file__))}
(OUT/"statics-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
packet = {"status":"CACHE_V2_FORMATTED_EXACT_ORACLE_REPAIR_STATICS_CLEAR","target":TARGET,"candidate":candidate.relative_to(ROOT).as_posix(),"candidate_sha256":digest(v2),"preimage_sha256":digest(original),"v1_packet_sha256":sha(OLD/"packet.json"),"statics_receipt_sha256":sha(OUT/"statics-receipt.json"),"proof_sha256":sha(OUT/"inverse-ast-proof.json"),"exact_seven_selectors":old["exact_failed_cases7"],"source14_unchanged_selective_pins_now":old["source14_unchanged_selective_pins_now"],"raw_RED_pins":old["raw_RED_pins"],"evidence_pins":{p.relative_to(OUT).as_posix():sha(p) for p in OUT.rglob("*") if p.is_file() and "mypy-cache" not in p.parts},"tool_exits":{x["name"]:x["exit"] for x in tools},"actual_write":False,"functional_execution":False,"RED_reclassified":False,"whole_or_component_acceptance":False,"helper_sha256":sha(Path(__file__))}
packetfile = OUT/"packet.json"
packetfile.write_text(json.dumps(packet,indent=2)+"\n")
print(json.dumps({"packet":packetfile.relative_to(ROOT).as_posix(),"packet_sha256":sha(packetfile),"candidate_sha256":digest(v2),"tool_exits":packet["tool_exits"]}))
