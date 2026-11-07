from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1'
FILES = ['src/trader/execution/protection.py', 'src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py', 'src/trader_domain/exec_machine.py', 'src/trader/adapters/binance/recon_reads.py']
proposal = {
    'status': 'PROPOSAL_ONLY/NO_PROTECTION_FILE_LEASE/NO_SOURCE_CHANGE/UNRUN',
    'owner_requested': '/root/recon_takeover, same Source/full reconciliation134 continuation',
    'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip(),
    'source_sha256': {p: hashlib.sha256((W / p).read_bytes()).hexdigest() for p in FILES},
    'actual_callgraph': {
        'effect': 'AlgoEffectKind.FOLLOW_ENGINE_ORDER(order_id=actual child_order_id), never START_CHILD',
        'receiver_gap': 'ProtectionDesk._act has no FOLLOW_ENGINE_ORDER branch; _join reads working normal orders but never applies AlgoEngineEvidence',
        'original_reducer': 'apply_algo_evidence(record, actual AlgoEngineEvidence) -> original _algo_engine; scope/key/family/parent algo client_id, actual child order ID, source/time/cumulative priority remain original',
        'reader': 'existing concrete BinanceReconReads.order_by_id(key, actual opaque order_id, deadline_ns) uses existing ReadName.ORDER/GateRead path; Generic VenueReads has no order_by_id',
        'store_gap': 'existing _protection_checkpoint_owned opens its own transaction/ownership read; cannot call it inside the existing Source FULL transaction',
        'lifetime_gap': 'existing RetainedJob is synchronous pool callback; observer cancellation cannot own Desk lock release or post-COMMIT memory installation',
    },
    'requested_file_scope': {
        'src/trader/execution/protection.py': 'new private prepared-algo record and new private prepare/install/dispatch methods; one narrow _act FOLLOW_ENGINE_ORDER route; no move/rename/copy of original reducer or whole protection algorithm',
        'src/trader/sys/service/recon_runtime.py': 'retain exact original comparator algo sidecar plus actual captured child observation, own independent physical completion task and original per-cover locks, stage/publish/finalize/custody/debt checks',
        'src/trader/store/repos/recon_runtime.py': 'new same-writer FULL pending checkpoint/effect DATA primitive and strict replay; no OMS import, no Store risk/policy selector',
        'new whole tests/unit/service/test_native_recon_algo_receiver.py': 'native original producer/receiver and causal fault controls; source-only until quiet gate release',
        'not_requested': 'No exec_machine.py or adapter/Generic VenueReads policy edit. No shared RetainedJob, grant, config, credentials, new HTTP endpoint or Source-ready declaration',
    },
    'data_shape_proposed': {
        '_NativePreparedAlgo': ['actual desk identity', 'actual Source checkpoint owner identity', 'actual original Cover object', 'actual per-trade lock', 'exact captured before-image bytes/hash', 'exact original before AlgoRecord', 'same originally selected AlgoEvidence', 'same originally produced after AlgoRecord', 'same original effect tuple', 'optional exact actual child QUERY/STREAM observation +original AlgoEngineEvidence +original reduced after/effects', 'complete staged after Cover DATA image, no changed deadline or first-fill time'],
        'authority': 'Private DATA only; prepare accepts only currently bound actual checkpoint owner. Source still authenticates actual Task/read/result/Clock/controller/epoch/pass/all-root/financial/current physical lease before use. A constructed lookalike record or serialized image never grants publication.',
    },
    'proposed_private_apis': {
        'ProtectionDesk._prepare_native_recon_algo': '(owner, actual_cover, original_before, original_after, original_evidence, original_effects) -> private staged DATA under the actual sorted per-cover locks. Require same actual self._covers entry and before image/algo, preserve every other field; no _act/I/O or cover mutation before SQL COMMIT.',
        'NativeReconRepository._algo_checkpoint_pending': '(actual writer, original before NativeProtectionSnapshot/image hash, after NativeProtectionImage, original evidence/effects DATA, current native pass hash, financial before/after hashes) -> exact effect reference. Require same original writer+FULL; replay existing actual durable before cover, intent/entry/reservation/fills/association and image CAS, canonical complete image; append closed before/evidence/after/effects+pending-effect key and after-cover row to this same FULL. Do not nest owned checkpoint transaction or resample time. Final full-pass marker cites exact references.',
        'ProtectionDesk._install_native_recon_algo': '(actual owner, same staged object, actual Source-issued post-COMMIT receipt) -> install after-algo in SAME original Cover and retain pending effect debt. Runs only on original service loop under same real locks; validate still same cover/before image. Receipt issuer is actual Source native callback after transaction exits; bytes/hash alone are not completion.',
        'ProtectionDesk._dispatch_native_recon_algo': 'After actual durable install, send retained original effects through ORIGINAL _act / existing SYSTEM writer and original checkpoints; never apply comparator algo evidence a second time. All original pending effect identities must be retained durably; uncertain effects stay pending and prevent whole-pass/account restoration acceptance. No blind replay of an external write; recover original SYSTEM/dispatch journal before deciding next work.',
        'narrow FOLLOW_ENGINE_ORDER route': 'Consume the exact opaque effect.order_id; matching actual current algo.child_order_id required. Source-provided actual captured unique normal row may feed original AlgoEngineEvidence now. Missing/ambiguous/unknown result stays FOLLOW/pending; no fabricated CID, QUERY-to-STREAM conversion or FINISHED default. For later progress use the already existing concrete BinanceReconReads.order_by_id through original bounded Source private-read custody; each original actual reception is retained and journaled before original reducer use.',
    },
    'physical_completion_proposal': [
        'Source creates and STRONGLY retains one independent service-loop completion Task before starting the existing RetainedJob. It acquires actual per-cover locks in sorted scope/trade order and owns them through real pool callback completion and loop-side installation; a finite observer only shields/observes that task.',
        'That owned task starts the SAME original RetainedJob callback -> original Writer.call -> one FULL SQL transaction. Actual callback preserves all original final CAS/Clock/financial/current checks, writes staged cover/effect metadata in that transaction, and issues original post-COMMIT receipt only after transaction exit. Financial memory installation remains unconditional after true COMMIT despite observer expiry.',
        'The completion Task awaits ACTUAL worker completion independently of observer deadlines, performs loop-side exact before/after Cover install, records finalized expected after desk images and durable pending debt, then releases real locks. Do not release locks in caller finally on cancellation. Cleanup/quiesce/reap must await the owned completion task and original pool before disposing borrowed resources.',
        'Implementation must specify safe awaiting/collection of the existing RetainedJob bridge under original collector ownership, without cancelling it or calling quiesce per successful pass (quiesce permanently closes it). No RetainedJob/shared-infrastructure edit is authorized by this proposal. This lifetime contract requires Root review before source, rather than pretending a SQL checkpoint alone solves it.',
    ],
    'child_custody': 'Exact captured native VenueOrder matching actual opaque child ID and scope/key/family feeds original AlgoEngineEvidence(source QUERY, client_id parent algo original ID, observed time original receiver, result original classified result). No new client ID. Actual original _algo_engine keeps stale/terminal/cumulative/priority decisions. Ambiguity is pending, never guessed selection. Generic VenueReads expansion/new GET policy is not needed for existing concrete Binance path.',
    'tests_planned': ['actual original comparator same sidecar tuple and complete owned Cover before/after', 'actual same FULL metadata + financial +cover +effect reference +full marker', 'real before-COMMIT failure leaves financial/SQL/memory/effect queue unchanged', 'real physical COMMIT plus cancelled/expired observer still finalizes original finance+Cover, no account permission', 'actual held per-cover lock and held Writer plus independent heartbeat, cancellation cannot unlock early', 'foreign desk/owner/cover/image/evidence/effect tuple/current root/CAS refusal', 'actual child QUERY data and original AlgoEngineEvidence reducer identity/time/cumulative priority', 'missing/ambiguous/foreign/opaque child remains pending without fake CID or write', 'original SYSTEM journal recovery for uncertain deferred effects, no blind replay', 'durable restart reads complete original images and pending debt; no partial SQL row restoration'],
    'acceptance_limit': 'This proposal does not close ALGO/SYSTEM/full actual Source/default/PAPER/Runtime/phase. Genuine bounded child read, durable pending-effect recovery, native whole-custody controls, exactclean pregate/all-owner affected legs/train full/router/integrated review remain required.',
    'requested_next': 'Root approve/correct this precise private Desk/Store/completion ownership scope BEFORE editing protection.py; current Source branch69c tests-only absence control and query d860 await Root review; native0 during TRAIN6F.',
}
(Q / 'ALGO_PREPARED_RECEIVER_API_PROPOSAL.json').write_text(json.dumps(proposal, indent=2) + '\n', encoding='utf-8')
print(str(Q / 'ALGO_PREPARED_RECEIVER_API_PROPOSAL.json'))
