"""Finite SI2 R3 user-pause recovery and R4 actual-WORK identity. No signals/native launches."""
import base64,io,json,os,stat,zipfile
from pathlib import Path
from si2_common import (BUNDLE,TARGETS,PAYLOAD_SHA,sha,load,require,inventory,verify_pins,edit_bytes,normalize_recorders,qualify,causal_failures)

R4_BUNDLE=(*BUNDLE,"r4_support.py")
SOURCE_HEAD="963285a5e2bd86be6ff7e4a7757f041686d5b7f2"
MANIFEST_SHA="19af2af71e61c288ad4b06b6d706a4fb9d5ecaec84e92ad58fa8229d5a302dc0"
ZIP_SHA="418d66439197d8f6a3dec5e850409a0aeda29221d4fb1d722988f47a1da431c1"
SEMANTIC="APPROVED_EXACT_TYPED_REFUSAL_CONTRACT_BREACH"
OLD_RUN="SI2-STRICT-MUTATIONS-R3-20261028"
OLD_BUNDLE={'controller.py': '63bd810364acdd0878a40ab052ad62d6fee2b9fbc0acdc7428a317c8eb29cb67', 'inner.py': '4388d8afc05d1f56c4b97162d369a1222d98c7cd55d369b3d3ecfe3be1f7b2ea', 'strict_plugin.py': '8a42906371acd644b6526c815ddc223e590b716e342adadc53c50708604477c5', 'si2_common.py': '43bf5ce02964bab216d9185575b69be664c0e39b14b23b81e31b9188d699b3cb', 'contracts-r3.json': '09dfd1e56a7056e167539000615d9d8a4aeada6bee64564d7a41ea0dad38eb99'}
OLD_RELEASE_SHA="eaf84fed8658c57981c4877e492f08964e49c1fba17785a2e7f00a6b9219f981"
POLICY_SHA="353281fe21300e2aee0dcc5916066607017321325ee1eb12c6e0839cc7d5010f"

def directories(root,pruned):
    require(not root.is_symlink() and stat.S_ISDIR(root.lstat().st_mode), "root directory must be regular and nonsymlink")
    result={"."}
    for current,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=sorted(set(dirs)-set(pruned))
        for name in dirs:
            path=Path(current)/name
            require(not path.is_symlink() and stat.S_ISDIR(path.lstat().st_mode),"nonregular directory")
        result.add(Path(current).relative_to(root).as_posix())
    return result

def archive_identity(archive):
    raw=(archive/"manifest.json").read_bytes()
    require(sha(raw)==MANIFEST_SHA,"manifest bytes differ")
    manifest=json.loads(raw.decode("utf-8"))
    require(manifest["head"]==SOURCE_HEAD and len(manifest["files"])==1530,"source scope differs")
    data=(archive/"source.zip").read_bytes()
    require(sha(data)==manifest["archive_sha256"]==ZIP_SHA,"ZIP bytes differ")
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        entries=[e for e in package.infolist() if not e.is_dir()]
        require(len(entries)==1530 and {e.filename for e in entries}==set(manifest["files"]),"ZIP inventory differs")
        require(all(sha(package.read(e))==manifest["files"][e.filename] for e in entries),"ZIP member bytes differ")
    return manifest

def initial_source_pins(source,pins):
    for name in ("scripts/linux_gate.py","src/trader_domain/clock.py"):
        require(sha(source_target(source,name,pins[name]))==pins[name],"initial executed SOURCE differs")

def source_target(source,name,digest):
    require(name in TARGETS or name in {"scripts/linux_gate.py","src/trader_domain/clock.py"},"unowned SOURCE target")
    require(not Path(name).is_absolute() and ".." not in Path(name).parts and "\\" not in name,"unsafe SOURCE path")
    current=source
    require(not current.is_symlink() and current.is_dir(),"SOURCE root refused")
    parts=Path(name).parts
    for part in parts[:-1]:
        current=current/part
        require(not current.is_symlink() and stat.S_ISDIR(current.lstat().st_mode),"SOURCE parent refused")
    path=current/parts[-1]
    require(not path.is_symlink() and stat.S_ISREG(path.lstat().st_mode),"SOURCE target refused")
    fd=os.open(path,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0))
    with os.fdopen(fd,"rb") as handle:
        require(stat.S_ISREG(os.fstat(handle.fileno()).st_mode),"opened SOURCE target refused")
        data=handle.read()
    require(sha(data)==digest,"captured SOURCE target SHA differs")
    return data

def bound_changes(source,item,contract):
    changed={}
    for edit in item["edits"]:
        name=edit["file"];require(name in TARGETS,"nonowned mutation")
        if name not in changed:changed[name]=source_target(source,name,TARGETS[name])
        changed[name]=edit_bytes(changed[name],edit)
    require({name:sha(data) for name,data in changed.items()}==contract["mutated_target_sha256"],"reviewed mutant bytes differ")
    return changed

def contracts_checked(control,source,payload,archive):
    contracts=load(control/"contracts-r3.json");manifest=archive_identity(archive)
    require(sha((control/"contracts-r3.json").read_bytes())==OLD_BUNDLE["contracts-r3.json"],"contracts changed")
    require(contracts["source_head"]==SOURCE_HEAD and contracts["source_manifest_sha256"]==MANIFEST_SHA
            and contracts["source_zip_sha256"]==ZIP_SHA and contracts["payload_sha256"]==PAYLOAD_SHA,"contract source differs")
    effective=json.loads(json.dumps(payload))
    require(set(contracts["mutants"])=={m["id"] for m in payload["mutations"]} and len(payload["mutations"])==44,"original44 differ")
    for item in effective["mutations"]:
        bound=contracts["mutants"][item["id"]]
        require(bound["original_selectors"]==item["tests"],"original selectors changed")
        item["tests"]=bound["selectors"];bound_changes(source,item,bound)
    selectors=sorted({s for item in effective["mutations"] for s in item["tests"]})
    require(selectors==contracts["effective_literal_selectors"] and len(selectors)==55
            and len(contracts["effective_expected_ids"])==len(set(contracts["effective_expected_ids"]))==179,"effective scope differs")
    return contracts,effective,selectors

def record_qualifies(prior,record,contracts,pins,mutant=None,round_number=None):
    bound=contracts["mutants"][mutant] if mutant else {"mode":"BASELINE","require_complete_phases":True}
    ids=bound["expected_ids"] if mutant else contracts["effective_expected_ids"]
    name=(mutant+"-r"+str(round_number)) if mutant else record["name"]
    require(record["name"]==name and (mutant or name in {"baseline","restored-r1","restored-r2"}),"trial name differs")
    require(record["selectors"]==(bound["selectors"] if mutant else contracts["effective_literal_selectors"])
            and sorted(record["expected_node_ids"])==sorted(ids) and record["problems"]==[],"trial scope/problems differ")
    expected={**pins,**(bound["mutated_target_sha256"] if mutant else {})};raw={};artifacts={}
    for kind,field in (("official","official_sha256"),("observation","observation_sha256"),("log","log_sha256")):
        rel=name+("."+kind+".json" if kind!="log" else ".log");path=prior/rel
        require(not path.is_symlink() and stat.S_ISREG(path.lstat().st_mode),"prior raw must be regular")
        data=path.read_bytes()
        require(sha(data)==record[field],"prior raw artifact differs:"+rel)
        artifacts[rel]=sha(data)
        if kind!="log":raw[kind]=json.loads(data.decode("utf-8"))
    report,observation=normalize_recorders(raw["official"],raw["observation"],expected)
    code=1 if mutant else 0
    require(type(record["pytest_exit"]) is int and type(report["exit_status"]) is int and type(observation["exit_status"]) is int
            and record["pytest_exit"]==code and record["outcomes"]==report["outcomes"],"prior native outcome differs")
    require(not qualify(report,observation,code,ids,kill=bool(mutant),contract=bound,semantic_approved=True),"prior raw causal proof refuses")
    _,classification=causal_failures([c for c in observation["calls"] if c["outcome"]=="failed"],bound,semantic_approved=True)
    require(record["causal_classification"]==classification,"prior causal classification differs")
    return {"name":name,"record":record,"artifacts":artifacts}

def prior_checkpoint(prior,manifest,contracts):
    require(prior.name in {OLD_RUN,"si2-prior"},"only one exact prior R3 accepted")
    result=load(prior/"result.json");release=load(prior/"execution-release.json");preflight=load(prior/"preflight.json")
    require(result["status"]=="RED_OR_UNQUALIFIED" and result["failure_type"]=="KeyboardInterrupt","prior whole attempt not controlled interrupted RED")
    require(result["source_zip_before_after_exact"] is True and result["final_source_and_scratch_identity_exact"] is True,"prior native cleanup not proved")
    require(result["head"]==SOURCE_HEAD and result["source_manifest_sha256"]==MANIFEST_SHA and result["source_zip_sha256"]==ZIP_SHA
            and result["payload_sha256"]==PAYLOAD_SHA and result["contracts_sha256"]==OLD_BUNDLE["contracts-r3.json"],"prior source/input identity differs")
    require(result["python"]=="3.14.8" and result["machine"]=="x86_64" and result["platform"]=="linux","prior runtime differs")
    require(sha((prior/"execution-release.json").read_bytes())==OLD_RELEASE_SHA and release["bundle"]==preflight["bundle"]==OLD_BUNDLE
            and release["source_head"]==SOURCE_HEAD and release["semantic_adjudication"]==result["semantic_adjudication"]=={"X17":SEMANTIC},"prior release/semantics differs")
    baseline=record_qualifies(prior,result["baseline"],contracts,manifest["files"])
    completed={};restored={};incomplete=[];seen=set();order=list(contracts["mutants"])
    for round_data in result["rounds"]:
        number=round_data["round"];require(number in {1,2} and number not in seen,"duplicate/foreign prior round");seen.add(number)
        mutations=round_data["mutations"]
        require([m["id"] for m in mutations]==order[:len(mutations)],"prior mutation order/identity differs")
        for entry in mutations:
            identity=str(number)+":"+entry["id"]
            require(entry["id"] in contracts["mutants"] and identity not in completed,"duplicate/foreign mutation")
            if entry.get("killed") is not True or entry.get("restored_all_source_exact") is not True:
                incomplete.append({"round":number,"id":entry["id"],"reason":"No completed killed+restored checkpoint"});continue
            require(entry["mutated_files"]==contracts["mutants"][entry["id"]]["mutated_target_sha256"] and "trial" in entry,"prior parent mutant digest/trial missing")
            completed[identity]={"round":number,"id":entry["id"],**record_qualifies(prior,entry["trial"],contracts,manifest["files"],entry["id"],number)}
        if "restored_baseline" in round_data:
            require(sum(k.startswith(str(number)+":") for k in completed)==44,"restored baseline before complete round")
            restored[str(number)]=record_qualifies(prior,round_data["restored_baseline"],contracts,manifest["files"])
    require(len(completed)==29 and len(seen)==1 and 1 in seen,"this user-paused recovery is exactly29 complete round1 obligations")
    required={str(n)+":"+mid for n in (1,2) for mid in contracts["mutants"]}
    artifacts={name:sha((prior/name).read_bytes()) for name in ("result.json","preflight.json","execution-release.json","container.log") if (prior/name).is_file()}
    for value in [baseline,*completed.values(),*restored.values()]:artifacts.update(value["artifacts"])
    require(not(prior/"qualified.json").exists(),"original killed-host qualified must remain ABSENT")
    return {"old_whole_status":result["status"],"original_host_qualified":"ABSENT","baseline":baseline,"completed":completed,
            "restored_baselines":restored,"incomplete_not_credited":incomplete,"artifacts":artifacts,
            "required":sorted(required),"missing":sorted(required-set(completed)),"native_processes_attempted":result["native_trials_executed"]}

def checked_reference(reference):
    path=Path(reference["path"]).resolve()
    require(path.is_relative_to(Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024").resolve()),"foreign recovery proof path")
    data=path.read_bytes();require(sha(data)==reference["sha256"],"recovery proof bytes differ")
    return json.loads(data.decode("utf-8"))

def create_recovery_seal(control,archive,prior,gate):
    manifest=archive_identity(archive);contracts=load(control/"contracts-r3.json")
    require(sha((control/"recovery-policy.json").read_bytes())==POLICY_SHA,"explicit user-pause recovery policy differs")
    require(sha((control/"si2_common.py").read_bytes())==OLD_BUNDLE["si2_common.py"]
            and sha((control/"strict_plugin.py").read_bytes())==OLD_BUNDLE["strict_plugin.py"],"observer/qualification changed")
    data=prior_checkpoint(prior,manifest,contracts)
    proof=load(control/"actual-paused-pristine-proof.json");issued=load(control/"root-one-interrupt-issued.json");signal=load(control/"root-one-interrupt-release.json")
    require(proof["manifest_sha256"]==MANIFEST_SHA and proof["work_identity"]["source_head"]==SOURCE_HEAD
            and proof["filemap_sha256"]==sha(json.dumps(manifest["files"],sort_keys=True,separators=(",",":")).encode("utf-8")), "paused WORK proof belongs to different source")
    require(proof["status"]=="ACTUAL_PAUSED_PRISTINE_NO_CHILD_READONLY_VERIFIED"
            and proof["work_identity"]["pristine"] is True and proof["work_identity"]["actual_files"]==1530
            and proof["work_identity"]["directories_equal"] is True and proof["no_pytest_child"] is True,"actual user-paused WORK/nochild proof missing")
    require(signal["status"]=="ONE_INTERRUPT_RELEASED_AFTER_ACTUAL_PAUSED_PRISTINE_PROOF"
            and issued["helper_stdout"]=="ONE_SIGINT_QUEUED_TO_EXACT_INNER_54974"
            and issued["unpause_stdout"]==proof["container_id"], "Root one-signal execution facts differ")
    require(signal["authority"]=="ROOT" and signal["proof_sha256"]==sha((control/"actual-paused-pristine-proof.json").read_bytes())
            and signal["pid"]==proof["inner_pid"]==54974 and signal["parent"]==proof["inner_ppid"]==54962
            and issued["status"]=="ONE_SIGINT_QUEUED_AND_UNPAUSED"
            and issued["container"]==signal["container"]==proof["container_id"],"Root exact one-interrupt chain differs")
    release=load(prior/"execution-release.json")
    review=checked_reference(release["independent_review"]);binding=checked_reference(release["authoritative_gate_binding"]);summary=checked_reference(binding["summary"])
    require(review["status"]=="CLOSED" and review["findings_count"]==0 and review["semantic_adjudication"]=={"X17":SEMANTIC},"old integrated review/semantic approval differs")
    require(binding["status"]=="QUALIFIED_AUTHORITATIVE_GATE_GREEN" and binding["source_before_after_exact"] is True
            and summary["policy"]["mode"]=="strict" and not summary["findings"]
            and all(summary["counts"]["pytest-"+leg]=={"passed":39948} for leg in ("A","B")),"actual unchanged fullgate binding differs")
    image=summary["image"];require(image["id"]==proof["image_id"]==signal["image"] and gate._image_id(image["tag"])==image["id"],"old/current qualified image differs")
    require(inventory(archive/"source",gate.PRUNED_DIRECTORIES)==manifest["files"],"current complete SOURCE endpoint differs")
    footer=[]
    for path in prior.glob("*.log"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith(gate.RESULT_MARKER):footer.append({"file":path.name,"result":gate.find_result(line)})
    external={name:{"sha256":sha((control/name).read_bytes()),"document":load(control/name)} for name in
              ("recovery-policy.json","actual-paused-pristine-proof.json","root-one-interrupt-release.json","root-one-interrupt-issued.json")}
    companion={"status":"RECOVERED_HOST_COMPONENT_IDENTITY_ONLY_NOT_OLD_WHOLE_GREEN","original_host_qualified":"ABSENT",
               "original_wrapper_footer":"FOUND" if footer else "MISSING","actual_wrapper_records":footer,
               "wrapper_exit":"NOT_INVENTED" if not footer else "SEE_ACTUAL_RECORD_ONLY","image":image,
               "runtime":{"python":"3.14.8","machine":"x86_64","platform":"linux"},"source_head":SOURCE_HEAD,
               "source_manifest_sha256":MANIFEST_SHA,"source_zip_sha256":ZIP_SHA,"actual_paused_root_chain":external,
               "native_final_SOURCE_WORK_ZIP_true":True,"fresh_host_SOURCE_endpoint_exact":True,
               "whole_old_attempt":"RED_OR_UNQUALIFIED retained","qualified_reuse_count":29,"native_replays":0}
    expected_dirs={"."}
    for name in manifest["files"]:
        expected_dirs.update(parent.as_posix() for parent in Path(name).parents)
    require(directories(archive/"source",gate.PRUNED_DIRECTORIES)==expected_dirs, "qualified SOURCE directory inventory differs")
    return {"schema":"SI2_ONE_USER_PAUSED_R3_SEAL_V1","source_head":SOURCE_HEAD,"source_manifest_sha256":MANIFEST_SHA,
            "source_zip_sha256":ZIP_SHA,"payload_sha256":PAYLOAD_SHA,"contracts_sha256":OLD_BUNDLE["contracts-r3.json"],
            "old_bundle":OLD_BUNDLE,"old_run":OLD_RUN,"companion":companion,"checkpoint":data,
            "source_directories":sorted(directories(archive/"source",gate.PRUNED_DIRECTORIES))}

def validate_seal(prior,seal,manifest,contracts):
    require(seal["schema"]=="SI2_ONE_USER_PAUSED_R3_SEAL_V1" and seal["old_bundle"]==OLD_BUNDLE
            and seal["source_head"]==SOURCE_HEAD and seal["source_manifest_sha256"]==MANIFEST_SHA
            and seal["source_zip_sha256"]==ZIP_SHA and seal["payload_sha256"]==PAYLOAD_SHA
            and seal["contracts_sha256"]==OLD_BUNDLE["contracts-r3.json"],"sealed source/observer/contracts differ")
    require(seal["companion"]["original_host_qualified"]=="ABSENT"
            and seal["companion"]["qualified_reuse_count"]==29
            and seal["companion"]["whole_old_attempt"]=="RED_OR_UNQUALIFIED retained","recovery companion overstates acceptance")
    actual=prior_checkpoint(prior,manifest,contracts)
    require(actual==seal["checkpoint"],"sealed prior checkpoint/raws changed")
    return actual
