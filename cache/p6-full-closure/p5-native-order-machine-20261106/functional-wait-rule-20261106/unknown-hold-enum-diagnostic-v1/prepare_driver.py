from pathlib import Path
import ast,hashlib,json,zipfile
R=Path("C:/Users/NSDAA/CRYPTO");B=R/".cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106";H=B/"unknown-hold-enum-diagnostic-v1";F=H/"FROZEN-1F35CDA8A";O=B/"peer-trigger-data-v1/native-peer-driver-v9-trigger-data";N=H/"unknown-hold-diagnostic-driver"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();m=json.loads((F/"manifest.json").read_text(encoding="utf-8"));assert m["head"]=="1f35cda8a4ecdd81943141e9da17eb79f711cd4f" and len(m["files"])==2149
with zipfile.ZipFile(F/"frozen.zip") as z:
 assert {n for n in z.namelist() if not n.endswith("/")}==set(m["files"])
 for n,h in m["files"].items():assert hashlib.sha256(z.read(n)).hexdigest()==h and sha(F/"source"/n)==h
(F/"producer-inventory.json").write_text(json.dumps({k:m[k] for k in ("head","files","archive_sha256")},indent=2),encoding="utf-8")
N.mkdir(exist_ok=True);tp=m["files"]["tests/unit/adapters/test_gate_face_send_window.py"];inner=(H/"peer_inner_template.py").read_text(encoding="utf-8").replace("673e49be48a0abedf10289229102192175e4413c022ce49553ef3fd25bf0d229",tp);(N/"peer_inner.py").write_text(inner,encoding="utf-8")
raw=(O/"run_peer_checked.py").read_text(encoding="utf-8");constants={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(raw).body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Constant)};binds={O.relative_to(R).as_posix():N.relative_to(R).as_posix(),(B/"peer-trigger-data-v1/FROZEN-7EC07D45B").relative_to(R).as_posix():F.relative_to(R).as_posix(),constants["HEAD"]:m["head"],constants["ZIP_PIN"]:m["archive_sha256"],constants["MANIFEST_PIN"]:sha(F/"producer-inventory.json"),constants["LABEL"]:"P5-E2-UNKNOWN-HOLD-ENUM-DIAG-1F35",constants["TEST_PIN"]:tp,constants["INNER_PIN"]:sha(N/"peer_inner.py")};s=raw
for a,b in binds.items():assert s.count(a)==1;s=s.replace(a,b)
start=s.index("def report_valid(report):");end=s.index("def main():",start);s=s[:start]+'''def report_valid(report):
    return (type(report) is dict
        and set(report)=={"status","test_sha256","scratch_removed","accepted","arm_accepted","image_accepted","phase_accepted"}
        and report["status"]=="UNKNOWN_HOLD_DIAGNOSTIC_RETIREMENT_ONLY"
        and report["test_sha256"]==TEST_PIN and report["scratch_removed"] is True
        and all(report[k] is False for k in ("accepted","arm_accepted","image_accepted","phase_accepted")))


def observation_valid(value):
    return (type(value) is dict and set(value)=={"case","decision","reason_codes"}
        and value["case"]=="unknown_hold" and value["decision"]=="REJECTED"
        and type(value["reason_codes"]) is list and 0<len(value["reason_codes"])<=len(RISK_CODES)
        and all(type(c) is str and c in RISK_CODES for c in value["reason_codes"]))


'''+s[end:]
# Keep the original closed5 declaration as source compatibility preflight; execute no list override.
s=s.replace("    reports = []\n", "    reports = []\n    observations = []\n")
needle="        if line.startswith(\"{\"):\n";replacement='''        if line.startswith("NATIVE_PEER_RISK_ENUM "):
            try:
                observations.append(json.loads(line[len("NATIVE_PEER_RISK_ENUM "):]))
            except ValueError:
                observations.append(None)
        if line.startswith("{"):
''';assert s.count(needle)==1;s=s.replace(needle,replacement)
s=s.replace('value.get("status") == "NATIVE_ORDER_MACHINE_PEER_DATA_ONLY_PASS"','value.get("status") == "UNKNOWN_HOLD_DIAGNOSTIC_RETIREMENT_ONLY"');s=s.replace('(completed.exit_code == 0)','(completed.exit_code == 1)')
old='''        and all(
            (
                type(step.get("exit")) is int and step["exit"] == 0
                for step in native["steps"].values()
            )
        )''';new='''        and all(type(native["steps"][name].get("exit")) is int and native["steps"][name]["exit"] == expected
                for name,expected in (("snapshot",0),("install",0),("run",1)))''';assert old in s;s=s.replace(old,new)
s=s.replace('        and report_valid(reports[0])','        and report_valid(reports[0])\n        and len(observations)==1 and observation_valid(observations[0])\n        and "assert answered.answer.approval is not None" in raw.read_text(encoding="utf-8")\n        and "\\nAssertionError\\n" in raw.read_text(encoding="utf-8")')
s=s.replace('state="QUALIFIED_NATIVE_PEER_DATA_ONLY" if qualified else "RED_OR_UNQUALIFIED"','state="DIAGNOSTIC_ONLY_OBSERVED_ENUM_REFUSAL" if qualified else "DIAGNOSTIC_UNQUALIFIED"').replace('        qualified=qualified,','        qualified=False,\n        diagnostic_observation_qualified=qualified,\n        observations=observations,')
# Derive the finite enum catalogue from captured source AST only, without imports or evaluation.
def members(path,cls):
 node=next(n for n in ast.parse((F/"source"/path).read_bytes()).body if isinstance(n,ast.ClassDef) and n.name==cls)
 return {n.targets[0].id:n.value for n in node.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name)}
market=members("src/trader_domain/market_quality.py","NoTradeCode");risk=members("src/trader_domain/risk_codes.py","RiskCode");codes=[]
for name,v in risk.items():
 if isinstance(v,ast.Constant):assert type(v.value) is str;codes.append(v.value)
 else:
  assert isinstance(v,ast.Attribute) and v.attr=="value" and isinstance(v.value,ast.Attribute) and isinstance(v.value.value,ast.Name) and v.value.value.id=="NoTradeCode"
  value=market[v.value.attr];assert isinstance(value,ast.Constant) and type(value.value) is str;codes.append(value.value)
s=s.replace('def report_valid(report):','RISK_CODES = frozenset('+repr(tuple(codes))+')\n\n\ndef report_valid(report):',1)
ast.parse(s);ast.parse(inner);(N/"run_unknown_hold_checked.py").write_text(s,encoding="utf-8")
# Reuse every original source/image/docker helper byte-for-byte. New behavior is fixed diagnostic selection/judge only.
a=ast.parse(raw);c=ast.parse(s);oldnodes={n.name:n for n in a.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};newnodes={n.name:n for n in c.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};held=[]
for name,n in oldnodes.items():
 if name not in ("report_valid","main"):assert ast.dump(n)==ast.dump(newnodes[name]);held.append(name)
ready={"status":"DIAGNOSTIC_SOURCE_DRIVER_REVIEW_READY_NATIVE_UNRUN","head":m["head"],"files":2149,"frozen":str(F),"zip_sha256":m["archive_sha256"],"normal_inventory_sha256":sha(F/"producer-inventory.json"),"driver_sha256":sha(N/"run_unknown_hold_checked.py"),"inner_sha256":sha(N/"peer_inner.py"),"helpers_AST_exact":held,"code_enum_count":len(codes),"source_logging_proof_sha256":sha(H/"AST_PROOF.json"),"native_scope":"UNKNOWN_HOLD_DIAGNOSTIC_ONLY. Original assertion MUSTfail; snapshot/install0/run1 plus exactenum+retirement+guards only. All acceptanceflagsfalse.","command":["C:/Python314/python.exe","-I",str(N/"run_unknown_hold_checked.py")],"binds":binds};(H/"SOURCE_READY.json").write_text(json.dumps(ready,indent=2),encoding="utf-8");(H/"SOURCE_FREEZE.json").write_text(json.dumps({str(p.relative_to(H)):sha(p) for p in [H/"SOURCE_READY.json",H/"AST_PROOF.json",N/"run_unknown_hold_checked.py",N/"peer_inner.py"]},indent=2),encoding="utf-8");print(json.dumps({"ready":sha(H/"SOURCE_READY.json"),"freeze":sha(H/"SOURCE_FREEZE.json"),**ready},indent=2))
