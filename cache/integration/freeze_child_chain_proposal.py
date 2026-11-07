from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
TASK = ROOT / ".claude/worktrees/p5-native-reconciliation-runtime"
Q = ROOT / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1"
targets = {
    "src/trader_domain/recon_model.py": ["_compare_algo", "_rows", "ReadSet", "SegmentReads", "CapturedRead", "recon_report"],
    "src/trader_domain/exec_machine.py": ["_algo_native", "_algo_engine_native", "_algo_engine", "apply_algo_evidence"],
    "src/trader_domain/exec_publication.py": ["ReconPublicationData", "_recon_bytes"],
    "src/trader/sys/service/recon_runtime.py": ["capture_pass", "_query_orders", "_check_native_algo_selections", "publish_pass", "_publish_full_owned", "_validate_full_pass", "_validate_native_algo_commit"],
    "src/trader/store/repos/reconciliation.py": ["record"],
}
frozen = {}
for filename, names in targets.items():
    raw = (TASK/filename).read_bytes()
    tree = ast.parse(raw.decode("utf-8"))
    matches = {}
    for name in names:
        found = [node for node in ast.walk(tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name==name]
        assert len(found)==1,(filename,name)
        matches[name] = {"lineno":found[0].lineno,"AST_sha256":hashlib.sha256(ast.dump(found[0],include_attributes=False).encode("utf-8")).hexdigest()}
    frozen[filename] = {"sha256":hashlib.sha256(raw).hexdigest(),"nodes":matches}
proposal = {
    "status":"PROPOSAL_ONLY/FROZEN_ORIGINAL_SOURCE/NATIVE0/NO_CHILD_PRODUCT_EDIT",
    "owner":"/root/recon_takeover actual Source PR156; parent134 separate",
    "head":"aaf98729cc5e10d4fa8a7a95ccc410a68572917b",
    "product":"b27903ee021bc969a12e50632b27d88b82734f4c",
    "frozen_originals":frozen,
    "measured_source_chain":[
        "Original _compare_algo ALWAYS appends exact (old,parent_after,AlgoEvidence,parent_effects) and c.algo_updates parent_after. Source._query_orders obtains this exact sidecar from original compare; Source keeps references/order. No original comparator/Domain/engine file edit proposed.",
        "Original AlgoEngineEvidence consumes a bound selected parent client but native VenueOrder is selected by actual opaque child_order_id. _algo_engine_native validates original scope/key/family and _algo_engine validates exact child ID/cumulative/time priority, preserving original IDs/deadlines. No derived child CID.",
        "Therefore child.before MUST be exact parent.after, not original before; it is a second causal step on SAME slot, different from multiple distinct original current/retired targets. Existing group-v1 unique-original-slot contract cannot be relaxed or silently given the final child after while dropping the parent.",
        "ReadSet/SegmentReads/CapturedRead preserve actual packet receive mono and native rows. Original _rows requires complete+trustworthy+tuple/type/scope. Candidate data comes only from original captured orders/all_orders, no newGET, host sample, reconstructed receive or freshest-wins policy.",
        "Original recon_report persists actual working orders and verdict report but NOT complete ReadSet/history/receive timestamps. PreparedReconPublication pass hash is computed from canonical full ReconPublicationData including ReadSet. To retain replay-verifiable receive origin without repeating the full packet for each Cover, proposal adds ONE closed source-publication metadata record per actual pass IN SAME FULL, hash-equal to real prepared pass; chain records reference it."
    ],
    "new_nodes_by_file":{
        "src/trader/sys/service/recon_runtime.py":["_NativeCapturedAlgoChild","_NativeCapturedAlgoChain","_capture_native_algo_children","_validate_native_algo_children","closed single|group|chain stage consumption in existing capture/preparation/FULL/receipt/install/projection nodes"],
        "src/trader/execution/protection.py":["_NativeReconAlgoChainPreparation","_prepare_native_recon_algo_chain","_check_native_recon_algo_chain","_abort_native_recon_algo_chain","_install_native_recon_algo_chain","_retire_native_recon_algo_chain"],
        "src/trader/store/repos/recon_runtime.py":["NativeAlgoSourceRead","NativeAlgoChildStep","NativeAlgoTargetChain","NativeAlgoChainCheckpoint","_algo_source_read_pending","_algo_chain_checkpoint_pending","_native_algo_source_read_bytes","_native_algo_chain_checkpoint_bytes","_native_algo_chain_pending_data","closed pending/source-read replay union"],
        "tests/unit/service/test_native_recon_algo_receiver.py":["whole receiver additions for original parent->engine chain, unique/absent/ambiguous exact child rows, parent-after CAS/owner change, all-stage install refusal, real lock/cancel and actual native SQL/source-read/chain replay rollback/marker damage"]
    },
    "bounded_delta":[
        "Capture: during ORIGINAL actual capture_pass Task, after original parent sidecars selected, inspect only SAME actual ReadSet packet refs from native scoped reader graph. Require actual read boot/window/book/venue, original issued Source observation/root and exact native parent tuple refs. Select child only when parent_after is original engine-eligible TRIGGERED with nonempty child ID. Complete/trustworthy same-scope exact key/family/orderId VenueOrder must occur exactly ONCE across eligible orders/all_orders; absent/ambiguous remains parent-only pending. Never invent/replace row.client_id.",
        "Original child reducer: construct AlgoEngineEvidence(QUERY, parent scope/key/family/client, EXACT packet.received_mono_ns, exact outcome+row). Call original apply_algo_evidence ONCE for this actual step; retain exact before is parent_after /after/evidence/effects plus actual Source/read/packet/row/Task references in eq=False issued private registry. No codec/preparation replay. Original parent tuple identity/order unchanged.",
        "Per Cover: distinct original targets each retain parent tuple plus optional issued child step. Resolve each target slot against SAME original Cover once; only sequential steps within THAT same target may consume predecessor.after. Require exact parent-after CAS/identity and chain scope/child binding, no reordered/dropped parent/child step. Other targets/history/current unchanged unless selected. One actual Cover lock/preimage and one final private DATA image, no shadow actor/current swap.",
        "Owner invalidation: preFULL requires unchanged captured Source/root/Store generation/native clock/account/Guard/Cover images and exact issued step refs. Actual postCOMMIT validates immutable original receipt/task/refs WITHOUT letting observer/expiry/revoke undo true COMMIT. Losing parent/owner before COMMIT refuses original transaction and retires preparation honestly; no post-hoc callback grants.",
        "Causal source metadata: actual owned worker serializes the ORIGINAL prepared ReconPublicationData bytes once before Writer IO using its original codec. _algo_source_read_pending emits closed execution.native.algo.source_read, format trader.native-recon-algo-source-read.v1, actual pass hash/financial roots/scope and canonical publication JSON. Require sha256 bytes == actual prepared native pass hash; one source metadata record per pass, SAME FULL and strict Source original owner. No extra full_pass field/table/journal.",
        "Chain DATA: NativeAlgoTargetChain retains parent sidecar and optional NativeAlgoChildStep (typed AlgoEngineEvidence/after/effects/packet kind+row binding). NativeAlgoChainCheckpoint retains complete before/final image, ALL targets/steps, source_read_audit_seq and original pass/financial roots. Distinct closed execution.native.algo.chain_pending/trader.native-recon-algo-chain-pending.v1 +unique PROTECTION_ALGO_CHAIN_PENDING outbox. Existing single/group-v1 producer/codec/serialized fields EXACT; full marker EXACT5.",
        "Store replay: source-read JSON canonical/hash matches actual subsequent sameFULL marker, decode its ReadSet only (no ReconPublicationData constructor/comparator replay). Verify child step's exact complete packet/outcome/native row membership/receive mono/window/boot/scope/family/opaqueID and parent-after linkage from that persisted original read. Validate original audit context, source-ref ordering, Cover adjacency, unique original outbox, next matching full marker/pass/financial roots. Unknown/action/format/ref/ambiguous row is damage or unresolved; SQL-only DATA never readiness.",
        "Final image: strict codec derives UNIQUE original target slots, checks ordered sequential before->after cause linkage and assembles one complete expected final body. SameFULL writes one final Cover successor per Cover, no intermediate parent image publication. Source checkpoint projects actual final child after while original parent verdict tuple remains retained as original comparison output, not rewritten.",
        "Install/restore: acquire all real sorted Cover locks as existing physical Task. Prevalidate ALL closed preparations/actual receipt/slot/scope/issued refs before ANY loop mutation, then noawait/noIO final assignments; verify all expected images before declaring installation. Durable SQL is all-or-none oneFULL; unexpected process/install failure retains honest debt and restarts from complete committed images. Restore authenticates all source/chain/census records before all image installs; foreign/None old mono remains UNKNOWN. General newly reviewed census clock-equality remedy stays separate under original causal-first law, not hidden in this delta.",
        "Effects: retain every original parent and engine effect with exact target/opaque binding. This supplement does NOT clear nonempty effects or dispatch retired effects via current _act. Actual SYSTEM startup/report producer and targeted effect consumption remain separate real obligations; genuine bounded order_by_id producer is still needed for absent/ambiguous captured-child cases. No newGET/clock/CID/child/policy/signing/default/PAPER/LIVE authority."
    ],
    "acceptance":"All proposed controls UNRUN until current clean mandatory pregate/affected owner receipts/Root native release. Positive full Source factory/restore/loop/COMMIT/install, first STREAM boot, actual SYSTEM, class-fence measured cause, ledger/PAPER/default/fullRuntime/phase acceptance remainOPEN. Source-only frozen callgraph is not native/hardware proof.",
}
p=Q/"CHILD_CHAIN_DELTA_PROPOSAL.json"
p.write_text(json.dumps(proposal,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"path":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"files":list(proposal["new_nodes_by_file"])}))
