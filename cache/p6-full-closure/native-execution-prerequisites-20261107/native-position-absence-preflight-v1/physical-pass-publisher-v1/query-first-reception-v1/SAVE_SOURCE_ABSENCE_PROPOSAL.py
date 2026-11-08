import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
P = Path(__file__).parent.parent

def git(*args):
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()

files = ['src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py', 'src/trader/store/repos/recon_positions.py', 'src/trader/store/repos/execution.py', 'src/trader/execution/protection.py', 'src/trader_domain/recon_model.py', 'src/trader_domain/exec_publication.py', 'src/trader/execution/oms.py', 'src/trader/sys/service/runtime_inputs.py', 'src/trader/sys/service/trade_wiring.py']
pins = {name: hashlib.sha256((WT / name).read_bytes()).hexdigest() for name in files}
plans = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in ['.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md']}
packet = {
    'status': 'PRE_EDIT_PRECISE_ACTUAL_SOURCE_ABSENCE_PRODUCER_PROPOSAL_ROOT_SCOPE_REQUIRED',
    'owner': 'recon_takeover / Root01a187fc / win-naji SAME156',
    'source_head': git('rev-parse', 'HEAD'), 'current_clean': not git('status', '--porcelain'),
    'effective_scope': plans, 'original_file_sha256': pins,
    'reused_bounded_data_only': {'actual_storage_six': 'ABSENCE6_QUALIFIED.json SHA3fc92a490dea5df710ec75c1cbf0111bdea5b63dab2e6c3405b230dff5cf05e5', 'primitive_product': 'f33e96c5c', 'Count_test': '84f6c9527', 'no_replay': 'No completed6/5/20/28/8 native replay.'},
    'actual_source_trace': [
        {'node': 'NativeLocalStateSource.capture_pass/_prepare_native_projection/_NativeCapturedPass', 'fact': 'Original Source/Recon actualTask retains physical census/root, exact captured ReadSet and correctedclock cut, actual NativeBinanceProjection result registry and same account/Guard/desk/financial owners; the projection positions are actual reported rows only.'},
        {'node': 'Source.publish_pass3632-3635', 'fact': 'Original unconditional missingreportedposition hold has no absence supplier. A missingarray is a candidate key only, never authority.'},
        {'node': 'Source._publish_full_owned3122+', 'fact': 'Actual original retained worker/Writer/FULL currently applies OMS preparation, reported positions, checkpoint, financial candidates, native machines and final5fieldmarker, then issues actual receipt AFTERCOMMIT.'},
        {'node': 'NativeReportedPositions.pending89-92', 'fact': 'ReportedDATA writer intentionally keeps missingoldrows; must remain so and never synthesize VenuePosition0.'},
        {'node': 'IntentRepository.position_absence_pending', 'fact': 'Qualified DATA-only closed proof/CAS/adjacent proof+POSITION_ABSENT effect primitive exists, but no production caller. Currentnonzero row audit sequence is not exposed by ownership.position_history (that branch retains zero observations), so original sequence must come from typed owned Store lookup, not callerData.'},
        {'node': 'NativeReconRepository._publication_marker_pending308-348', 'fact': 'Closed existing5fields already contain position_absence_effects but production helper hardcodes[]. Need actual sameFULL returned primitive references; preserve5fields/oldempty call ABI.'},
        {'node': 'Source.read2311-2349 and _load_native_cover_census', 'fact': 'Derivedzero DATA already stays out of VenuePosition and requires native checkpoint trackedkey without a position. Current derivedabsence/data/checkpoint cannot itself grant fresh absence or RootREADY: fresh actualSource read and complete native obligation checks remain required.'},
        {'node': 'Source._prepare_native_algo_batch/_complete_native_algo_publication', 'fact': 'Existing independent completionTask owns actual selectedCover locks/job/COMMIT/install retirement. Absence needs same physical lifetime for all targetCover locks, unified sorted union with selectedALGO covers, never duplicate/observerowned lock.'}
    ],
    'proposed_closed_authority': {
        'candidate': 'Raw native ownership PositionRow key omitted from the same complete trustworthy actual position read, plus previouslyderivedabsence trackedkeys requiring fresh requalification. Neither omission nor complete=True callerDATA suffices.',
        'issuer': 'New private eq=False Source-issued receipt retains exact source, original passTask, actual _NativeCapturedPass/read/clock-cut/opaque projection/census/root refs and exact beforeRow. Kept in private genuine issuer registry and strongly through SAME physical lease; every use checks original bound operations/captured owners. No passed/ready/empty/closed boolean grants authority.',
        'read': 'Original read came from actual bound Recon signed-reader operation/position receipt and its real passTask; same full requested segment set, known family/key/scope, trustworthy complete positions/fills/order coverage, actual readwindow/original boot, current correctedclock cut. Missing/failed/partial/foreign/stale scope or unknown source receipt holds. Use original prepared bytes/ReadSet encoding for integrity only, not reconstructed ReconPublicationData or comparator replay.',
        'closed_obligations': 'Against complete retained original native census and current real loop actors: for nonzero before position require complete matching owned native TradeRow/TradeRecord lineage with all opened quantity genuinely reduced/CLOSED and matching native entry/reduction fills/tradelegs; all same-key order/dispatch machine obligations terminal, no PendingOp/CREATED-SENTUNKNOWN/inflight/user/recovery/entry lease, no unresolved quarantine, no queued/active/uncertain/faulted targetGuard work, no live/unknown actual Cover/ALGO/child or nonempty external effect debt. Absence/NOT_FOUND/timer/stable-read count alone never closes an order/trade. Existing zero-effect transitions are zero external debt only and must not be rejected solely because their verified record exists. Foreign/unowned nonzero lineage remains held, never fabricated CLOSED.',
        'conservative_policy': 'Keep original OMS/financial prepare lifecycle and all FILL/TERMINAL conservative units EXACT. Mirror closure alone neither releases capacity nor restores readiness; no new risk policy, cancellation/retry, privateGET, fabricatedCID/child, boot/time restamp or currentboot default. Unknown historical first STREAM boot remains UNKNOWN.',
        'revalidate': 'Original Source validates complete candidate set/all typed row shapes/obligations before first effect and again against current actual census/financialroot/actors/Guard/wholecoverimages inside the existing retained physical path. Current beforeRow+audit sequence comes from original same Writer, not supplied sequence. All candidates validate before any row update; FULL rollback on any later refusal.',
        'recovery': 'Persist original closed proof, adjacent normal row effect, same actual checkpoint and final marker refs/roots. On restart their authenticated DATA may describe old derivedflat, but cannot mint exchangeVenuePosition or readiness; original actual census/SYSTEM owner reports and genuine fresh full source query must requalify every recoveredderived key before fresh account/Root publication. No extra SourceRead/tag/schema proposed initially; if existing restart contract cannot enforce this fresh requalification, hold and return exact missing ABI rather than donate journal authority.'
    },
    'exact_proposed_source_scope': {
        'src/trader/sys/service/recon_runtime.py': [
            'Add private _NativePositionAbsence capture/closed-revalidation nodes and retained physicallease fields; retain actual original references, no generic donated callback.',
            'capture_pass: issue closed candidate receipts only from original actual pass/read/census/clock/projection, including recovered derivedkey fresh checks; original reducers once/exact.',
            'publish_pass: replace only unconditionalmissingrowhold with exact wholecandidate/capturedreceipt coverage check; absent/unqualified candidates stillheld.',
            '_prepare_native_algo_batch: unified actualCover route/lock order union, each Cover once; keep originalselectedALGO reducers/preparations/effects exact; newabsence-only guard if no ALGO stage, reuse existingactualstage lock when overlaps.',
            '_validate_full_pass/_publish_full_owned: exact typedabsence prevalidation/pending call in original SAMEFULL after originalOMS/reportedposition data; checkpoint stays absent/tracked, no fakeVenuePosition; append actual returnedrefs in originalfinal5fieldmarker; financialRoot/candidates/receipt AFTERCOMMIT unchanged.',
            '_complete_native_algo_publication: retain added actualabsenceguard locks through original worker _collect/COMMIT/all-stage validation/install/retirement, shield observer cancellation; noawait installation and actualpartialRAMfailure debt exact.',
            'Add precise original function capture/check entries for new authority-bearing operations; preserve all29 existing expected-function fences and original methods via inverse.'
        ],
        'src/trader/store/repos/recon_runtime.py': [
            'Add closed NativePositionAbsenceData and ONE typed _position_absences_pending: originalowner/FULL/currentnative row+auditseq lookup, prevalidate ALL exact originalproof shapes/unique keys/roots/readcut before effects, call original IntentRepository.position_absence_pending ONCE each and return genuine references. DATA protocol never grants Source authority; no Store→OMS import.',
            '_publication_marker_pending: optional keyword-only tuple of actual absence references defaultempty, validate original actual proof/effect row/linkage/uniqueness/hash/scope/root fields and preserve closed5fieldpayload +all old positional call behavior; no new marker field/schema.'
        ],
        'src/trader/execution/protection.py': [
            'Add private genuine Source-owned absence-only completeCover guard/registry and prepare/check/abort/retire methods under same original sorted _lock. No reducer/algorithm moves or after-image mutation, no fake shadowCover/ALGO preparation. Only actualSource/completionTask/committedreceipt may retire; original ALGO protocols remain exact.'
        ],
        'tests/unit/service/test_native_recon_absence_receiver.py': ['NEW whole actualSource/Store/FULL receiver module; no changes to completedstorage6 orQuery scopes. Genuine original runtime/OMS/fill+closure/census/read binding and actualSourceTask/job/commit/financialframe, no constructedrow/preparedDATA as adoption authority. Healthy real closednative positive FIRST, then bounded meaningful negatives/cancellation/rollback/restart.']
    },
    'required_actual_controls': ['ActualoriginalfullSource closedtrade+missingcompleteposition positive reaches real primitive/oneFULL/checkpoint/finalrefs/physicalreceipt/financialframe exactly once; original correctedcut retained and conservativeledger unchanged', 'Untrusted/partial/missing/foreignsegment/sourceTask/result/boot/cut/projection/census/root/beforeRow origins rejected with no writes', 'Native open/UNKNOWN/unassociated fills/unclosedtrade/Guard work/quarantine/nonempty effects held; genuine zeroeffects not inventedapplied', 'All-target validation/lastrownegative rollback, concurrent currentbefore/audit/actor/Cover change, parentfinancialCAS failure', 'Observer cancellation/heldWriter: originalphysicalTask and sorteduniqueCoverlocks survive until realCOMMIT or actualrollback; no fake postCOMMIT undo/ready', 'Restart derivedflat never becomes exchangeVenuePosition, exactoriginalproof/marker/checkpoint tamper refused, missing SYSTEM receipt remainsunknown and fresh actualSource requalification required', 'Real exchangeflat report continues original ROW_REPLACE and supersedes derived origin without fabricated exchange stamp'],
    'separate_measured_cause_required_before_any_remedy': {
        'src/trader/store/repos/recon_positions.py::NativeReportedPositions.pending': 'Existing116 rawhost ts_utc_ns >now(self._clock) is source-only same-family risk on actualfuturecorrectedcut, NOT qualified by f33 otherconsumer cause. Do not patch or skip legitimate original writer validation to evade it. Author/run original actualconsumer correctedcut control when released; preserve exactcause before any narrow remedy.',
        'closure_scope': 'No Rootruntime_inputs two nodes/UIDPAPER/OMS/Domain algorithm edits, no new read pool/grant/clock/financialpolicy. Any concrete missing startup/report/physical proof ABI stays held and is routedRoot.'
    },
    'acceptance': 'All new producer source/native UNRUN, fullactualabsence/default/PAPER/Source/159/H1-H5/full/ARM/merge/deploy/phase5+6 OPEN. Root currently owns SYSTEM new2/check/native sequencing; no newDocker until announced.'
}
assert packet['current_clean']
target = P / 'SOURCE_ABSENCE_PRODUCER_PROPOSAL.json'
target.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8', newline='\n')
print(hashlib.sha256(target.read_bytes()).hexdigest())
