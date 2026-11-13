from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))

source = '''"""Root one-shot original bootstrap API. Import and main perform no operation.

Requires the still-missing current RouterOS image join. No deploy, package
resolution, install, role start or cleanup is hidden in this entry.
"""
from pathlib import Path
from types import ModuleType
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
BASE = R / "RELATIVE_BASE"
OBSERVER_SHA = "2e19bbd22bf6d6559dbc0cebb8e0fa8d616b934ada6aad10117c8b4d481577c1"
OBS_BIND_SHA = "57e942edddc8cb8cba121ca5238adcbd614ea8fe15adc568253dd9fb72647551"
IDENTITY_SHA = "2c4be32e92c8c02ec6eed982c86f81cba130c34b590f86614db39a645c242c3b"
IDENTITY_RESULT_SHA = "0f50a3aaf5db31f4a5396de5b3180fe326da38bd648559ca12309b5d066156b9"
HEAD = "6c8fe9bc8b31f61f87768e94b0069b0bd38a5519"
EXPECTED_IMAGE = "f4a9c3f03d727dd705729aacfafead02af33b4f8fa852d17be0f933a43974d47"
ACTION = "BOOTSTRAP_DIRECTORIES"

def load_observer():
    p = BASE / "observe_identity_attempt2.py"
    raw = Path("\\\\\\\\?\\\\" + str(p)).read_bytes()
    if hashlib.sha256(raw).hexdigest() != OBSERVER_SHA:
        raise ValueError("ORIGINAL_OBSERVER_CHANGED")
    module = ModuleType("_root_reused_identity_inputs")
    module.__file__ = str(p)
    exec(compile(raw, str(p), "exec"), module.__dict__)
    return module

def inputs(observer, host, binding_sha):
    native = observer.inputs(host, OBS_BIND_SHA)
    binding = json.loads(host.pinned(BASE / "ROOT_BOOTSTRAP_BINDING.json", binding_sha))
    host.require(set(binding) == {"format", "source_head", "identity_sha256", "image_receipt_sha256", "envelope_sha256"}
                 and binding["format"] == "root.anyio-bootstrap-binding.v1"
                 and binding["source_head"] == HEAD
                 and binding["identity_sha256"] == IDENTITY_SHA, "EXACT_BOOTSTRAP_BINDING_REQUIRED")
    identity = json.loads(host.pinned(BASE / "CURRENT_NATIVE_IDENTITY_ATTEMPT2.json", IDENTITY_SHA))
    observed = json.loads(host.pinned(BASE / "ACTUAL_OBSERVE_RESULT_ATTEMPT2.json", IDENTITY_RESULT_SHA))
    host.require(observed["exit"] == 0 and observed["remote_requests"] == 1
                 and identity["status"] == "CURRENT_EXISTING_IDENTITIES_OBSERVED", "ORIGINAL_ACTUAL_IDENTITY_REQUIRED")
    image = json.loads(host.pinned(BASE / "ACTUAL_IMAGE_JOIN.json", binding["image_receipt_sha256"]))
    host.require(image.get("format") == "root.anyio-current-image-join.v1"
                 and image.get("status") == "MEASURED_CURRENT" and image.get("container") == "trader-test"
                 and image.get("host") == "trader@172.31.0.3" and image.get("image_id") == EXPECTED_IMAGE,
                 "CURRENT_ORIGINAL_CARRIER_IMAGE_REQUIRED")
    raw = host.pinned(BASE / "BOOTSTRAP_ENVELOPE.json", binding["envelope_sha256"])
    value = host.load_helper(native).envelope(raw.decode("utf-8"), False)
    host.require(value["runs_id"] == identity["runs_id"] and value["runner_lock_id"] == identity["runner_lock_id"]
                 and value["data_id"] == identity["data_id"] and value["image_id"] == EXPECTED_IMAGE
                 and value["image_receipt_sha256"] == binding["image_receipt_sha256"] and value["files"] == {},
                 "ORIGINAL_IDENTITY_IMAGE_ENVELOPE_JOIN_REQUIRED")
    return native, raw

def bootstrap_once(ack_sha, binding_sha):
    observer = load_observer()
    host = observer.original_adapter()
    path = BASE / "bootstrap_once_DRAFT.py"
    host.require(Path(__file__) == path, "EXACT_BOOTSTRAP_CALLER_REQUIRED")
    caller_sha = host.digest(host.io(path).read_bytes())
    ack_path = BASE / "ROOT_BOOTSTRAP_ACK.json"
    host.validate_ack(json.loads(host.pinned(ack_path, ack_sha)), binding_sha, ACTION, caller_sha)
    native, raw = inputs(observer, host, binding_sha)
    names = ("ACTUAL_BOOTSTRAP_INTENT.json", "ACTUAL_BOOTSTRAP_RESULT.json", "ACTUAL_BOOTSTRAP.json",
             "ACTUAL_BOOTSTRAP.stdout.bin", "ACTUAL_BOOTSTRAP.stderr.bin")
    host.require(all(not host.io(BASE / n).exists() for n in names), "BOOTSTRAP_ALREADY_ATTEMPTED_HOLD")
    state = {"one_attempt": True, "source_head": HEAD, "action": ACTION, "caller_sha256": caller_sha,
             "ack_sha256": ack_sha, "binding_sha256": binding_sha, "remote_requests": 0, "status": "HOLD"}
    observer.exclusive(host, names[0], (json.dumps(state, sort_keys=True) + "\\n").encode("utf-8"))
    try:
        with host.original_cli(host.pinned(host.CLI, host.CLI_SHA)) as cli:
            original = cli.Host()
            ctx = cli.make_context(R, runner=original.runner, environ=original.environ, home=original.home,
                                   system=original.system, create=False, allow_deletions=False)
            host.require(ctx.repo == R and ctx.common == R / ".git" and ctx.git_dir == R / ".git",
                         "ORIGINAL_CANONICAL_CONTEXT_REQUIRED")
            with cli.held_lock(ctx, 3600.0, break_lock=False):
                host.require(inputs(observer, host, binding_sha) == (native, raw), "BOOTSTRAP_INPUT_CHANGED")
                host.pinned(path, caller_sha); host.pinned(ack_path, ack_sha)
                manifest = cli.parse_manifest({"format": 1, "host": "trader@172.31.0.3", "port": 22,
                    "identity": "~/.ssh/trader_vps_ed25519", "auto_deploy": False,
                    "inventory_roots": ["/data/anyio-416-6c8fe9bc8-20261112"], "entries": []}, R)
                host.require(not manifest.refused and not manifest.entries and not manifest.auto_deploy
                             and manifest.host == "trader@172.31.0.3" and manifest.port == 22, "EXACT_BOOTSTRAP_TARGET_REQUIRED")
                argv = cli.ssh_argv(manifest, ctx.home, cli.quote_argv(["python3", "-I", "-B", "-", "bootstrap", raw.decode("utf-8")]), cli.openssh_tool(ctx, "ssh"))
                state["remote_requests"] = 1
                done = ctx.runner(argv, env=ctx.env, stdin=native, timeout=120.0)
                host.require(type(done.code) is int and type(done.out) is bytes and type(done.err) is bytes, "ORIGINAL_DONE_REQUIRED")
                state.update(exit=done.code, stdout_bytes=len(done.out), stderr_bytes=len(done.err),
                             stdout_sha256=host.digest(done.out), stderr_sha256=host.digest(done.err))
                host.require(len(done.out) <= 1048576 and len(done.err) <= 1048576, "BOOTSTRAP_CAPTURE_OVERFLOW_HOLD")
                observer.exclusive(host, names[3], done.out); observer.exclusive(host, names[4], done.err)
                host.require(inputs(observer, host, binding_sha) == (native, raw), "BOOTSTRAP_INPUT_CHANGED_AFTER")
                host.pinned(path, caller_sha); host.pinned(ack_path, ack_sha)
                host.require(done.code == 0 and done.err == b"", "ORIGINAL_BOOTSTRAP_FAILED")
                result = json.loads(done.out)
                helper = host.load_helper(native)
                value = json.loads(raw)
                bound = helper.envelope(json.dumps({**value, "directories": result.get("directories")}), True)
                host.require(result.get("format") == "anyio.native-observation.v1" and result.get("mode") == "bootstrap"
                             and result.get("source_head") == HEAD and result.get("status") == "DIRECTORIES_CREATED_ONLY"
                             and result.get("created") == [{"relative": n, "state": "CREATED", "id": bound["directories"][n]} for n in helper.DIRS],
                             "EXACT_ORIGINAL_CREATED_DIRECTORY_RECEIPT_REQUIRED")
                observer.exclusive(host, names[2], done.out)
                state["status"] = "ORIGINAL_BOOTSTRAP_CAPTURED_NO_DEPLOY"
                return done
    except BaseException as failure:
        state.update(status="HOLD_PRESERVE_ALL_EVIDENCE_AND_ANY_CREATED_DIRECTORIES", failure_type=type(failure).__name__)
        raise
    finally:
        observer.exclusive(host, names[1], (json.dumps(state, sort_keys=True) + "\\n").encode("utf-8"))

if __name__ == "__main__":
    raise SystemExit("PREPARATION_ONLY: current image plus exact Root release required")
'''.replace('RELATIVE_BASE',B.relative_to(R).as_posix())
path=B/'bootstrap_once_DRAFT.py'
assert not io(path).exists()
compile(source,str(path),'exec')
with io(path).open('xb') as f:f.write(source.encode('utf-8'))
assert io(path).read_bytes() == source.encode('utf-8')
note={'utc':datetime.now(timezone.utc).isoformat(),'status':'PREPARED_NOT_EXECUTED_NO_ACK','caller_sha256':hashlib.sha256(source.encode('utf-8')).hexdigest(),'original_identity_sha256':'2c4be32e92c8c02ec6eed982c86f81cba130c34b590f86614db39a645c242c3b','missing':'Fresh user RouterOS image-id output; ACTUAL_IMAGE_JOIN/BOOTSTRAP_ENVELOPE/binding/ACK absent','fixed_scope':'Exactly original c0e helper bootstrap, six new 0700 directories under one absent task basename on test .3, original CLI mutex/SSH runner and native custody recheck; no upload/install/deploy/resolve/cleanup','pending_user_command':':put [/container/get [/container/find where name="trader-test"] image-id]'}
with io(B/'BOOTSTRAP_PREPARATION_20261113.json').open('x',encoding='utf-8') as f:json.dump(note,f,indent=2);f.write('\n')
print(json.dumps(note),flush=True)
