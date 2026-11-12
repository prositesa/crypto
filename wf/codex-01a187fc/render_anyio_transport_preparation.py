"""OFFLINE renderer only. No subprocess/network/router action and no tracked-file mutation."""
import ast
import hashlib
import json
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / "_wf/codex-01a187fc"
REL = ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/transport-plan-v1"
B = Path("\\\\?\\" + str(R / REL))
plan_raw = (B / "TRANSPORT_PLAN_DRAFT.json").read_bytes()
assert hashlib.sha256(plan_raw).hexdigest() == "5d1b1e4d274c14dd083a4894fc85de63d6ed23654b58fa813394b9befad60f85"
plan = json.loads(plan_raw)
assets = {r["relative"]:{"sha256":r["sha256"],"bytes":r["bytes"]} for r in plan["minimum_original_resolver_assets"]}
assert len(assets) == 10
for name,row in assets.items():
    raw = (B/"inputs"/name).read_bytes()
    assert len(raw) == row["bytes"] and hashlib.sha256(raw).hexdigest() == row["sha256"]

source = (W/"anyio_native_maintenance_DRAFT.py").read_text(encoding="utf-8")
tree = ast.parse(source)
for node in tree.body:
    if isinstance(node,ast.Assign) and any(isinstance(n,ast.Name) and n.id == "ASSETS" for n in node.targets):
        node.value = ast.parse(repr(assets),mode="eval").body
    if isinstance(node,ast.If) and ast.unparse(node.test) == "__name__ == '__main__'":
        node.body = ast.parse("raise SystemExit(main())").body
source = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
compile(source,"native_maintenance_DRAFT.py","exec")
(B/"native_maintenance_DRAFT.py").write_text(source,encoding="utf-8",newline="\n")

names = {"require","digest","identity","file_identity","header","directory_flags","row5","row9",
         "envelope","asset_name","absent","data_current","open_dirs","dirs_current","file_check"}
constants = {"HEAD","TASK","BASE","DATA_ID","DIRS","ASSETS"}
subset = [n for n in ast.parse(source).body if
          isinstance(n,(ast.Import,ast.ImportFrom)) or isinstance(n,ast.FunctionDef) and n.name in names
          or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constants for t in n.targets)]
after_main = '''
def main():
    require(len(sys.argv) == 3, "EXACT_AFTER_ARGV_REQUIRED")
    value = envelope(sys.argv[1], True)
    name = asset_name(sys.argv[2])
    require(value["files"] == {}, "FIRST_AFTER_ORIGINAL_OBSERVATION_REQUIRED")
    header()
    fds = []
    try:
        data, opened = open_dirs(value, fds)
        row = file_check(value, opened, name)
        dirs_current(value, data, opened)
    finally:
        for fd in reversed(fds):
            os.close(fd)
    print(json.dumps({"format":"anyio.after-file.v1","source_head":HEAD,"name":name,
                      "id":row,"sha256":ASSETS[name]["sha256"],"data_after":DATA_ID},
                     sort_keys=True,separators=(",",":")))

if __name__ == "__main__":
    main()
'''
subset.extend(ast.parse(after_main).body)
after = ast.unparse(ast.Module(body=subset,type_ignores=[])) + "\n"
compile(after,"after_file_DRAFT.py","exec")
assert len(after.encode("utf-8")) < 24000
(B/"after_file_DRAFT.py").write_text(after,encoding="utf-8",newline="\n")
(B/"transport_host_DRAFT.py").write_bytes((W/"anyio_transport_host_DRAFT.py").read_bytes())

checker = '''"""Original deploy pre-copy check; no router operation, no synthetic test receipt."""
import hashlib
import json
from pathlib import Path
from types import ModuleType

R = Path("C:/Users/NSDAA/CRYPTO")
REL = REPLACE_REL
B = Path("\\\\\\\\?\\\\"+str(R/REL))
intent = json.loads((B/"ACTUAL_DEPLOY_INTENT.json").read_text(encoding="utf-8"))
ack_raw = (B/"ROOT_DEPLOY_ACK.json").read_bytes()
assert hashlib.sha256(ack_raw).hexdigest() == intent["ack_sha256"]
ack = json.loads(ack_raw)
raw = (B/"transport_host_DRAFT.py").read_bytes()
assert hashlib.sha256(raw).hexdigest() == ack["adapter_sha256"]
module = ModuleType("_finite_anyio_local_check")
module.__file__ = str(R/REL/"transport_host_DRAFT.py")
exec(compile(raw,module.__file__,"exec"),module.__dict__)
module.validate_ack(ack,intent["binding_sha256"],"DEPLOY_TEN_INPUTS",hashlib.sha256(raw).hexdigest())
module.bound_inputs(R/REL/"BOUND_TRANSPORT.json",intent["binding_sha256"])
print("EXACT_TEN_PUBLIC_INPUTS_AND_CURRENT_BOUND_QUALIFICATION_PASS")
'''.replace("REPLACE_REL",repr(REL))
compile(checker,"local_asset_check_DRAFT.py","exec")
(B/"local_asset_check_DRAFT.py").write_text(checker,encoding="utf-8",newline="\n")

templates = {
 "format":"anyio.transport-review-templates.v1", "status":"PREPARATION_ONLY_NO_MEASURED_IDENTITIES_NO_REMOTE_EFFECTS",
 "source_head":plan["source_head"], "source_tree":plan["source_tree"],
 "task_root":"/data/anyio-416-4e84e1947-20261112", "directories":["","inputs","inputs/scripts","inputs/deps","inputs/deps/locks","tmp"],
 "original_plan_sha256":hashlib.sha256(plan_raw).hexdigest(),
 "narrow_plan_changes":["Resolver stdout captured from original CLI; no remote out directory/file or controller file.",
                        "Native controller streamed on stdin. Per-entry after uses exact AST subset and original120s timeout.",
                        "Frozen Context uses dataclasses.replace only for transparent original-runner observation."],
 "future_files_only":{
  "CURRENT_NATIVE_IDENTITY.json":"Actual observe-identity output. No placeholder identity is accepted.",
  "ACTUAL_IMAGE_JOIN.json":{"format":"root.anyio-current-image-join.v1","status":"MEASURED_CURRENT","container":"trader-test","host":"trader@172.31.0.3","image_id":None,"original_routeros_receipt_sha256":None,"native_identity_sha256":None},
  "BOOTSTRAP_ENVELOPE.json":{"format":"anyio.native-envelope.v1","source_head":plan["source_head"],"data_id":[66304,22549396,1000,1000,488],"image_id":None,"image_receipt_sha256":None,"runs_id":None,"runner_lock_id":None,"directories":{},"files":{}},
  "ACTUAL_BOOTSTRAP.json":"Original bootstrap output; complete six directory IDs, no replacement adoption.",
  "BOUND_ENVELOPE.json":"BOOTSTRAP_ENVELOPE with exactly six original created directory IDs; files remains empty.",
  "ROOT_SOURCE_QUALIFICATION.json":{"format":"root.anyio-source-qualification.v1","source_head":plan["source_head"],"status":"QUALIFIED_FOR_NATIVE_RESOLUTION","current_pg_sha256":None,"integrated_review_sha256":None,"affected_local_sha256":None},
  "BOUND_TRANSPORT.json":"Exact binding schema in bound_inputs; every SHA supplied from actual archived original file.",
  "ROOT_DEPLOY_ACK.json":"Exact validate_ack schema; fixed DEPLOY_TEN_INPUTS action, one_attempt, binding and adapter SHA.",
  "ACTUAL_AFTER_CAPTURE.json":"capture_records; all actual original after outcomes/errors, never unrelated runner outputs.",
  "JOINED_ENVELOPE.json":"joined_envelope uses first original after file IDs only. Never reconstruct them from a fresh native read.",
  "ACTUAL_RESOLVE.json":"Actual original bounded native report, including exact base64 stdout/stderr, exit, pid/session/reap/group-empty.",
  "ROOT_CLEANUP_ACK.json":"Separate Root release binds archived ACTUAL_RESOLVE SHA + original JOINED_ENVELOPE SHA + helper SHA after validate_cleanup_capture.",
 },
 "future_original_runner_requests":[
  {"mode":"observe-identity","argv":["python3","-I","-B","-","observe-identity"],"stdin":"pinned native_maintenance_DRAFT.py bytes","timeout":120,"effects":"read-only metadata and transient existing lock hold"},
  {"mode":"bootstrap","argv":["python3","-I","-B","-","bootstrap","ACTUAL_BOOTSTRAP_ENVELOPE_JSON"],"stdin":"pinned helper bytes","timeout":120,"effects":"create exactly six directories after original identity/absence/lock checks; persist original IDs"},
  {"mode":"deploy","api":"transport_host_DRAFT.deploy_once(ROOT_DEPLOY_ACK, ackSHA, bindingSHA, wait_s=RootBound, capture={})","effects":"original PR170 held_lock + locked_command(deploy --manifest selected), exact10 entries; original tests/selfcheck/rollback/sync"},
  {"mode":"join","argv":["python3","-I","-B","-","join","ORIGINAL_JOINED_ENVELOPE_JSON"],"stdin":"pinned helper bytes","timeout":120,"effects":"read-only join against captured original file IDs"},
  {"mode":"resolve","argv":["python3","-I","-B","-","resolve","ORIGINAL_JOINED_ENVELOPE_JSON"],"stdin":"pinned helper bytes","timeout":660,"effects":"original native dry-run resolver only; own session600s + TERM5/KILL5/drain5, no installs"},
  {"mode":"cleanup","argv":["python3","-I","-B","-","cleanup","ORIGINAL_JOINED_ENVELOPE_JSON"],"stdin":"pinned helper bytes","timeout":120,"effects":"exact10 original files then six empty original dirs; unknown tmp/sidecar/name/ID => HOLD"},
 ],
 "execution_preconditions":["Root source PG/local scope qualification completed", "Root ends or explicitly dispositions SI9 protected window", "Root reviews exact generated finite helpers/controls", "New one-shot Root releases and actual current native/image/lock receipts", "Original sync mutex with no break/age bypass; Root queue reserved across separate actions", "Archive each original result before next action; nonzero/uncertain => HOLD, no retry"],
 "limitations":["No actual native acceptance. Windows controls model boundaries only.","Process group ownership covers the original cooperative pip session; unexpected daemon/session escape or missing pipe EOF remains HOLD.","615s is the explicit process/drain budget, not a hard scheduler wall; host660s timeout uncertainty requires HOLD.","Partial bootstrap/deploy or unknown TMPDIR remains retained; cleanup requires all ten first original file IDs and verified retired resolver. No catch-all cleanup.","No current lockfile mode/image/runner identity is assumed from history; any measurement mismatch requires Root disposition."],
 "remote_operations_performed":[],"tracked_files_changed":[],
}
(B/"REVIEW_TEMPLATES.json").write_text(json.dumps(templates,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"status":"PREPARATION_ONLY","native_bytes":len(source.encode()),"after_bytes":len(after.encode()),"asset_count":len(assets),"remote_operations":0}))
