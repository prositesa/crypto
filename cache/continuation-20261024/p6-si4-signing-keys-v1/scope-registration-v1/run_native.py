from pathlib import Path
import hashlib,json,subprocess,sys
base=Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024")
out=base/"p6-si4-signing-keys-v1/scope-registration-v1"
archive=base/"linux-archives/P6-SI4-SCOPE-REPAIR-SOURCE-20261028"
source=archive/"source"
manifest=json.loads((archive/"manifest.json").read_text(encoding="utf-8"))
pins=manifest["files"]
selections=json.loads((out/"selectors.json").read_text(encoding="utf-8"))
def intact():
 return all((source/n).is_file() and hashlib.sha256((source/n).read_bytes()).hexdigest()==h for n,h in pins.items())
def image():
 return subprocess.check_output(["docker","image","inspect","trader-linux-test:c4c2f8cdce5c","--format","{{.Id}}"],text=True).strip()
assert intact(), "SOURCE_IDENTITY_BEFORE"
image_before=image()
record={"source":manifest["head"],"archive_sha256":manifest["archive_sha256"],"files":len(pins),"image_before":image_before,"legs":[],"phase_acceptance":"OPEN"}
for leg in ("A","B"):
 assert intact(), "SOURCE_IDENTITY_BEFORE_LEG"
 label="P6-SI4-SCOPE-REPAIR-FIRST-"+leg+"-20261028"
 assert not (source/".cache/linux-gate"/label).exists(), "NO_NATIVE_REPLAY"
 command=[sys.executable,"-I","-X","utf8",str(source/"scripts/linux_gate.py"),"pytest","--leg",leg,"--label",label,"--",*selections[leg]]
 log=out/("native-"+leg+".log")
 print("START",leg,"source",manifest["head"],"files",len(pins),flush=True)
 with log.open("w",encoding="utf-8") as handle:
  done=subprocess.run(command,cwd=source,stdout=handle,stderr=subprocess.STDOUT)
 held=intact(); current_image=image()
 summaries=list((source/".cache/linux-gate"/label).glob("run-*/summary.json"))
 summary=json.loads(summaries[0].read_text(encoding="utf-8")) if len(summaries)==1 else None
 item={"leg":leg,"exit":done.returncode,"source_unchanged":held,"image_after":current_image,"image_unchanged":current_image==image_before,"log_sha256":hashlib.sha256(log.read_bytes()).hexdigest(),"summary":summary}
 report=summary.get("steps",{}).get("pytest-"+leg,{}).get("report",{}) if summary else {}
 counts=report.get("outcomes",{})
 item["strict_qualified"]=done.returncode==0 and held and current_image==image_before and bool(summary) and summary.get("verdict")=="GREEN" and report.get("exit_status")==0 and counts.get("passed",0)==selections[leg+"_expected_cases"] and not any(v for k,v in counts.items() if k!="passed") and report.get("deselected")==0 and not report.get("failures") and not report.get("skips")
 record["legs"].append(item)
 record["status"]="RUNNING" if item["strict_qualified"] and leg=="A" else ("QUALIFIED_BOUNDED_A_B" if item["strict_qualified"] else "RED_OR_UNQUALIFIED")
 (out/"native-result.json").write_text(json.dumps(record,indent=2),encoding="utf-8",newline="\n")
 print(json.dumps({k:v for k,v in item.items() if k!="summary"}),"COUNTS",counts,flush=True)
 if not item["strict_qualified"]:
  print(log.read_text(encoding="utf-8")[-14000:],flush=True)
  raise SystemExit(done.returncode or 1)
print("BOUNDED_A_B_QUALIFIED",flush=True)
