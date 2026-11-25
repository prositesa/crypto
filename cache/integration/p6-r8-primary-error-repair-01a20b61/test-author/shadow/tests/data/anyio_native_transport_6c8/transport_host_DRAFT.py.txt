"""Preparation-only finite original-API adapter. Import performs no IO; no operational CLI."""
from __future__ import annotations

import contextlib
import base64
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
from types import ModuleType

R = Path("C:/Users/NSDAA/CRYPTO")
REL = ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8"
BASE = R / REL
CLI = R / ".claude/worktrees/run-p6-longpath-c186-pg/scripts/sync_state.py"
CLI_SHA = "ba251eee7f9d262899cdca42d5a8af49b377c2df12087f7989f9b1c5a957a6d9"
SELECTED = ".cache/sync-router/anyio-416-6c8fe9bc8-c186.json"
HEAD = "6c8fe9bc8b31f61f87768e94b0069b0bd38a5519"
LIMIT = 1048576


def require(ok, word):
    if not ok:
        raise ValueError(word)


def io(path):
    require(path.is_absolute() and path.is_relative_to(R) and ".." not in path.parts,
            "CANONICAL_PUBLIC_PATH_REQUIRED")
    return Path("\\\\?\\" + str(path)) if sys.platform == "win32" else path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pinned(path, expected):
    raw = io(path).read_bytes()
    require(digest(raw) == expected, "PINNED_PUBLIC_INPUT_CHANGED")
    return raw


@contextlib.contextmanager
def original_cli(raw):
    name = "_root_anyio_original_sync3a8"
    require(name not in sys.modules, "ORIGINAL_CLI_ALREADY_LOADED")
    module = ModuleType(name)
    module.__file__ = str(CLI)
    sys.modules[name] = module
    try:
        exec(compile(raw, str(CLI), "exec"), module.__dict__)
        yield module
    finally:
        if sys.modules.get(name) is module:
            del sys.modules[name]


class AfterObserver:
    """Observe exact after calls without changing original runner arguments/results/exceptions."""

    def __init__(self, original, expected):
        self.original = original
        self.expected = expected
        self.events = []

    def __call__(self, argv, **kwargs):
        name = self.expected.get(tuple(argv))
        try:
            done = self.original(argv, **kwargs)
        except BaseException as failure:
            if name is not None:
                self.events.append((name, None, failure))
            raise
        if name is not None:
            self.events.append((name, done, None))
        return done


def observed_file_ids(observer, assets):
    require(len(observer.events) == len(assets), "EXACT_ALL_ORIGINAL_AFTER_OBSERVATIONS_REQUIRED")
    result = {}
    for name, done, failure in observer.events:
        require(name in assets and name not in result and failure is None, "ORIGINAL_AFTER_FAILURE")
        require(type(done.code) is int and done.code == 0 and type(done.out) is bytes
                and type(done.err) is bytes and done.err == b"" and len(done.out) <= 8192,
                "BOUNDED_ORIGINAL_AFTER_SUCCESS_REQUIRED")
        record = json.loads(done.out)
        require(set(record) == {"format", "source_head", "name", "id", "sha256", "data_after"}
                and record["format"] == "anyio.after-file.v1" and record["source_head"] == HEAD
                and record["name"] == name and record["sha256"] == assets[name]["sha256"]
                and record["data_after"] == [66304,22549396,1000,1000,488],
                "ORIGINAL_AFTER_RECORD_MISMATCH")
        row = record["id"]
        require(type(row) is list and len(row) == 9 and all(type(v) is int for v in row),
                "ORIGINAL_AFTER_FILE_ID_REQUIRED")
        result[name] = row
    return result


def load_helper(raw):
    module = ModuleType("_root_anyio_native_finite")
    exec(compile(raw, "native_maintenance_DRAFT.py", "exec"), module.__dict__)
    return module


def joined_envelope(native, original, observer):
    bound = native.envelope(json.dumps(original), True)
    require(bound["files"] == {}, "ORIGINAL_FIRST_DEPLOY_ENVELOPE_REQUIRED")
    result = {**bound, "files":observed_file_ids(observer,native.ASSETS)}
    native.envelope(json.dumps(result),True)
    return result


def capture_records(capture):
    """Serialize only the exact after observations; original objects remain in caller capture."""
    observer = capture.get("after")
    records = []
    for name, done, failure in (() if observer is None else observer.events):
        row = {"name":name,"failure_type":None if failure is None else type(failure).__name__}
        if done is not None:
            require(type(done.out) is bytes and type(done.err) is bytes
                    and len(done.out) <= LIMIT and len(done.err) <= LIMIT,
                    "AFTER_CAPTURE_OVERFLOW_HOLD")
            row.update(code=done.code, stdout_b64=base64.b64encode(done.out).decode("ascii"),
                       stderr_b64=base64.b64encode(done.err).decode("ascii"))
        records.append(row)
    return {"format":"anyio.original-after-capture.v1","source_head":HEAD,"after":records,
            "original_exception_type":None if "original_exception" not in capture
            else type(capture["original_exception"]).__name__}


def validate_cleanup_capture(native, joined, raw):
    """Root must archive these exact bytes and bind their digest in a separate cleanup release."""
    require(type(raw) is bytes and len(raw) <= 3*LIMIT, "BOUNDED_RESOLVER_CAPTURE_REQUIRED")
    value = native.envelope(json.dumps(joined),True)
    require(set(value["files"]) == set(native.ASSETS), "ALL_ORIGINAL_FILE_IDS_REQUIRED")
    report = json.loads(raw)
    require(report.get("format") == "anyio.native-observation.v1" and report.get("mode") == "resolve"
            and report.get("source_head") == HEAD and report.get("files") == value["files"],
            "ORIGINAL_RESOLVER_FILE_JOIN_REQUIRED")
    state = report.get("resolver",{})
    require(state.get("session_verified") is True and state.get("reaped") is True
            and state.get("group_empty") is True and type(state.get("exit")) is int
            and type(state.get("pid")) is int and state["pid"] > 0 and state.get("pgid") == state["pid"],
            "OWN_RESOLVER_REAP_AND_EMPTY_GROUP_REQUIRED")
    require(state.get("pipes_eof") is True, "OWN_RESOLVER_PIPE_EOF_REQUIRED")
    for stream in ("stdout","stderr"):
        output = base64.b64decode(state[stream+"_b64"],validate=True)
        require(len(output) <= LIMIT and digest(output) == state[stream+"_sha256"],
                "EXACT_CAPTURE_BYTES_REQUIRED")
    return digest(raw)


def manifest_candidate(native, after_source, envelope):
    # Root has already joined actual bootstrap/image/runner receipts before rendering this.
    native.envelope(json.dumps(envelope), True)
    require(envelope["files"] == {}, "FIRST_DEPLOY_MUST_HAVE_NO_ADOPTED_FILES")
    source_root = "cache/" + REL.removeprefix(".cache/") + "/inputs/"
    test_root = "cache/" + REL.removeprefix(".cache/")
    entries = []
    compact = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    for position, name in enumerate(native.ASSETS):
        entries.append({
            "name": "anyio-input-" + str(position), "src": source_root+name,
            "dst": native.BASE+"/inputs/"+name, "mode": "0644", "restart": None,
            "test": {"cwd": test_root, "argv": ["{python}","-I","-B","local_asset_check_c186.py"]},
            "after": ["python3","-I","-B","-c",after_source,compact,name],
        })
    return {"format":1,"host":"trader@172.31.0.3","port":22,
            "identity":"~/.ssh/trader_vps_ed25519","auto_deploy":False,
            "inventory_roots":[native.BASE],"entries":entries}


def validate_ack(ack, binding, action, adapter_sha):
    expected = {
        "format":"root.anyio-native-maintenance-release.v1", "action":action,
        "source_head":HEAD, "one_attempt":True, "host":"trader@172.31.0.3:22",
        "adapter_sha256":adapter_sha, "binding_sha256":binding,
        "native_window":"ROOT_EXCLUSIVE_NO_SI9_OPERATION_OVERLAP",
    }
    require(type(ack) is dict and ack == expected, "NEW_EXACT_ROOT_RELEASE_REQUIRED")


def bound_inputs(binding_path, expected_sha):
    raw = pinned(binding_path, expected_sha)
    document = json.loads(raw)
    required = {"format","source_head","default_manifest_sha256","selected_manifest_sha256",
                "native_sha256","after_sha256","envelope_sha256","bootstrap_receipt_sha256",
                "image_receipt_sha256","source_qualification_sha256","local_controls_sha256",
                "local_checker_sha256"}
    require(type(document) is dict and set(document) == required
            and document["format"] == "anyio.bound-transport.v1" and document["source_head"] == HEAD,
            "EXACT_BOUND_TRANSPORT_SCHEMA_REQUIRED")
    for key in required-{"format","source_head"}:
        value=document[key]
        require(type(value) is str and len(value)==64 and all(c in "0123456789abcdef" for c in value)
                and int(value,16)!=0, "ACTUAL_BOUND_RECEIPT_REQUIRED")
    pinned(R/".cache/sync-router/manifest.json",document["default_manifest_sha256"])
    pinned(R/SELECTED,document["selected_manifest_sha256"])
    native=pinned(BASE/"native_maintenance_DRAFT.py",document["native_sha256"])
    after=pinned(BASE/"after_file_DRAFT.py",document["after_sha256"])
    envelope=pinned(BASE/"BOUND_ENVELOPE.json",document["envelope_sha256"])
    pinned(BASE/"local_asset_check_c186.py",document["local_checker_sha256"])
    receipts = {}
    for field,name in [("bootstrap_receipt_sha256","ACTUAL_BOOTSTRAP.json"),
                       ("image_receipt_sha256","ACTUAL_IMAGE_JOIN.json"),
                       ("source_qualification_sha256","ROOT_SOURCE_QUALIFICATION.json"),
                       ("local_controls_sha256","original-deploy-r2-v1/LOCAL_CONTROLS.json")]:
        receipts[field] = json.loads(pinned(BASE/name,document[field]))
    helper = load_helper(native)
    bound = helper.envelope(envelope.decode("utf-8"), True)
    require(bound["files"] == {}, "DEPLOY_CANNOT_ADOPT_INSTALLED_FILES")
    boot = receipts["bootstrap_receipt_sha256"]
    require(boot.get("format") == "anyio.native-observation.v1" and boot.get("mode") == "bootstrap"
            and boot.get("status") == "DIRECTORIES_CREATED_ONLY" and boot.get("source_head") == HEAD
            and boot.get("directories") == bound["directories"]
            and boot.get("created") == [{"relative":n,"state":"CREATED","id":bound["directories"][n]}
                                      for n in helper.DIRS], "ORIGINAL_BOOTSTRAP_JOIN_REQUIRED")
    image = receipts["image_receipt_sha256"]
    require(image.get("format") == "root.anyio-current-image-join.v1"
            and image.get("status") == "MEASURED_CURRENT" and image.get("container") == "trader-test"
            and image.get("host") == "trader@172.31.0.3" and image.get("image_id") == bound["image_id"]
            and document["image_receipt_sha256"] == bound["image_receipt_sha256"],
            "CURRENT_IMAGE_RECEIPT_JOIN_REQUIRED")
    qualification = receipts["source_qualification_sha256"]
    require(qualification.get("format") == "root.anyio-source-qualification.v1"
            and qualification.get("source_head") == HEAD
            and qualification.get("status") == "QUALIFIED_FOR_NATIVE_RESOLUTION",
            "ROOT_CURRENT_SOURCE_QUALIFICATION_REQUIRED")
    for field in ("current_pg_sha256", "integrated_review_sha256", "affected_local_sha256"):
        row = qualification.get(field)
        require(type(row) is str and len(row) == 64 and all(c in "0123456789abcdef" for c in row)
                and int(row,16) != 0, "ACTUAL_SOURCE_QUALIFICATION_RECEIPTS_REQUIRED")
    controls = receipts["local_controls_sha256"]
    require(controls.get("format") == "anyio.transport-local-controls.v1"
            and controls.get("status") == "PASS_PREPARATION_ONLY"
            and controls.get("native_sha256") == document["native_sha256"]
            and controls.get("after_sha256") == document["after_sha256"]
            and controls.get("host_sha256") == digest(io(Path(__file__)).read_bytes()),
            "CURRENT_LOCAL_TRANSPORT_CONTROLS_REQUIRED")
    for name, row in helper.ASSETS.items():
        raw = pinned(BASE/"inputs"/name, row["sha256"])
        require(len(raw) == row["bytes"], "EXACT_PUBLIC_INPUT_LENGTH_REQUIRED")
    actual_manifest = json.loads(pinned(R/SELECTED,document["selected_manifest_sha256"]))
    require(actual_manifest == manifest_candidate(helper,after.decode("utf-8"),bound),
            "EXACT_FINITE_MANIFEST_REQUIRED")
    return document,native,after,envelope


def deploy_once(ack_path, ack_sha256, binding_sha256, *, wait_s, capture):
    """Future Root-only entry. No bootstrap/native resolution/cleanup is hidden in this deploy."""
    require(type(wait_s) in (int,float) and 0 < wait_s <= 7200, "FINITE_MUTEX_WAIT_REQUIRED")
    require(type(capture) is dict and capture == {}, "EMPTY_CALLER_CAPTURE_REQUIRED")
    adapter_sha=digest(io(Path(__file__)).read_bytes())
    require(ack_path == BASE/"original-deploy-r2-v1/ROOT_DEPLOY_ACK.json", "EXACT_ROOT_ACK_PATH_REQUIRED")
    validate_ack(json.loads(pinned(ack_path,ack_sha256)),binding_sha256,"DEPLOY_TEN_INPUTS",adapter_sha)
    intent=io(BASE/"original-deploy-r2-v1/ACTUAL_DEPLOY_INTENT.json")
    with intent.open("x",encoding="utf-8") as stream:
        json.dump({"one_attempt":True,"ack_sha256":ack_sha256,"binding_sha256":binding_sha256},stream)
    binding_path=BASE/"original-deploy-r2-v1/BOUND_TRANSPORT.json"
    with original_cli(pinned(CLI,CLI_SHA)) as cli:
        args=cli.build_parser().parse_args(["deploy","--repo",str(R),"--yes","--manifest",SELECTED])
        host=cli.Host()
        ctx=cli.make_context(args.repo,runner=host.runner,environ=host.environ,home=host.home,
                             system=host.system,create=True,allow_deletions=False)
        require(ctx.repo==R and ctx.common==R/".git" and ctx.git_dir==R/".git",
                "ORIGINAL_CANONICAL_CONTEXT_REQUIRED")
        with cli.held_lock(ctx,wait_s,break_lock=False):
            _,native,_,raw_envelope=bound_inputs(binding_path,binding_sha256)
            manifest=cli.load_manifest(ctx,SELECTED)
            require(manifest.host=="trader@172.31.0.3" and manifest.port==22 and not manifest.auto_deploy
                    and not manifest.refused and len(manifest.entries)==10, "EXACT_SELECTED_MANIFEST_REQUIRED")
            command=cli.quote_argv(["python3","-I","-B","-","preflight",raw_envelope.decode()])
            argv=cli.ssh_argv(manifest,ctx.home,command,cli.openssh_tool(ctx,"ssh"))
            done=ctx.runner(argv,env=ctx.env,stdin=native,timeout=120.0)
            capture["preflight"] = done
            require(done.code==0 and not done.err and len(done.out)<=8192, "FRESH_NATIVE_PREFLIGHT_REQUIRED")
            pre=json.loads(done.out)
            require(pre.get("status")=="FRESH_EMPTY_TASK_OBSERVED" and pre.get("source_head")==HEAD,
                    "FRESH_EMPTY_TASK_REQUIRED")
            expected={tuple(cli.ssh_argv(manifest,ctx.home,cli.quote_argv(e.after),
                                        cli.openssh_tool(ctx,"ssh"))):e.dst.split("/inputs/",1)[1]
                      for e in manifest.entries}
            observer=AfterObserver(ctx.runner,expected)
            observed_ctx = replace(ctx, runner=observer)
            capture["after"] = observer
            try:
                result=cli.locked_command(observed_ctx,args,host)
            except BaseException as failure:
                capture["original_exception"] = failure
                raise
            capture["original_result"] = result
            # Return original outcomes untouched. Root archives all observed Done objects,
            # then joins their original file IDs before any resolver or cleanup release.
            bound_inputs(binding_path,binding_sha256)
            return result


if __name__=="__main__":
    raise SystemExit("DRAFT_ONLY: no operational CLI; Root exact release required")
