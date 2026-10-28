"""Only missing SI2 obligations; copied R3 observation/causal functions stay byte exact."""
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import json,platform,subprocess,traceback
import hashlib
if len(sys.argv)!=7:raise ValueError("exact runtime/control/seal arguments required")
_boot=json.loads(sys.argv[5])
if set(_boot)!={"controller.py","inner.py","strict_plugin.py","si2_common.py","contracts-r6.json","r6_support.py","r5_support.py","r4_support.py"}:raise ValueError("exact eight executed controls required before imports")
for _name,_digest in _boot.items():
    _path=Path(__file__).resolve().parent/_name
    if Path(_name).name!=_name or _path.is_symlink() or not _path.is_file() or hashlib.sha256(_path.read_bytes()).hexdigest()!=_digest:raise ValueError("executed control changed before imports")
from si2_common import (gate_module,inventory,load,node_matches,payload_at,qualify,require,sha,verify_pins,write_json,normalize_recorders,causal_failures)
from r6_support import (R6_BUNDLE as R4_BUNDLE,SOURCE_HEAD,MANIFEST_SHA,ZIP_SHA,SEMANTIC,archive_identity,initial_source_pins,directories,bound_changes,contracts_checked,validate_seal)
SOURCE=Path("/src");WORK=Path("/work");ARCHIVE=Path("/si2-archive");CONTROL=Path("/si2-control");INPUT=Path("/si2-input");PRIOR=Path("/si2-prior");OUT=Path("/si2-evidence")

def main():
    require(len(sys.argv)==7,"qualified runtime/ZIP/semantic/control/seal arguments required")
    python,machine,zip_sha,semantic,control_json,seal_sha=sys.argv[1:]
    controls=json.loads(control_json);require(set(controls)==set(R4_BUNDLE),"exact R6 control inventory required");verify_pins(CONTROL,controls)
    manifest=archive_identity(ARCHIVE);initial_source_pins(SOURCE,manifest["files"])
    gate=gate_module(SOURCE)
    require(sys.platform=="linux" and sys.version.split()[0]==python=="3.14.8" and platform.machine()==machine=="x86_64" and zip_sha==ZIP_SHA and semantic==SEMANTIC,"qualified original runtime/semantic differs")
    require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==manifest["files"],"initial complete SOURCE endpoint differs")
    payload,_=payload_at(INPUT/"payload.json");contracts,payload,selectors=contracts_checked(CONTROL,SOURCE,payload,ARCHIVE)
    require(sha((CONTROL/"resume-seal-r6.json").read_bytes())==seal_sha,"released resume seal differs")
    seal=load(CONTROL/"resume-seal-r6.json");retained=validate_seal(CONTROL,seal,manifest,contracts)
    source_dirs=set(seal["source_directories"])
    require(directories(SOURCE,gate.PRUNED_DIRECTORIES)==source_dirs,"initial SOURCE directories differ")
    pristine=manifest["files"]
    require(inventory(WORK,gate.PRUNED_DIRECTORIES)==pristine and directories(WORK,gate.PRUNED_DIRECTORIES)==source_dirs,"initial actual WORK source differs")
    result={"status":"RUNNING_R6_ROUND2_ONLY","head":SOURCE_HEAD,"source_manifest_sha256":MANIFEST_SHA,"source_zip_sha256":ZIP_SHA,
            "payload_sha256":contracts["payload_sha256"],"contracts_sha256":sha((CONTROL/"contracts-r6.json").read_bytes()),"resume_seal_sha256":seal_sha,
            "python":python,"machine":machine,"platform":sys.platform,"semantic_adjudication":{"X17":semantic},
            "rounds":[],"native_trials_executed":0,"actual_mutation_trials":0,"retained_mutation_trials":len(retained["completed"]),
            "identity_policy":"Full SOURCE endpoints; full executed WORK+dirs/inverse/archive/all8controls every boundary; transient unused mirror detection changed explicitly."}
    code=1
    def identity(expected):
        verify_pins(CONTROL,controls)
        verify_pins(CONTROL,{"continuation-policy-r6.json":"20f3ab158b9778b3b9658479ed50168dd77c1dbf368b1b529f13ea1a097fe80f","frozen-source-input-delta-proof.json":"bfeb91ae5fefda04a7c8606d1e9537d2616690f10ed4e82271d7179ae52ecf8a","source-input-delta-proof.json":"8c5e0287e9225e26f8670e650a38cb5a86745eb3f175045d92edf73fb64af46c","contracts-r3.original.json":"09dfd1e56a7056e167539000615d9d8a4aeada6bee64564d7a41ea0dad38eb99"})
        require(sha((CONTROL/"resume-seal-r6.json").read_bytes())==seal_sha,"resume seal changed")
        require(sha((INPUT/"payload.json").read_bytes())==contracts["payload_sha256"],"original payload changed")
        archive_identity(ARCHIVE)
        require(inventory(WORK,gate.PRUNED_DIRECTORIES)==expected and directories(WORK,gate.PRUNED_DIRECTORIES)==source_dirs,"complete actual WORK/type/directory/inverse differs")
    def trial(name,tests,expected,mutant=None):
        identity(expected)
        report_path=OUT/(name+".official.json");observe_path=OUT/(name+".observation.json")
        command=gate.leg_command(str(report_path),["-p","strict_plugin","--si2-observation="+str(observe_path),*tests])
        command.insert(1,"-B")
        environment=gate.child_environment({**gate.LEG_ENVIRONMENTS["B"],"PYTHONPATH":"/si2-control","PYTHONDONTWRITEBYTECODE":"1","PYTHONPYCACHEPREFIX":"/scratch/si2-pyc-"+name})
        result["native_trials_executed"]+=1
        with(OUT/(name+".log")).open("wb")as handle:
            done=subprocess.run(command,cwd=WORK,env=environment,stdout=handle,stderr=subprocess.STDOUT,timeout=900,check=False)
        require(report_path.is_file() and observe_path.is_file(),"missing actual raw recorders")
        report,observation=normalize_recorders(load(report_path),load(observe_path),expected)
        write_json(OUT/(name+".canonical.official.json"),report);write_json(OUT/(name+".canonical.observation.json"),observation)
        bound=contracts["mutants"][mutant] if mutant else {"mode":"BASELINE","require_complete_phases":True}
        ids=bound["expected_ids"] if mutant else contracts["effective_expected_ids"]
        require(all(any(node_matches(n,s)for s in tests)for n in ids) and all(any(node_matches(n,s)for n in ids)for s in tests),"reviewed trial selectors differ")
        problems=qualify(report,observation,done.returncode,ids,kill=bool(mutant),contract=bound,semantic_approved=True)
        _,causal=causal_failures([x for x in observation["calls"]if x["outcome"]=="failed"],bound,semantic_approved=True)
        record={"name":name,"selectors":tests,"expected_node_ids":sorted(ids),"pytest_exit":done.returncode,"outcomes":report["outcomes"],"problems":problems,"causal_classification":causal,
                "official_sha256":sha(report_path.read_bytes()),"observation_sha256":sha(observe_path.read_bytes()),"log_sha256":sha((OUT/(name+".log")).read_bytes())}
        write_json(OUT/(name+".qualified.json"),record);identity(expected);require(not problems,name+":"+str(problems));return record
    try:
        result["baseline"]={"provenance":retained["baseline_provenance"],"prior_record":retained["baseline"]["record"],"prior_artifacts":retained["baseline"]["artifacts"],"source_manifest_sha256":MANIFEST_SHA}
        result["baseline_reused_from_R5"]=True
        for number in (1,2):
            round_data={"round":number,"mutations":[]};result["rounds"].append(round_data)
            for item in payload["mutations"]:
                key=str(number)+":"+item["id"];bound=contracts["mutants"][item["id"]]
                if key in retained["completed"]:
                    previous=retained["completed"][key]
                    round_data["mutations"].append({"id":item["id"],"killed":True,"restored_all_source_exact":True,
                        "provenance":"RETAINED_SOURCE_QUALIFIED_COMPONENT_NOT_NEW_NATIVE","prior_trial_name":previous["name"],"prior_source_provenance":previous["provenance"],"prior_artifacts":previous["artifacts"],"mutated_files":bound["mutated_target_sha256"]})
                    continue
                identity(pristine)
                changes=bound_changes(SOURCE,item,bound);originals={n:(WORK/n).read_bytes()for n in changes}
                expected={**pristine,**{n:sha(data)for n,data in changes.items()}}
                record={"id":item["id"],"killed":False,"provenance":"R6_ACTUAL_NATIVE","mutated_files":bound["mutated_target_sha256"]}
                round_data["mutations"].append(record)
                try:
                    for name,data in changes.items():(WORK/name).write_bytes(data)
                    result["actual_mutation_trials"]+=1
                    record["trial"]=trial(item["id"]+"-r"+str(number),item["tests"],expected,item["id"]);record["killed"]=True
                finally:
                    for name,data in originals.items():(WORK/name).write_bytes(data)
                    identity(pristine);record["restored_all_source_exact"]=True;write_json(OUT/"result.json",result)
                print("SI2-R6 "+key+" actual causal-qualified/restored",flush=True)
            round_data["restored_baseline"]=trial("restored-r"+str(number),selectors,pristine);write_json(OUT/"result.json",result)
        require(result["actual_mutation_trials"]==44 and result["retained_mutation_trials"]==44 and result["native_trials_executed"]==46,"required missing-only count differs")
        require(len(result["rounds"])==2 and all(len(r["mutations"])==44 and len({m["id"]for m in r["mutations"]})==44
                and all(m["killed"] is True and m["restored_all_source_exact"] is True for m in r["mutations"])for r in result["rounds"]),"aggregate88 incomplete")
        result["qualified_mutation_obligations"]=88;result["status"]="STRICT_R6_COMBINED_88_GREEN";code=0
    except BaseException as error:
        result.update(status="RED_OR_UNQUALIFIED",failure_type=type(error).__name__,failure=str(error));(OUT/"controller-failure.log").write_text(traceback.format_exc(),encoding="utf-8")
    finally:
        try:
            identity(pristine)
            require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==pristine and directories(SOURCE,gate.PRUNED_DIRECTORIES)==source_dirs,"final complete SOURCE endpoint differs")
            validate_seal(CONTROL,seal,manifest,contracts)
            result["source_zip_before_after_exact"]=True;result["final_source_and_scratch_identity_exact"]=True
        except BaseException as error:
            result.update(status="RED_OR_UNQUALIFIED",identity_failure=str(error));code=1
        write_json(OUT/"result.json",result);print("SI2-R6-RESULT "+json.dumps(result),flush=True)
    return code
if __name__=="__main__":raise SystemExit(main())
