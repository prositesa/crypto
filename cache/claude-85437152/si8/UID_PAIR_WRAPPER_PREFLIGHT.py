"""Read-only exact Git/spec preflight; no product imports, tests, credential or environment reads."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path

r = Path("C:/Users/NSDAA/CRYPTO")
base = "2ab432a65a23dc9fb0f77b55489b8b9e5380c4c8"
main = "921d10bf280cffb8b1d679e1ad91200481e11fcf"
names = ["deploy/router/supervisor_image.py", "deploy/router/supervisor.py", "deploy/router/safebox_state.py", "deploy/router/wrappers.sh", "deploy/router/Dockerfile", "src/trader_safebox/sbx.py", "src/trader_safebox/approve/pairing.py", "src/trader_safebox/gate/rootsock.py", "src/trader_safebox/gate/conn.py", "src/trader_safebox/data/peers.toml"]
inputs = {}
raws = {}
for name in names:
    raw = subprocess.check_output(["git", "-C", str(r), "show", base + ":" + name])
    latest = subprocess.check_output(["git", "-C", str(r), "show", main + ":" + name])
    raws[name] = raw
    inputs[name] = {"sha256": hashlib.sha256(raw).hexdigest(), "main_same": latest == raw}
plan = r / ".cache/si-design/PLAN.md"
plan_raw = plan.read_bytes()
image_tree = ast.parse(raws[names[0]].decode("utf-8"))
kernel_pin = next(ast.literal_eval(node.value) for node in image_tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "KERNEL_SHA")
assert kernel_pin == hashlib.sha256(raws[names[1]]).hexdigest()
record = {
    "format": "uid.si8.root-pair-client-preflight.v1", "qualification": "READONLY_CODE_CONTRACT_NO_IMPLEMENTATION_OR_ACCEPTANCE",
    "source_baseline": base, "canonical_main_observed": main,
    "important_baseline_difference": "Main921 does not yet contain safebox wrapper/init or SI8 composition. Use retained2ab/43b delivery, not mutable main or a duplicate server implementation.",
    "effective_plan": {"path": str(plan), "sha256": hashlib.sha256(plan_raw).hexdigest(), "anchors": ["4.4 lines531: Root0700 private root.sock UID0/nonzero PID", "4.8 lines818..833: nonsecret display ID, source/device/age, Root y/n, no tokens", "SI8 lines2052..2092", "SI9 lines2094+: IMAGE/root wrapper ownership", "SI AMENDMENT FV lines3619+: SI8 read-only product matrix, does not alter pairing"], "superseding": "User Linux-only runtime and Q-SI3-1/A3 retained kernel/vault custody until SI9 remain; no new Core writes or later product-family writer scope. Existing M84/M85/FINAL-TRAIN focused-check rules remain."},
    "inputs": inputs, "kernel_sha": kernel_pin,
    "already_implemented": ["wrappers.sh Root-only0700 trader-safebox forwarding mode and Docker installation exist in2ab; shell unsets vault env without reading it", "IMAGE wrapper branch currently routes ALL safebox args to init, so pair cannot reach server", "sbx._root_table registers Pairing.root_handlers only when original web stores exist; malformed -> refused ARGS, duplicate verbs refuse", "Pairing root list/approve/reject actual reducers and durable store already exist; do not duplicate them", "root.sock generic persistent v1 frame and kernel-native Root/PID-namespace admission already exist"],
    "ABI": {"CLI": ["trader-safebox pair list", "trader-safebox pair approve XXX-XXX", "trader-safebox pair reject XXX-XXX"], "request": {"pair.list": {}, "pair.approve/reject": {"display_id": "original six unambiguous base32 characters formattedXXX-XXX"}}, "root_frame": "4-byte big-endian length + canonical ASCII JSON {payload:{...},v:1,verb:pair.*}; exact duplicate-free closed outer object; frame<=65536/frame deadline1000ms; idle300s/oneRootconnection from actual peers.toml", "list_reply": "{pending:[{display_id,source,device,age_s}]} <=3; no pre-token/cookie/hash/phrase/key", "decision_reply": "{decision:APPROVED|REJECTED,device,display_id,source} or {refused:UNKNOWN}; malformed request yields{refused:ARGS}", "prompt": "Resolve exact pending code, repeat bounded printable source/device and ask y/n before a state-changing call; n/EOF/invalid confirmation sends no approve/reject. Root approval is not device pairing: browser finish remains original producer.", "privacy": "Print only exact typed allowlisted reply members; printableASCII device<=40, allowed IP, display code and nonnegative integer age (not bool); unknown/extra fields refuse, never echo raw frames/errors."},
    "smallest_nodes": [
        {"file": "deploy/router/supervisor_image.py", "nodes": "_wrapper safebox closed pair dispatch +new _sbox_pair +finite module Protocol", "reuse": "load_kernel, _sbox_live_role, _sbox_program, _image_module; original init/import/vps behavior inverse held"},
        {"file": "deploy/router/safebox_state.py", "nodes": "new closed run_pair +plain pair-only frame exchange/typed public output/prompt", "reuse": "original fixed ADDRESS, _peer/_stamp/_now, FRAME_LIMIT/FRAME_NS, ancillary-rejecting _reply_piece/_ReplyReader, NativeClock and LIVE-role callback. No init/import control files/fds or vault read."},
        {"file": "NEW tests/unit/deploy/test_safebox_pair_client.py", "nodes": "one whole real client/composed-root proof and focused refusals/unknown outcomes", "reuse": "existing image wrapper/init custody fixtures and actual SI8 composed socket/Pairing stores; model-only proofs separated from genuine native UID/namespace controls"}
    ],
    "critical_transport_boundary": "Do NOT expand/reuse old _exchange verb allowlist blindly: it sends three SCM_RIGHTS metadata fds and requires reader.eof, while pair generic serve_root is persistent. Pair sends no fds, reads one original bounded correlated reply and closes its own connection; no EOF wait that would convert a committed decision into idle timeout.",
    "ownership_currentness": "Linux actual effective/real/savedRoot UID/GID +private path/mount; authenticate original IMAGE/bootstrap/source and LIVE sbox role before exchange, actual SO_PEERCRED1010/nonzero PID, original parent-generation and PID namespace (_peer), and repeat same role/daemon/root generation after each await/exchange/prompt. No environment role string/callerbool/fake approved-receipt authorization.",
    "unknown_effects": "No automatic retry of approve/reject after bytes may have been sent. Timeout/partial/malformed/peer change is nonzero fixed UNCONFIRMED, never approval/paired success. Fresh list is DATA only; declined/UNKNOWN/ARGS does not return success. Operator resolves browser status/actual pending state before another act.",
    "finite_ABI_limitation": "Current server decides only by display_id and list exposes no immutable request_id. It cannot atomically prove that a post-prompt decision names the exact same pending request if its code expires and is later reused. Do not claim that guarantee; Root can accept existing spec code semantics with bounded/fresh preview or release a precise conditional-decision cofactor if required. No server/schema change is authorized here.",
    "kernel_disposition": "No proposed supervisor.py delta: existing NativeClock/role identity/Root helpers suffice. KERNEL_SHA must stay actual current kernel hash unless a concrete kernel node really changes. IMAGE/root client bytes will require exact context/image/release qualification later; no build/deploy is authorized by this preflight.",
    "reusable_tests": ["tests/safebox/approve/test_sbx_si8.py original actual composed socket flow +ARGS/no-web/duplicate/store lifetime tests", "tests/safebox/approve/test_pairing.py original source binding/TTL600/caps3+10/token replay/device finish privacy", "tests/safebox/gate/test_admission.py +test_conn.py +rootsock-related generic matrix tests", "tests/unit/deploy/test_safebox_init_root.py and test_safebox_init_custody.py original Role/source/peer/frame/reap proofs; import/init cases stay held"],
    "new_controls": ["actual original composed Pairing start -> client list -> n no effect -> y approve/reject -> browser original finish; no token printed", "wrongRole/UID/GID/PIDnamespace/generation/source/mount/foreigndaemon refuse before request", "closed CLI/cardinality/code parser no otherverb/path/env/payload", "partial headers/body, oversize, duplicate keys, bool integers, wrongverb/extra fields/rights/truncation/peer swap refuse and close owned descriptors", "server commits then observer loses reply -> fixed unknown/no retry; restore original healthy operation", "same-code expired/reused prompt is explicit limitation/conditional-cofactor decision, not faked success"],
    "native_or_tests_run": False, "source_or_HF_changed": False, "ready": False,
}
target = Path(__file__).with_suffix(".json")
with target.open("x", encoding="utf-8") as output:
    output.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
print(target)
print(hashlib.sha256(target.read_bytes()).hexdigest())
print("Plan", record["effective_plan"]["sha256"], "kernel", kernel_pin)
