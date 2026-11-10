"""Read-only measurement frontier while awaiting E11's immutable final KIT."""
import hashlib
import json
from pathlib import Path

b = Path(__file__).parent
files = ["KIT_TAKEOVER_SOURCE_PACKET.json", "KIT_ROOT_NAMESPACE_AND_LOG_MEASUREMENT_CONTRACT.json", "kit/render_kit.py", "kit/KIT.json", "kit/KIT-STAGE1.json", "kit/01-setup.rsc", "kit/02-probe.rsc", "kit/09-rollback.rsc", "kit/10-files.rsc", "kit/U0-read-only.txt", "kit/U6-shell.txt", "kit/S-probe.rsc", "kit/KIT-SI9-ROUTE-B.md"]
inputs = {}
for name in files:
    raw = (b / name).read_bytes()
    inputs[name] = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
record = {
    "format": "uid.si9b.kit-measurement-frontier.v1",
    "qualification": "READONLY_SOURCE_PREFLIGHT_NOT_IMMUTABLE_FINAL_KIT_REVIEW",
    "inputs": inputs,
    "ownership": "UID does not edit KIT; E11 final rebind is active. Current renderer was observed using Source637 while historical f2d packet remains retained. No moving bytes are called frozen.",
    "frontiers": [
        {"before": "Any user effect", "required": "Root exclusive .3 window, no .4/.5; actual U0 CLI syntax/properties and existing namespace/collisions; filled stage1 only01 and original immutable assets", "unknown_action": "HOLD; no unresolved VERIFY handed to user"},
        {"before": "U1 extraction and subsequent role", "required": "Native prepare owns every fixed source/root/layer directory; original /data mode0750 UID1000 and all root/mount owner+ID witnesses. U1 actual newly-created STOPPED rows/mount modes and post-extraction Q3 compare original native IDs/modes before U2", "unknown_action": "HOLD on mode/identity drift; only original Root-governed restore, never fresh shape adoption or automatic chmod"},
        {"before": "Post-U1 final transfer/U2", "required": "Preserve original01 and tar ID/hash plus original xfer parent ID5; actual read-only final transfer capture, Root reviewed exact final14 bytes/U1/source/image and PRE_U2 ACK, then authenticated observation", "unknown_action": "HOLD without actual capture/RootACK; final KIT cannot silently replace stage1"},
        {"before": "Accept any U2 probe window", "required": "Actual logging memory action/capacity/stop-on-full/topic/regex/prefix routing and chronological marker retention; all11 exact BEGIN/END windows with emitted count and one unique original marker; complete original census and one actual source-owned CHILD_WAIT_RESULT0", "unknown_action": "4096 is only a design floor, not measured capacity or max. Missing/truncated/duplicate marker/results HOLD. Whole-container exit remains UNMEASURED, never inferred from STOPPED or child0"},
        {"before": "Any KIT10 deletion", "required": "Original U0 carrier container ID/root/image/mount assignment + exactly one original /data mount ID/list/rawsrc/dst/mode; genuine inspected image getter; same fields in both complete all-container/mount/config censuses. Original U1 run FILE ID/creation metadata mapped by Root to original native six-root witnesses and accepted transition", "unknown_action": "HOLD if missing/changed or if ANY other same-carrier/foreign ancestor/in-target reference exists; carrier never altered/removed"},
        {"before": "Native retirement/final acceptance", "required": "Root current U9 disposition, accepted complete O6/late-leaf identities, strict before-effect complete name/owner join and post-user opaque-root absence; actual final native absence of layout/xfer/opaque prefix", "unknown_action": "No recursive native image walk/removal; unresolved opaque rootfs or cleanup debt HOLD, no GREEN"}
    ],
    "bounded_source_observations": [
        "01 has no /file add and explicitly requires precreated23 fixed paths; actual extractor mode behavior is still unmeasured.",
        "02 waits natural producer completion within old40s+30x5s budget, checks actual child result; S-probe stop is separate retirement, never exit evidence.",
        "10 checks exact carrier before tar effect and again in both complete reference passes; all other mount rows pass original strict ancestor/descendant census.",
        "09 retains exact stopped/root/mount-mode/env-value guards; original 253/83 evidence reused, not rerun.",
        "U6 uses no-clobber fixed captures and exact stdout/stderr framing; capture paths remain explicit ephemeral rootfs debt.",
        "Final immutable E11 manifest/file parity and complete renderer delta remain pending; this artifact declares no new CLOSED review or native fact."
    ],
    "ready": False, "source_edits": False, "tests_or_native_executed": False,
}
target = b / "UID_KIT_MEASUREMENT_FRONTIER_READONLY.json"
with target.open("x", encoding="utf-8") as output:
    output.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
print(target)
print(hashlib.sha256(target.read_bytes()).hexdigest())
