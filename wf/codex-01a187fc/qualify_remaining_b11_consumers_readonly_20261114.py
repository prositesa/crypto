from pathlib import Path
import ast
import datetime
import hashlib
import json
import re

R = Path('C:/Users/NSDAA/CRYPTO')
PW = R / '.claude/worktrees/p6-portal-core-ipc'
HW = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-http-runtime-next-v1/remaining-b11-consumers-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
plans = ['.cache/ROADMAP.md', '.cache/linux-design/PLAN.md', '.cache/brain-design/PLAN.md', '.cache/p17-design/PLAN.md', '.cache/claude-85437152/p7-p10/P78-2-design/design.md']
core_paths = ['docs/spec/master-prompt.md', 'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/ARCHITECTURE.md', 'src/trader/config/keys.py', 'src/trader/config/bootstrap.py', 'src/trader/sys/service/brain.py', 'src/trader/sys/service/server.py', 'src/trader/sys/service/brain_admin.py', 'src/trader/sys/service/brain_portal_view.py', 'src/trader/sys/service/brain_canary.py', 'src/trader/sys/service/brain_account_operation.py', 'src/trader_domain/brain_adminwire.py', 'src/trader_domain/brain_portal_view.py', 'src/trader_domain/brain_records.py', 'src/trader_domain/health_wire.py', 'deploy/router/supervisor.py', 'deploy/router/supervisor_image.py', 'deploy/router/trader_release.py']
http_paths = ['src/trader_dash/app.py', 'src/trader_dash/core.py', 'src/trader_dash/security.py', 'src/trader_dash/devices.py', 'src/trader_dash/pairing.py', 'src/trader_dash/_device_files.py', 'src/trader_dash/_device_sources.py', 'src/trader_domain/portal_devices.py', 'src/trader_domain/portal_security.py', 'src/trader_domain/portal_http_prelude.py', 'src/trader_domain/portal_pairing_wire.py', 'tests/architecture/rules/scope_portal.py', 'tests/architecture/test_tripwires.py', 'tests/unit/dash/test_core.py', 'tests/unit/dash/test_security.py', 'tests/unit/dash/test_http_reads.py', 'tests/unit/dash/test_app.py']
plan_pins = {p: sha((R / p).read_bytes()) for p in plans}
core_pins = {p: sha((PW / p).read_bytes()) for p in core_paths}
http_pins = {p: sha((HW / p).read_bytes()) for p in http_paths}
assert core_pins['docs/spec/readme-answers.md'] == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
cp = B / 'portal-http-runtime-next-v1/author-v1/safe-operands-repair-v1/checkpoint-001-final-source5/CHECKPOINT.json'
assert sha(cp.read_bytes()) == '7320df074d07526a252f8d9ffd76e549796841120761a130fb1b651fdaae2769'
http_cp = json.loads(cp.read_text(encoding='utf-8'))
for p, record in http_cp['sources'].items():
    assert sha((HW / p).read_bytes()) == record['sha256']
keys = ast.parse((PW / 'src/trader/config/keys.py').read_text(encoding='utf-8'))
phase = next(n for n in keys.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'PHASE_EXIT_NAMES')
registered = [ast.literal_eval(k) for k in phase.value.args[0].keys]
assert registered == [1, 4, 5]
records = ast.parse((PW / 'src/trader_domain/brain_records.py').read_text(encoding='utf-8'))
pattern = next(ast.literal_eval(n.value) for n in records.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == '_DEVICE_ID')
assert re.fullmatch(pattern, '0' * 64)

def row(route, mapping, status, owner, detail):
    return {'route': route, 'original_mapping': mapping, 'actual_status': status, 'effective_owner': owner, 'detail': detail}

reads = [
    row('GET /api/v1/brains/{p}', 'AdminPortalReadV2 brain.status / private-portal/v1 / original PortalRead', 'EXISTING_BOUNDED_HTTP_SOURCE5_FROZEN_NEW52_UNRUN', 'Shared B11 basic account/signin/model prerequisite', 'Original provider/account/session/cursor/journal/settings selection and coherent AccountBook/ProviderBook/Runtime projection exist. Historical last_state is not current READY; identity is UNKNOWN/NO_OBSERVATION and available_models UNKNOWN. Private challenges are never general SSE.'),
    row('GET /api/v1/brains', 'AdminReadV2 brain.status settings plus per-provider private reads', 'MISSING_HTTP_LIST_CONSUMER_NOT_COMPLETE_TILE_PRODUCER', 'Shared B11 basic tiles; P9 owns metrics producers', 'Current private query requires one provider. No all-provider private response exists. A future list must preserve original bounded complete/coherent selection; do not synthesize providers, aggregate inconsistent snapshots or invent weights/quotas.'),
    row('GET .../signin/{sid}', 'Original private PortalRead(provider_id,account_id,session_id)', 'DATA_PRODUCER_EXISTS_PUBLIC_ALIAS_MISSING', 'Shared B6/B7/B11 official signin adapter', 'Current provider GET already supports closed account/session selection. SID requires account_id. Future exact alias must retain that scope; no invented brain.signin.get protocol or auth DTO.'),
    row('GET /api/v1/brains/stream', 'AdminReadV2 brain.stream', 'CAPABILITY_UNAVAILABLE_IN_ACTUAL_DISPATCH', 'P9 B8/B9 productive readviews joined to shared B11; P17 later migration', 'Wire declares it but BrainAdmin._dispatch1393-1397 refuses all general reads except brain.status. No productive stream exists. Never broadcast private account/challenge view or call polling a live stream.'),
    row('GET /api/v1/brains/compare', 'AdminReadV2 brain.scoreboard / brain.calibration', 'CAPABILITY_UNAVAILABLE_IN_ACTUAL_DISPATCH', 'P9 B3/B8/B9/LE3 metrics producer, shared B11 early consumer, P17 later migration', 'No operational readviews.py exists in inspected tree. A declared verb is not an implementation. INSUFFICIENT_DATA needs an actual validated producer/sample floor, not a replacement label for absent backend.'),
    row('GET /api/v1/decisions', 'AdminReadV2 brain.log', 'CAPABILITY_UNAVAILABLE_IN_ACTUAL_DISPATCH', 'P9 productive cycle/Decision/read-view owner; B11 early log; FN8 later execution enrichment', 'Original AdminReadV2 has no decision selector/cursor fields. Exact productive closed producer/schema belongs its owner before consumer. No Dash direct Journal read, duplicated metrics engine or fake decisions. EARLY shows PREDICT / Risk NOT_EVALUATED / Execution NONE.'),
    row('GET /api/v1/decisions/{dec}/discussion', 'AdminReadV2 brain.discussion', 'CAPABILITY_UNAVAILABLE_IN_ACTUAL_DISPATCH', 'P9 B9 producer and shared B11 early consumer; FN8 later enrichment', 'No existing selected-decision field in this wire. Preserve structured rounds/dissent/skips and provenance. Missing capability cannot become fake empty discussion or be moved wholly toP17 only because React is later.'),
]
writes = [
    row('POST /api/v1/brains/{p}/disable', 'AdminWriteV2 brain.provider.disable, provider=p, if_settings_sha256, changes=()', 'CORE_IMPLEMENTED_HTTP_MISSING', 'Shared B7/B11 HUMAN settings owner; recommended next bounded prerequisite', 'Actual SettingsFile/currentSHA/runtime checks, original BRAIN_ADMIN journal-before-effect; genuine CURRENT when no change. Requires no provider/account request.'),
    row('POST /api/v1/brains/{p}/enable', 'AdminWriteV2 brain.provider.enable, provider=p, if_settings_sha256, changes=()', 'CORE_IMPLEMENTED_HTTP_MISSING', 'Shared B7/B11', 'Keep original TermsRecord/model/account/currentness/canary fences. Terms chip is not a new approval gate. A tile or browser paired flag is not signed-in proof.'),
    row('POST /api/v1/brains/{p}/accounts', 'AdminActionV2 brain.account.add; provider,plan; other action data None', 'CORE_IMPLEMENTED_HTTP_MISSING', 'Shared B7/B11 original AccountBook', 'Core mints ID and durable lineage; no browser-selected ID, alternate account book or metadata credential reader.'),
    row('POST .../accounts/{a}/signin', 'AdminActionV2 brain.signin.start; provider,account_id', 'CORE_IMPLEMENTED_HTTP_MISSING_REAL_ACCOUNT_ACT_DEFERRED', 'Shared B6/B7/B11 adapter; real account acceptance P7/P8', 'Core mints SID and original helper/attestd/Runner executes official flow. Prepare offline/fake paths now; no actual vendor signin/captures/Kimi renewal now.'),
    row('POST .../signin/{sid}/code', 'AdminSignInCodeV2 brain.signin.code; provider,SID,code', 'CORE_IMPLEMENTED_HTTP_MISSING_REAL_ACCOUNT_ACT_DEFERRED', 'Shared B6/B7/B11 official memory-only relay', 'Dedicated original code message; no password field. Only code length journaled, never raw code/URL/token/request body in logs/general SSE/browser persistence.'),
    row('POST .../signin/{sid}/cancel', 'AdminActionV2 brain.signin.cancel; provider,session_id', 'CORE_IMPLEMENTED_HTTP_MISSING', 'Shared B6/B7/B11 cleanup', 'Original correlated SID/current owner only. HTTP success does not prove helper terminal/native cleanup.'),
    row('POST .../accounts/{a}/activate', 'AdminActionV2 brain.account.activate; account_id,switch_reason', 'CORE_IMPLEMENTED_HTTP_MISSING', 'Shared B7 C13/AccountBook/current context generation', 'Retain APPLIED/DEFERRED/effective time, quota deferral, switch interval and budgets. No GET activation or automatic quota rotation/reset.'),
    row('POST .../accounts/{a}/signout', 'AdminActionV2 brain.account.signout; account_id', 'CORE_IMPLEMENTED_WITH_BOUND_ACCOUNT_OPERATION_OWNER_HTTP_MISSING', 'Shared B7 / Root native lifecycle', 'Original AccountOperationOwner may refuse/defer; retain native terminal/EOF/HOME/cleanup proof. No direct Dash logout or credential read.'),
    row('DELETE .../accounts/{a}', 'AdminActionV2 brain.account.remove; account_id', 'CORE_IMPLEMENTED_WITH_BOUND_ACCOUNT_OPERATION_OWNER_HTTP_MISSING', 'Shared B7 / Root native lifecycle', 'Original signed-out/native cleanup and retained history required. No portal HOME unlink or invented removal proof.'),
    row('POST /api/v1/brains/{p}/test', 'AdminWriteV2 brain.test; provider=p, if_settings_sha256, changes=()', 'CORE_IMPLEMENTED_HTTP_MISSING_REAL_PROBE_DEFERRED', 'Existing approved Phase6 shared gap: genuine HumanCanaryOwner/budget/debt', 'One original budgeted HUMAN action journaled then submitted by actual owner. No free probe/second launcher. Real account L0/L1/canary remains BLOCKED until P7/P8 acceptance; offline controls proceed.'),
    row('PUT /api/v1/brains/roles', 'AdminWriteV2 brain.roles.set; provider and original MODEL_KEYS changes', 'CORE_IMPLEMENTED_NARROW_MODEL_SETTINGS_HTTP_MISSING', 'B7 per-provider role-model settings; P9 ensemble seats/defaults', 'Actual _changes permits selected provider MODEL_KEYS only, not arbitrary routing seats. P9-SEATS-DEFERRED-20261113 leaves Kimi/Copilot defaults to measured P8 outcomes.'),
    row('PUT /api/v1/brains/cycle', 'AdminWriteV2 brain.cycle.set; provider=None, original allowed cycle changes', 'CORE_IMPLEMENTED_HTTP_MISSING', 'Shared B7 settings; P9 owns productive cycle/metrics', 'Keep closed _CYCLE_KEYS, HUMAN-only values, currentSHA/generation/fsync/runtime calls-busy fences. UI cannot choose new defaults or execute cycles itself.'),
    row('POST /api/v1/brains/{p}/cli/activate', 'AdminVerb.CLI_ACTIVATE exists, absent from BrainAdmin._SUPPORTED', 'CAPABILITY_UNAVAILABLE_IN_ACTUAL_DISPATCH', 'B10 Root original release/native installation/canary bridge', 'Missing productive bridge remains explicit required producer debt; not automatically P17. Portal cannot execute release or flip pointers. Separate VERSION durable fact/reservation contract remains unresolved and grants no activation.'),
]
l12 = [
    row('GET /healthz', 'Original HealthRequest health -> coarse no-detail availability', 'HTTP_MISSING', 'L12 early shared prerequisite', 'Unauthenticated200/503 only, original Host/HEALTHZ client rules, no fake always200 or leaked detail.'),
    row('GET /api/v1/health', 'Original HealthRequest / HealthReply / CoreServer._public_request', 'CORE_PARTIAL_PRODUCER_EXISTS_HTTP_MISSING_FULL_FIELDS_MISSING', 'L8/L12 plus Root supervisor/IMAGE native producer', 'Actual CoreHealth has UTC/mono, service/store/vault/preflight and optional position-protection facts; MarketHealth aggregated counters. Missing release/uptime/disk/memory and per-family/link readiness cannot be invented from this partial reply.'),
    row('GET /api/v1/market/stream', 'Original SubscribeRequest -> Subscribed -> MarketUpdate', 'CORE_PRODUCTIVE_STREAM_EXISTS_HTTP_SSE_MISSING', 'L8/L12 early shared prerequisite, P17 later migration/advanced charts', 'Reuse actual TOP/MARK/VERDICT/GLOBAL/UNIVERSE/INVALIDATED, symbol/sequence/age/verdict/drop counters and codecs. Fresh current device checks at sends/reconnect; bounded queues/cancellation/owned cleanup; no brain-private broadcast.'),
    row('GET local early HTML/CSS/JS/fonts', 'L12 light Arabic-first local assets', 'MISSING_FROM_CURRENT_EARLY_PACKAGE', 'L12/B11 minimum early shell; full React/shell migration P17', 'Warm offwhite/white cards, right Arabic RTL/original icons/local licensed fonts/no CDN. No account key means no balance number; never paper/fake displayed account. No SafeBox asset copying.'),
]
ownership = {
    'direct_phase6': 'Readme881-890 and masterM84 bind Phase6 to ChatGPT/shared harness, B13 codex_cli wave2.1. Stage numbers are not master phase numbers; not every old B11 line becomes a new Phase6 source claim.',
    'shared_dependency_chain': 'ROADMAP292-315 explicitly chains L12->LX-V->B6->B7->B8->B9->B10->B11->HB->B12->B13. L12 early health/market/assets and B11 basic provider/account/signin/settings/test flows are existing shared prerequisites, reinforced by P6-QUALITY-WITHOUT-FREEZE-20261113. Pair+oneGET is only a component.',
    'p9_producer_owner': 'P9 owns actual B8/B9 cycle/ensemble/weights/calibration/discussion/read-view producers (P78design132/356/399/628, ARCHITECTURE359/372). Missing B11 reads are explicit shared dependency debt, not permission for a new Phase6 metrics engine.',
    'no_silent_transfer': 'Original early B11 compare/discussion/log remains required where shared B11/B12 acceptance applies. CAPABILITY_UNAVAILABLE is not INSUFFICIENT_DATA or acceptance. Absence does not transfer the whole original page toP17. Root must map precise cross-plan producer obligations before full Phase6 closure.',
    'p17_proven_later': 'FN8:1097-1123 EXTENDS B11 with complete project/history/learning/fastpath/plans/real Risk/Execution. Brain1864-1876, ROADMAP800-806, P17amendment2098-2104 assign React full shell/components/typed API-SSE migration/parity toP17; no rewrite into5/6. Early charter/project fields remain dependent on original B8 producer; only later enrichment is deferred.',
    'actual_exit_registration': {'PHASE_EXIT_NAMES': registered, 'phase6_registered': False, 'meaning': 'No current phase6 exit row proves all B11 accepted/waived. Root integrated effective-owner/exit mapping remains necessary; this qualification adds no gate/key/default/waiver.'},
    'real_account_rule': 'SIGNIN-AT-P7-P8-ACCEPTANCE-20261113 blocks real signins/captures/Kimi renewal/account probes/canaries now. Implement offline consumers and controls; deferred actual account debt stays BLOCKED, never GREEN.',
    'tracking_correction': 'Replace any current blanket fullB11 is Phase6 phrase with per-capability shared prerequisites/P9 producer/P17 extension dependencies before new claim. Preserve historical wording/evidence. Child does not edit HANDOFF.',
}
proposal = {
    'status': 'RECOMMENDED_NARROW_SHARED_PREREQUISITE_CANDIDATE_ONLY_NO_SOURCE_RELEASE',
    'goal': 'One original HUMAN provider-disable write from current paired HTTP custody through original protected Core IPC to real BrainAdmin settings transaction, requiring no vendor/account request.',
    'order': 'Finish current HTTP5/fallback2 source preservation/input qualification first. Root then reviews effective owner, publishes separate exact before-edit claim on existing joined PortalW; all observed pins revalidated. Do not expand current HTTP5 claim.',
    'closed_request': {'method': 'POST', 'path': '/api/v1/brains/{p}/disable', 'provider': 'exact original ProviderId, no aliases/slash normalization', 'body_keys': ['if_settings_sha256'], 'query': 'empty', 'limit': 'unchanged MAX_BODY_BYTES1024 with duplicate/extra/type-coercion refusal', 'forbidden_browser_fields': ['device_id', 'verb', 'paired', 'authenticated', 'activate', 'account_id', 'changes'], 'wire': 'Original AdminWriteV2(v=2,request_id=original server-minted bounded ID,verb=PROVIDER_DISABLE,device_id=current lookup.token_digest,provider_id=p,if_settings_sha256=original body digest,changes=())'},
    'current_device_binding': 'Actual original DeviceCustody.lookup of the actual current cookie in SAME PortalSecurity._original_custody at consumption. DeviceRecord.token_digest64hex fits existing DeviceId max64 grammar; grammar is DATA, not authentication. No browser device_id/cached record/reusable authDTO/generic callback/paired boolean/second device book.',
    'consumption_hook': 'Bind original client to SAME original security/custody through existing _HTTP/_Owned composition. After connect/nativepeer awaits, re-enter original current-cookie/OLD-CSRF policy and obtain exact current DeviceRecord immediately before first frame construction/write, with no await between final check and writer.write. Existing paired_write yields None and must remain so. Recheck before private reply/every send. A check only before network awaits is insufficient; Root must claim this concrete internal owner hook.',
    'transport': 'Reuse original selected protected core.sock anchored nofollow UID/mode/FD/inode path, actual portal1002 and SO_PEERCRED Core1001 before bytes/rechecked after awaits; original frame caps/codecs/requestid/v/type/EOF/cleanup. One finite read-or-disable consumer, no generic caller verb or second IPC executor.',
    'reply': 'Only actual AdminStateV2 CURRENT/APPLIED or original AdminRefusedV2, exactrequestid/v. Preserve generations/settingsSHA/journalhash/values/UNVERIFIED, never synthesize applied/Ready. Proposal for Root review: HTTP200 for state and409 for valid typed Core refusal with unchanged body; original security statuses and safe503 unknown/transport remain. Wrong schema/ID/version/type/trailing frame/EOF/peer holds, no fallback.',
    'uncertain_effect': 'No automatic retry. Core request_id is correlation, not durable generic idempotency. After firstsend, cancellation/revocation/error may follow a committed HUMAN record: preserve real effect and uncertain client outcome, never fake pre-effect refusal/rollback or resend with newID. Existing settingsSHA and genuine later read reconcile; no new retry ledger.',
    'scope_boundary': 'Existing core.py PORTAL_CORE_GRANTS92-105 purpose-pins a private READ. Unchanged network call count is not WRITE approval. Future Root claim must amend finite original purpose/method occurrence guards and RuleC0, without global SCOPE-NET/STREAM waiver.',
    'candidate_files': {
        'src/trader_dash/app.py': 'one exact route/WRITE-kind/body/send and existing owner sourcecapsule joins',
        'src/trader_dash/core.py': 'finite original read-or-disable exchange sharing anchored transport/cleanup',
        'src/trader_dash/security.py': 'minimal original same-owner current-device identity hook using unchanged _ordinary/_call lookup, no grant DTO',
        'tests/unit/dash/test_http_writes.py': 'new actual mechanics healthy/refusal controls; absent at current snapshot',
        'tests/unit/dash/test_core.py': 'affected original native peer/correlation/EOF/cleanup controls only',
        'tests/unit/dash/test_security.py': 'new meaningful current device/CSRF consumption controls',
        'tests/architecture/rules/scope_portal.py': 'Root-owned finite purpose/method amendment only',
        'tests/architecture/test_tripwires.py': 'Root-owned exact source/count/context/verb/custody mutation controls',
    },
    'fixed': 'No Core/Admin/wire/DeviceCustody/Root spawn/release/shared fixture/source33 changes; no MF edit, direct runner, credential read, new protocol/book/metrics engine, public GET activation/mail, SafeBox assets or caller authority flags.',
    'healthy_controls': [
        'Genuine ASGI+DeviceCustody real files+CoreServer+BrainAdmin+SettingsFile+Runtime+Journal under declared ordinary tester UID, actual socket/FD/fsync; exact current device digest in HUMAN record, expected before/afterSHA then real disable. No fake request handler/record.',
        'Already disabled returns original CURRENT with no new fake effect; staleSHA/callsbusy/broken returns exact original refusal with unchanged state/journal.',
        'Separately native qualification proves actual1002/1001/protectedpath/TLS; aligned tester role constants are not production acceptance.',
    ],
    'refusal_controls': [
        'Healthy path first; malformed/duplicate/expired/revoked cookie, wrong/rotated/missing OLDCSRF, Host/Origin/client/fetchsite/method/media/bodyextra/duplicate/coercion/deadline deny before Coreframe/effect.',
        'Rotate/revoke after body/connection awaits but before firstsend; exact same current custody denies. Method/module/class/owner/source substitutions deny before bytes.',
        'Revoke/cancel after firstsend preserves possibly committed journal and firstprimary, no retry/rollback/fake cleanup.',
        'Actual wrongpeer/symlink/ancestry/socket/mode/FD changes, wrongID/v/type/cap/extra frame/EOF and close failures retain original ownership/primary/debt.',
        'Synthetic secret canaries in headers/body/paste/vendorURL/email/error stay out of logs/accesslogs/exceptionbody/SSE; no real secrets in fixtures/evidence.',
    ],
    'checks': 'Future exact selectors/params/source identity/static/architecture/cohort, new/changed/actually affected controls only. Shared transport refactor changes READ input behavior even if old test bodies fixed, so qualify affected healthy/refusal reads; no routine195pass replay. Original native/full gates/integrated review/verified merge/release remain.',
}
dependencies = [
    {'name': 'currentHTTP', 'state': 'SOURCE5_STATIC_ONLY_NEW52_UNRUN', 'fact': 'Owner finalCP7320 is onlypairPOST+privateGET. Root parent describes195 existing route census, not wholeB11 acceptance. Source5 HOLD; preservation/review/new inputs/PG/runtime still parent-owned.'},
    {'name': 'native Core caller', 'state': 'ORIGINAL_GATE_EXISTS_DEPLOY_QUALIFICATION_PENDING', 'fact': 'CoreServer._admin_frame198-223 actual kernel portal1002/recheck; PortalCoreClient _Endpoint/_peer actual Core1001 and protectedpath. No symbol NativePortalPeer exists in observed src: cite actual gate, do not invent an authDTO.'},
    {'name': 'default launcher/config', 'state': 'OFFICIAL_LAUNCHER_MISSING', 'fact': 'create_app(core_path) receives absolute core.sock DATA; no trader_dash.__main__.py. Runtime opens existing native custody and default PortalSecurity policy. Root launcher must bind same accepted bootstrap-selected path/host/clientpolicy and ownership; no arbitrary env knob/Windows runtime.'},
    {'name': 'TLS/IMAGE', 'state': 'TLS_GENERATOR_EXISTS_PORTAL_SERVICE_NOT_DECLARED', 'fact': 'ensure_tls554ff generates protected localP256 pair, run_services logs fingerprint; release_services2002ff returns sshd+core only. TLS files do not prove HTTPS listener. Root exact ServiceSpec/native role/groups/cert metadata/netns/browser fingerprint acceptance remains; no actual key files read here.'},
    {'name': 'supervisor full health', 'state': 'ROOT0600_REPORT_NOT_READABLE_BY_PORTAL1002', 'fact': 'Root SafeDirectory(RUN,0), write default600541, status.json tick3764. Core health lacks full release/uptime/disk/memory/perlink fields. Separate original Root/IMAGE/Core closed redacted producer needed; never chmod644/dump arbitrary file/trust uidflag or invent generic status protocol in current consumer.'},
    {'name': 'device/operator provision', 'state': 'ORIGINAL_NATIVE_CUSTODY_EXISTS_DEFAULT_START_INPUT_UNQUALIFIED', 'fact': 'open_portal_devices requires actual UID/GID1002 and existing fixed private state; app does not initialize it. PairingServer fixed actual deploy1003 beforebytes, v1 Pair/Unpair protocol. Root IMAGE must provision exact0700/0600 ancestry and authenticated operator endpoint. trader_release grammar recognizes pair but notunpair; protocol availability is not actual SSH path acceptance.'},
    {'name': 'redaction/events', 'state': 'BOUNDED_KERNEL_EXISTS_LOGGER_LIFECYCLE_UNQUALIFIED', 'fact': 'PortalSecurity fixed-code max128deque/drain_events exists; app has no drain_events consumer. Launcher/accesslogs/exceptions need bounded redacted integration. No rawcookie/CSRF/private query/body/code/email/URL or privateview in generic SSE.'},
    {'name': 'API/reader/asset cohort', 'state': 'NATIVE_COMPATIBLE_COHORT_DEPLOY_ROLLBACK_REQUIRED', 'fact': 'PRIVATE_ADMIN_READER_REVISION2/private-portal-v1/strictv2 plus protected selectedendpoint. No public/old fallback or caller capability flag. Later exact assets/API/cache/TLS/rollback acceptance required; proposed VERSION reader8 is separate and unreleased.'},
    {'name': 'identity/display', 'state': 'HONEST_UNKNOWN_SUPPORTED_NATIVE_EMAIL_COLLECTOR_ABSENT', 'fact': 'PortalIdentityUnavailable is UNKNOWN/NO_OBSERVATION, available_modelsUNKNOWN, historical state/dispatchUNVERIFIED. Do not fabricate email/readiness. Future official metadata is original account/execution-generation owner, no token decoding/modelcall refresh.'},
    {'name': 'P9 productive views', 'state': 'MISSING_BACKEND_REQUIRED_OWNER_JOIN_NOT_P6_NEW_ENGINE', 'fact': 'General brain.stream/scoreboard/calibration/log/discussion declared but actualdispatchCAPABILITY_UNAVAILABLE. Keep missing shared baseline debt; only real producer can distinguish empty data/INSUFFICIENT_DATA from unavailable. P17 extension proof does not waive baseline.'},
    {'name': 'formal/source4 custody', 'state': 'FOCUSED23PASS_WHOLE54RED_RETAINED', 'fact': 'Parent/gate reported actualsource4 diagnostic2049 23PASS/CLEAN8e57; originalce905 formal23FAIL11764PASS remainsRED. This qualification runs no gate and upgrades nothing.'},
]
result = {
    'format': 'p6.portal.remaining-b11-l12.consumer-qualification.v1',
    'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'status': 'READONLY_EFFECTIVE_OWNER_AND_NEXT_NARROW_GOAL_QUALIFIED_NOT_SOURCE_RELEASE_OR_ACCEPTANCE',
    'owner': 'Child p6_safebox_failure; Root exclusive finalscope/review/claim/GitHF/index; existing HTTP author source5HOLD',
    'source': {'core_worktree': str(PW), 'Root_reported_head_prefix': '0ab339', 'core_pins': core_pins, 'HTTP_worktree': str(HW), 'HTTP_pins': http_pins, 'HTTP_frozen_checkpoint': str(cp), 'HTTP_checkpoint_sha256': sha(cp.read_bytes()), 'plan_pins': plan_pins, 'before_after_held': True, 'future_claim': 'Revalidate after Root ordinary integration; these observed sourcepins do not prove committed identity/native deployment.'},
    'effective_owner_resolution': ownership,
    'B11_reads': reads,
    'B11_writes': writes,
    'L12_consumers': l12,
    'other_security_consumers': {'initial_pair': 'POST/api/v1/devices/pair exists, genuine one-use code -> cookie/CSRF only, no Corewrite', 'rotate': 'Original PortalSecurity.rotate_csrf/CSRF_PATH=/api/v1/device/csrf exists but HTTPunrouted; currentcookie+OLDCSRF only, lostCSRF requires real re-pair, no recoveryGET', 'revoke': 'Original PortalSecurity.revoke_device and native PairingServer UnpairRequest exist; exact HTTP/operator route remains unqualified, no newURL invented here'},
    'display_rules': {'UNAVAILABLE': 'Actual absent/refused capability explicit; a declared wire verb is not productive backend', 'INSUFFICIENT_DATA': 'Only actual validated metrics producer with genuine low samples/history, never absentbackend substitute', 'UNKNOWN': 'Unmeasured identity/source/currentness stays unknown; durable historical state is notReady', 'EARLY': 'PREDICT/no order authority; no simulated balance/GO LIVE/direct runner'},
    'recommended_next_goal': proposal,
    'other_required_work': ['L12 publichealth/marketrelay/minimum local Arabic assets need bounded claims after current source5; sharedapp/core files serialize with writer. Additional supervisor fields need original Root producer first.', 'P9 owner must produce actual closed metrics/discussion/log APIs/selectors; no Dash engine/Journal sidepath and no hidden transfer toP17.', 'P17 retains React/fullshell/advancedchart/learning/execution enrichment; original early pages are not discarded for technology choice.'],
    'outstanding_dependencies': dependencies,
    'work_performed': {'product_source_sharedfixture_edits': False, 'Git_HF_index_manifest_sync': False, 'product_test_imports_static_pytest_native_Docker_router_network_auth_paid': False, 'protected_bootstrap_read_stat_hash': False, 'writes': 'Only requested ignored QUALIFICATION.json and this reproducible ignored workflow inside canonical original project.', 'preparation_failure_preserved': 'Initial inline artifact command exceeded Windows CreateProcess filename/extension length os206 before any process started. No effects. Execution moved to this existing-workflow path; no product/test/runtime retry.'},
    'precise_NEXT': 'Root reviews per-capability owner/dependency resolution and corrects blanket fullB11 Phase6 tracking before sourceclaim. Finish ownedHTTP5/fallback2 qualification; only then separately claim one original provider-disable consumer+finite sourceguards on joined existingPortalW. Missing L12/P9/RootIMAGE productive dependencies remain explicit. ChildHOLD; no coding/runtime authorization from this artifact.',
}
assert core_pins == {p: sha((PW / p).read_bytes()) for p in core_paths}
assert http_pins == {p: sha((HW / p).read_bytes()) for p in http_paths}
assert plan_pins == {p: sha((R / p).read_bytes()) for p in plans}
E.mkdir(parents=True, exist_ok=True)
target = E / 'QUALIFICATION.json'
assert not target.exists(), 'Preserve earlier qualification instead of overwrite'
raw = (json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2) + '\n').encode('utf-8')
with target.open('xb') as stream:
    stream.write(raw)
print(json.dumps({'path': str(target), 'sha256': sha(raw), 'source_pins': len(core_pins) + len(http_pins), 'plan_pins': len(plan_pins), 'B11_reads': len(reads), 'B11_writes': len(writes), 'L12_consumers': len(l12), 'product_source_changed': False, 'status': result['status']}, indent=2))
