from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import argparse,base64,json
from si4_common import require,sha,validate_baseline,write_json
HERE=Path(__file__).resolve().parent
PARENT=HERE.parent
ARCHIVE=Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P6-SI4-BOUNDED-ACCEPTANCE-SOURCE-20261028")
def main():
 parser=argparse.ArgumentParser();parser.add_argument("--bind",action="store_true");args=parser.parse_args()
 full=PARENT/"full-gate/P6-SI4-BOUNDED-FULL-20261028/run-0001"
 arm=PARENT/"arm-gate/P6-SI4-BOUNDED-ARM46-20261028/run-0001"
 paths={"root-bundle":PARENT/"bundle.json","root-controls":PARENT/"controls.json","root-release":PARENT/"root-native-release.json","root-adapter-review":PARENT/"root-adapter-review.json","source-own4-review":PARENT/"independent-own4-review-by-si2.json","full-summary":full/"summary.json","pytest-A-log":full/"pytest-A.log","pytest-B-log":full/"pytest-B.log","tools-log":PARENT/"linux-tools.log","arm-summary":arm/"summary.json","arm-log":arm/"arm64.log"}
 missing=[name for name,path in paths.items()if not path.is_file()]
 if not args.bind:
  print(json.dumps({"mode":"PREPARE_ONLY","missing_actual_artifacts":missing,"no_native_execution":True}));return 0
 require(not missing,"actual full/ARM baseline pending:"+",".join(missing))
 for name in ("full-summary","arm-summary"):
  document=json.loads(paths[name].read_text(encoding="utf-8"));require(document["verdict"]=="GREEN"and document["findings"]==[],"actual baseline not GREEN:"+name)
 before=(HERE/"proofs.json").read_bytes()
 require(json.loads(before.decode("utf-8"))["status"]=="PENDING_ACTUAL_FULL_AB_AND_ARM46","proof binding already exists; never replace acceptance")
 (HERE/"proofs.pending-before.json").write_bytes(before)
 candidate={"status":"BOUND_ACTUAL_GREEN_FULL_AB_AND_ARM46","entries":{name:{"path":str(path),"sha256":sha(path.read_bytes()),"bytes_b64":base64.b64encode(path.read_bytes()).decode("ascii")}for name,path in paths.items()},"native_runs":0,"synthetic_native_results":False}
 write_json(HERE/"proofs.candidate.json",candidate);write_json(HERE/"proofs.json",candidate)
 try:
  result=validate_baseline(HERE,ARCHIVE,check_original=True)
 except BaseException:
  (HERE/"proofs.json").write_bytes(before)
  raise
 write_json(HERE/"baseline-binding-qualified.json",{"status":"ACTUAL_BASELINE_RAW_AND_CANONICAL_SOURCE_QUALIFIED_NO_NATIVE_REPLAY",**result,"proofs_sha256":sha((HERE/"proofs.json").read_bytes()),"native_runs":0,"synthetic_native_results":False})
 print(json.dumps(result));return 0
if __name__=="__main__":raise SystemExit(main())
