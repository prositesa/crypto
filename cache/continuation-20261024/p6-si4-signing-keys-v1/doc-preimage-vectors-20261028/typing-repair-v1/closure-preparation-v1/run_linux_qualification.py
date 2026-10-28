from pathlib import Path
import hashlib,json,subprocess,sys
out=Path(__file__).resolve().parent
base=out.parents[3]
assert base.name=="continuation-20261024"
archive=base/"linux-archives/P6-SI4-BOUNDED-ACCEPTANCE-SOURCE-20261028"
source=archive/"source"
manifest=json.loads((archive/"manifest.json").read_text(encoding="utf-8"))
pins=manifest["files"]
assert manifest["head"]=="ca7e9f35b5fff86c3af1a383e73a2f24c9516a69"
assert manifest["archive_sha256"]=="daa8b7f118d347973556406b23c3458587fa468c78c6de86499adfb19b6afd89"
assert hashlib.sha256((archive/"source.zip").read_bytes()).hexdigest()==manifest["archive_sha256"]
selection=json.loads((out/"selectors.json").read_text(encoding="utf-8"))
def intact(): return all((source/n).is_file() and hashlib.sha256((source/n).read_bytes()).hexdigest()==h for n,h in pins.items())
def image(): return subprocess.check_output(["docker","image","inspect","trader-linux-test:c4c2f8cdce5c","--format","{{.Id}}"],text=True).strip()
assert intact(); before=image(); assert before=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
record={"source":manifest["head"],"archive_sha256":manifest["archive_sha256"],"files":len(pins),"image_before":before,"jobs":[],"phase_acceptance":"OPEN"}
for job in ("tools","A","B"):
 assert intact(),"SOURCE_CHANGED_BEFORE_JOB"
 label="P6-SI4-OWN4-"+job.upper()+"-20261028"
 assert not (source/".cache/linux-gate"/label).exists(),"NO_QUALIFIED_COHORT_REPLAY"
 rest=["tool","all","--label",label] if job=="tools" else ["pytest","--leg",job,"--label",label,"--",*selection["selectors"]]
 command=[sys.executable,"-I","-X","utf8",str(source/"scripts/linux_gate.py"),*rest]
 log=out/("linux-"+job+".log")
 print("START",job,"source",manifest["head"],"files",len(pins),flush=True)
 with log.open("w",encoding="utf-8") as f: done=subprocess.run(command,cwd=source,stdout=f,stderr=subprocess.STDOUT)
 held=intact() and hashlib.sha256((archive/"source.zip").read_bytes()).hexdigest()==manifest["archive_sha256"]; after=image(); summaries=list((source/".cache/linux-gate"/label).glob("run-*/summary.json")); summary=json.loads(summaries[0].read_text(encoding="utf-8")) if len(summaries)==1 else None
 item={"job":job,"exit":done.returncode,"source_unchanged":held,"image_after":after,"image_unchanged":after==before,"log_sha256":hashlib.sha256(log.read_bytes()).hexdigest(),"summary":summary}
 qualified=done.returncode==0 and held and after==before and summary is not None and summary.get("verdict")=="GREEN" and summary.get("python")=="3.14.8" and summary.get("machine")=="x86_64"
 if job=="tools":
  required={"snapshot","install","ruff-check","ruff-format","mypy","lint-imports","lock-verify"}
  steps=summary.get("steps",{}) if summary else {}
  qualified=qualified and set(steps)==required and all(x.get("exit")==0 for x in steps.values())
  item["tool_steps"]={k:v.get("exit") for k,v in steps.items()}
 else:
  report=summary.get("steps",{}).get("pytest-"+job,{}).get("report",{}) if summary else {}
  counts=report.get("outcomes",{})
  qualified=qualified and report.get("exit_status")==0 and counts=={"passed":4} and report.get("deselected")==0 and not report.get("failures") and not report.get("skips")
  item["counts"]=counts
 item["strict_qualified"]=bool(qualified); record["jobs"].append(item); record["status"]="RUNNING" if qualified and job!="B" else ("QUALIFIED_BOUNDED4_AND_FULL_LINUX_TOOLS" if qualified else "RED_OR_UNQUALIFIED")
 (out/"linux-result.json").write_text(json.dumps(record,indent=2),encoding="utf-8",newline="\n")
 print(json.dumps({k:v for k,v in item.items() if k!="summary"}),flush=True)
 if not qualified:
  print(log.read_text(encoding="utf-8")[-14000:],flush=True)
  raise SystemExit(done.returncode or 1)
print("BOUNDED4_A_B_AND_FULL_REQUIRED_LINUX_TOOLS_QUALIFIED",flush=True)
