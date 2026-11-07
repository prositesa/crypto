import ast,hashlib,json,pathlib,subprocess
q=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/actual-loader-checkpoint")
def funcs(raw):
 out={}
 def walk(nodes,p=""):
  for n in nodes:
   if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):out[p+n.name]=ast.dump(n,include_attributes=False)
   elif isinstance(n,ast.ClassDef):walk(n.body,p+n.name+".")
 walk(ast.parse(raw).body);return out
def old(path,head="f1d34c0b6e1a7f74a5f9023a36fa4939ed4d618e"):return funcs(subprocess.check_output(["git","show",head+":"+path]).decode("utf-8"))
paths=["src/trader_domain/paper_config.py","src/trader/sys/service/paper_configuration.py","src/trader/sys/service/paper_runtime.py","tests/unit/service/test_paper_configuration.py","tests/unit/service/test_paper_runtime.py"]
proof={}
for p in ["src/trader_domain/paper_config.py","src/trader/sys/service/paper_runtime.py","tests/unit/service/test_paper_runtime.py"]:
 before=old(p);after=funcs(pathlib.Path(p).read_text(encoding="utf-8"));changed=[n for n,v in before.items() if after.get(n)!=v]
 allowed=["NativePaperRuntime.__init__","NativePaperRuntime.require_current_metadata","NativePaperRuntime.start","NativePaperRuntime._withdraw"] if p.endswith("/paper_runtime.py") else []
 assert set(changed)<=set(allowed),(p,changed)
 proof[p]={"original_function_count":len(before),"changed_original_nodes":changed,"all_other_original_nodes_exact":True}
checks=json.loads((q/"CURRENT_CHECKS.json").read_text(encoding="utf-8"))
assert len(checks["checks"])==4 and all(c["exit_code"]==0 for c in checks["checks"])
cases=0
for p in paths[3:]:
 before=old(p) if p.endswith("test_paper_runtime.py") else {}
 for n in ast.parse(pathlib.Path(p).read_text(encoding="utf-8")).body:
  if not isinstance(n,ast.FunctionDef) or not n.name.startswith("test_") or n.name in before:continue
  count=1
  for d in n.decorator_list:
   if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":
    assert "request" not in ast.literal_eval(d.args[0]).replace(" ","").split(",")
    count*=len(ast.literal_eval(d.args[1]))
  cases+=count
assert cases==20,cases
proof.update({"head_before_checkpoint":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":{p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest() for p in paths},"checks":checks,"new20_UNRUN":True,"frozen_f1d77_UNRUN":True,"native":False,"status":"SOURCE_WIP_ACTUAL_LOADER_CONSUMED_ACTIVE_PUBLICATION_NOT_IMPLEMENTED","new_codec_correction":"Generic TypeAdapter would lose original untagged union leaf types and persist derived floats. NEW explicit finite-key inputs use original _risk_value/_LIMIT_FROM_VALUES/_METHOD_FROM_VALUES/_risk_controls_from_values; clock float preserves exact hex, original algorithms/legacy formats unchanged.","legacy_behavior_debt":"Four Runtime nodes intentionally extend Store-open branch/current origin/late withdrawal; original direct-Paper path remains, all old tests exact. Real controls/native and integrated review required.","retained_failures":["Source-only Ruff import/complexity/new-test waiting style prep failures, corrected before dispatch","Empty apply_patch/mismatched hunk attempts changed no source","Generic codec pre-native design flaw preserved in8c9, corrected now; no behavioral/native acceptance was recorded"]})
(q/"SOURCE_PROOF.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
hf=pathlib.Path("docs/HANDOFF.md").read_text(encoding="utf-8")
hf=hf.replace("## Now\n\n","## Now\n\nUID actual native configuration loader is now CONSUMED in the genuine Store-open Runtime startup path under RootA disposition, SAME original RetainedJob. Original public open_paper_repository is invoked once; closed result registry retains exact returned Paper/Writer/Store, copied Runtime cannot donate origin. Actual Core paired loan captures full audit/history +generation before/after, ORIGINAL LOADED compiler/complete origins once, no Memory materialization or second pool. Pending/cancel/late-open are retained before original restore and physical reap. NEW native codec was corrected pre-native: finite original risk compiler inputs reconstruct through original functions, no untagged-union type loss/derived EWMA float; original clock fraction retains exact float hex. Current6 statics/import32 PASS; all original Domain and whole-test nodes exact, four declared Runtime nodes extended only; new20 (16DATA+4real Store controls) UNRUN alongside frozenf1d77. ACTIVE native owner/work/FULL receipt/Collector+StageA/publication association remains unfinished, no factory/S9/phase claim. Current PLAN9d693/EXTERNAL amendment pinned; TRAIN7 Docker0. Evidence native-active-configuration-v1/actual-loader-checkpoint/SOURCE_PROOF.json.\n\n",1)
row=next(x for x in hf.splitlines() if x.startswith("| P5 native PAPER V3 issuer |"))
hf=hf.replace(row,"| P5 native PAPER V3 issuer | UID / uid_peer_causal_repair / win-naji; Draft PR149 | RUNNING actual Store-open +Core compiler loader consumed in SAME Runtime worker, closed original result registry; source6 statics/import32 PASS, original nodes/tests held except4 declared Runtime branches. NEW20 UNRUN +frozen77 UNRUN/TRAIN7 Docker0. Distinct event/typed original-input codecs/replay kernel authored; actual ACTIVE owner/issued work/physical receipt/Collector+StageA/native publication next. PLAN9d693/EXTERNAL amendment current. S9/guard/prepared/default/full OPEN. |",1)
summary=next(x for x in hf.splitlines() if x.startswith("UID PAPER149 current:"))
hf=hf.replace(summary,"UID PAPER149 current: actual same-Store configuration loader is consumed at startup without second pool, Core full-prefix/generation/original compiler provenance retained; pre-native codec union/float defect corrected using original input compilers. NEW20 +frozen77 UNRUN; ACTIVE native issuance/FULL receipt and all consumers remain unfinished. Source/static checks bounded, not native/factory/phase acceptance. PLAN9d693 current.",1)
pathlib.Path("docs/HANDOFF.md").write_text(hf,encoding="utf-8",newline="\n")
subprocess.run(["git","diff","--check"],check=True);subprocess.run(["git","add","docs/HANDOFF.md",*paths],check=True);subprocess.run(["git","commit","-m","Consume original native configuration load in retained PAPER startup"],check=True);subprocess.run(["git","push","origin","HEAD"],check=True)
print(json.dumps({"new_cases":cases,"proof":str(q/"SOURCE_PROOF.json")}))

