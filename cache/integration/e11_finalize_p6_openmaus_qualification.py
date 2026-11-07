from pathlib import Path
import ast,hashlib,json,re,subprocess
from collections import Counter
from datetime import datetime,timezone
R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/external-components-20261107/current-phase56/p6-openmausbot'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads((Q/p).read_text(encoding='utf-8'))
def git(*args):return subprocess.check_output(['git',*args],cwd=R).decode('utf-8')
D=read('OWN_SOURCE_FIXTURE_PROVENANCE_INVENTORY.json'); T=D['trees']['delivered_PR48']; H=T['head']; MAIN=D['main_head_at_start']
now=datetime.now(timezone.utc).isoformat()
assert not (Q/'P6_REFERENCE_QUALIFICATION.json').exists()
inputs=[]
for rel in ['.cache/brain-design/PLAN.md','.cache/p5-design/PLAN.md','.cache/ROADMAP.md','docs/spec/RULES-PRECEDENCE.md','docs/spec/readme-answers.md']:
 p=R/rel; text=p.read_text(encoding='utf-8'); assert 'EXTERNAL-COMPONENTS-20261107' in text or 'external-component' in text.lower()
 inputs.append({'path':rel,'sha256':digest(p)})
assert inputs[0]['sha256']=='48baab48764f4f101d03f1ee117dc73eba6a8c836b23b77389d095cf5a0ac56e'
primary=[]
for name in ['UPSTREAM_PRIMARY_SOURCE_MANIFEST.json','UPSTREAM_PRIMARY_SUPPLEMENT_MANIFEST.json']:
 x=read(name)
 for v in x['results']:
  if v['status']==200:
   p=Q/'upstream'/v['path']; assert digest(p)==v['sha256']; primary.append(v)
x=read('UPSTREAM_EGRESS_CALLEE_MANIFEST.json'); assert digest(Q/'upstream'/x['path'])==x['sha256']; primary.append(x)
P={v['path']:v for v in primary}
def up(path,needle):
 lines=(Q/'upstream'/path).read_text(encoding='utf-8').splitlines(); found=[i+1 for i,s in enumerate(lines) if needle in s];assert found,(path,needle)
 return {'path':path,'commit': '5e3b992220cb04b02590ab338f5ebd6e8fef81c0','url':P[path]['url'],'sha256':P[path]['sha256'],'anchor_literal':needle,'matching_lines':found}
def own(path,name=None):
 v=T['files'][path];assert v.get('sha256'),path
 a={'head':H,'path':path,'sha256':v['sha256']}
 if name is not None:
  nodes=[x for x in v['functions'] if x['name']==name];assert nodes,(path,name);a['nodes']=nodes
 return a
def test(path,name):
 a=own(path,name);a['literal_selector']=path+'::'+name;return a
def fixture(provider,scenario):
 fs=[x for x in T['fixture_metadata_only'] if x['provider']==provider and x['scenario']==scenario and '/login/' not in x['path']];assert len(fs)==1,(provider,scenario,len(fs));return fs[0]
BCLI='src/trader_domain/brain_cli.py'; BS='src/trader_domain/brain_specs.py'; EX='src/trader_safebox/attestd/execution.py'; SP='src/trader_safebox/attestd/spawn_profile.py'
PT='tests/unit/brain/test_cli_parsers.py'; CT='tests/unit/brain/test_cli_parsers_codex.py'; GT='tests/unit/brain/test_cli_parsers_grok.py'; ET='tests/safebox/attestd/test_execution.py'
rows=[]
def row(i,topic,scope,disposition,external,ours,anchors,tests,fixtures,gap,remaining,native):
 rows.append({'id':i,'topic':topic,'owning_scope':scope,'proposed_disposition':disposition,'upstream_primary':external,'our_current_source_facts':ours,'our_source_anchors':anchors,'existing_literal_test_selectors':tests,'our_fixture_provenance':fixtures,'measured_gap_or_difference':gap,'remaining_exact_work':remaining,'native_coverage_qualification':native})
corpus='OUR retained CAPTURED fixture metadata and declared source digest prefixes match; parser test AST exists. No test executed by this audit. These are vendor-output observations, not actual UID/Root/IMAGE/router release acceptance.'
transport='Delivered PR48 actual implementation and real-pipe unit fixture inspected; current HANDOFF records historical focused execution B65/IR03 follow-up and SI6A B62. Those bounded receipts do not prove current cross-UID/router/full startup. Current integration TRAIN7 and release acceptance remain OPEN.'
row('OMB-P6-01','Claude structured quota, reset and overage','B5/B7, provider owner','REFERENCE_ONLY',
 [up('server/drivers/claude-limits.ts','export function claudeLimitRefusal'),up('server/drivers/claude-limits.ts','export function claudeLimitFacts')],
 'Our 2.1.292 parser records rate_limit_info.status/resetsAt; classify checks a clean successful answer before structured failure. It already separates 529/recovered retry from quota.',
 [own(BCLI,'classify'),own(BCLI,'_on_rate_limit')],
 [test(PT,'test_a_rejected_rate_limit_is_a_quota_until_its_reset'),test(PT,'test_http_529_is_overloaded_but_a_recovered_retry_is_an_answer')],[],
 'Upstream documents 2.1.295 api_error_params/isUsingOverage/model-window/credits fields, a different CLI pin. Our inspected test covers rejected+failed and allowed_warning+success, not an explicit rejected+valid-success row. No product defect measured; valid-success precedence already exists.',
 ['Reuse an OWN captured successful answer to prepare a clearly SYNTHETIC rejected/overage-success precedence control if a source owner selects the boundary; no need to replay existing success tests without that new control.','Accept any new quota/window/credits/reset semantics only after a redacted OUR 2.1.292 source event is available; do not import OMB text or enable extra spending.','Keep current authorized budget/account switching policy; no automatic quota evasion.'],corpus)
row('OMB-P6-02','Claude plain quota, auth and throttle texts','B5/B7','REFERENCE_ONLY',
 [up('server/drivers/retry.ts','export const USAGE_LIMIT'),up('server/drivers/claude-limits.ts','export function claudeApiError')],
 'Our anchored error table distinguishes session/weekly quota, throttle and login failures; an UNVERIFIED weekly row is already declared, while signed-out call is genuinely CAPTURED. Unknown assistant errors are not guessed sign-in.',
 [own(BS),own(BCLI,'classify')],
 [test(PT,'test_a_server_throttle_is_never_a_quota')],[fixture('claude_cli','S10')],
 'OMB broad retry/text classifier accepts newer wording. It supplies third-party examples for us, not OUR vendor evidence. Current weekly-row provenance debt predates this audit.',
 ['Qualify each proposed session/week/Opus/credits/429/auth phrase against OUR pin, retain DOC/UNVERIFIED/SYNTHETIC grades.','No regex broadening or new paid fallback from OMB wording. A selected parser remedy needs an OWN causal control and affected parser/spec/fixture tests.'],corpus)
row('OMB-P6-03','Codex quota/reset and auth','B13 current dependency / Phase7 owner, P6 transport unchanged','REFERENCE_ONLY',
 [up('server/drivers/codex-errors.ts','export function codexLimitFacts'),up('server/drivers/codex-errors.ts','export function codexSignInRefused')],
 'Our 0.162.1 exec --json parser handles object error items/turn.failed, anchored revoked-token evidence, and refuses guessed quota. OUR later S01 schema-success and S02 schema-constrained answer are CAPTURED on 2026-10-24.',
 [own(BCLI,'_on_codex_event'),own(BS)],
 [test(CT,'test_the_captured_dead_token_stream_classifies_not_signed_in'),test(CT,'test_an_uncaptured_quota_text_is_never_a_guessed_quota')],
 [fixture('codex_cli','S01'),fixture('codex_cli','S02'),fixture('codex_cli','S10')],
 'OMB app-server 0.160/0.160.1 RPC error/usageLimitExceeded/localized reset parsing is a different protocol/version from our 0.162.1 exec stream. Old source unverified narrative cannot erase actual later success captures.',
 ['Retain/reuse current S01/S02/S10, no repeat provider call for already captured success.','Before selecting quota/reset/auth variant additions, require OWN pinned exec stream and reset-time provenance; unknown quota stays CLI_ERROR.','If correcting stale unverified comments is separately claimed, change metadata only and retain original historical capture refusal.'],corpus)
row('OMB-P6-04','Warm processes and alternate transport','B5/B6/B13','NOT_SELECTED',
 [up('server/drivers/claude.ts','stream-json'),up('server/drivers/codex.ts','app-server')],
 'Our per-call owned pipes, frozen argv/environment, bounded reply and attested output are delivered. Codex uses exec --ephemeral, not app-server; Claude stateless invocation is intentional.',
 [own(BS),own(EX,'execute')],
 [test(ET,'test_pipe_eof_is_not_a_terminal_receipt')],[],
 'OMB persistent threads and general tool-driver sessions do not preserve our stateless no-tools output/custody contract by simple transport substitution.',
 ['Keep existing execution path. Any future transport selection is a separately claimed measured capability change, not a P6 drop-in performance fix.'],transport)
for i,driver,provider,version,needle,scope in [
 ('OMB-P6-05','server/drivers/acp/kimi.ts','Kimi','2.1.1','spawnArgs','B14 / Phase8 owner; current P6 reference only'),
 ('OMB-P6-06','server/drivers/acp/copilot.ts','Copilot','1.0.95','spawnArgs','B14 / Phase8 owner; current P6 reference only'),
 ('OMB-P6-07','server/drivers/acp/grok.ts','Grok','1.0.52','spawnArgs','B13 / Phase7 owner; current P6 reference only'),
 ('OMB-P6-08','server/drivers/antigravity.ts','Antigravity agy','1.3.5','antigravity.acp','B5/B6/B12')]:
 row(i,provider+' ACP reference',scope,'REFERENCE_ONLY',[up(driver,needle),up('server/drivers/acp/core.ts','session/request_permission')],
  'Approved project CLI pin is '+version+'. '+('Kimi/Copilot catalog rows are not runnable ProviderSpec entries in the actual SPECS mapping.' if provider in ('Kimi','Copilot') else 'Our current provider uses pinned non-ACP JSON invocation with existing CAPTURED corpus.'),
  [own(BS),own('src/trader_domain/brain_catalog.py')],[],[] if provider in ('Kimi','Copilot') else [fixture('grok_cli' if provider=='Grok' else 'agy_cli','S01')],
  'ACP schema, session state, permission broker and advertised client filesystem capabilities differ. Upstream driver comments/versions are not OUR pin proof. Denying session/request_permission alone does not prove no tool runs before permission; no exploit or safe no-tools capability was measured here.',
  ['Keep ACP disabled/not selected as a runtime change now.','Before any future ACP adoption, own version/help/protocol capture plus controlled no-effect tool-denial test must prove zero pre-denial effects, schema enforcement, bounded cancel and exact per-provider UID custody. Existing pin/phase/lease and full acceptance still apply.','No credential-file status reader or imported sign-in may replace our official status/canary flow.'],corpus if provider not in ('Kimi','Copilot') else 'No runnable current ProviderSpec/own ACP capture qualified. No foreign fixture is promoted into OUR corpus; later-phase provider implementation acceptance remains OPEN.')
row('OMB-P6-09','No-tools lockdown versus permission broker','B5/B6/B12-14','REFERENCE_ONLY',
 [up('server/drivers/acp/core.ts','readTextFile: support.clientFileSystem'),up('server/drivers/acp/core.ts','session/request_permission')],
 'Our Claude init requires reported tools/MCP metadata, only StructuredOutput is allowed, unknown/missing init is refused; Codex unknown item types fail closed; live drain stops at breach before EOF.',
 [own(BCLI,'_on_init'),own(BCLI,'_on_codex_item'),own('src/trader_safebox/attestd/tool_watch.py','watch_owned_pipe')],
 [test(PT,'test_without_the_init_event_a_claude_answer_does_not_count'),test(CT,'test_an_unknown_item_type_fails_closed_as_a_tool_action'),test('tests/safebox/attestd/test_live_watch.py','test_m23_the_captured_lockdown_init_stops_the_drain_at_its_line')],
 [fixture('claude_cli','S09'),fixture('grok_cli','S09')],
 'Claude S09 is CAPTURED init-with-Bash breach; Grok S09 is explicitly SYNTHETIC controlled owned-pipe event, not proof of vendor tool reporting. A final clean answer cannot certify absence of unreported tools.',
 ['Reuse existing parser/watch tests and real negative controls.','Grok/agy actual pin tool visibility and no-effect schema/tool contract still require their own B12/B13 qualified captures; retain UNKNOWN until then.','No permission-broker or tool whitelist widening.'],corpus+' Real provider/UID/Root chain acceptance remains separate.')
row('OMB-P6-10','Bounded call and cancellation/physical cleanup','B6/P6 owned execution, SI dependencies','REFERENCE_ONLY',
 [up('server/drivers/acp/core.ts','const endUncancelled'),up('server/drivers/acp/core.ts','session/cancel')],
 'Delivered PR48 HelperExecution._collect separately owns stdin writer/output reader/terminal waiter; EOF is not terminal receipt. Failure waits closed cleanup or holds helper; current transport budgets are explicit engineering values.',
 [own(EX,'_collect'),own(EX,'execute')],
 [test(ET,'test_cancellation_waits_for_helper_cleanup_before_propagating'),test(ET,'test_cleanup_failure_returns_no_output_and_holds_further_calls'),test(ET,'test_pipe_eof_is_not_a_terminal_receipt')],[],
 'Existing native/pipes component and current source already cover the reference purpose; no missing cancellation feature inferred from main missing unmerged execution.py. Pending actual IMAGE/UID/Root/ARM/default-composition relations cannot be replaced by OMB session/close.',
 ['Preserve existing clean/failed receipts; Root current PR48/TRAIN7 integration qualifies changed inputs and existing pending native producer scopes.','No additional copied lifecycle framework or repeated passed fixture suite for this reference audit. Actual Root/UID positive startup, target release and cleanup acceptance remain existing owners OPEN debt.'],transport)
row('OMB-P6-11','Credentials, environment and route fallback','B6/B12 / SafeBox custody','NOT_SELECTED',
 [up('server/drivers/acp/core.ts','const allowedCredentials')],
 'Our child env is explicit constants/allowlist, forbidden credential/proxy overrides are refused; no capture or credential file was accessed by this audit.',
 [own(BS,'render_env'),own(SP)],
 [test('tests/safebox/attestd/test_spawn_profile.py','test_environment_credentials_and_parent_injection_names_are_refused'),test('tests/unit/brain/test_env.py','test_the_whole_grok_environment_is_explicit_constants')],[],
 'OMB supports credential env and local account status readers in its own model. Those are incompatible with the approved project boundary and are not selected.',
 ['Keep official CLI status plus own authenticated canary/account context under existing custody. No API-key bridge, read/copy/sign-in import, paid fallback or provider-host file scan.'],transport)
row('OMB-P6-12','Outbound network and DNS rebinding cases','B12 and B10 container/image ownership','REFERENCE_ONLY',
 [up('server/bot-box/egress-gate.ts','const check = async'),up('server/bot-box/egress-gate.ts','const pinnedLookup'),up('server/browser/egress/policy.ts','export async function refusalFor'),up('electron/egress-addresses.mjs','export function addressClass')],
 'Actual plan Q8 requires blocking LAN/router/WireGuard/vps/Binance, other HTTPS initially, per-vendor host lists after measurement. No matching current native B12 egress acceptance was qualified by this audit; existing placement/P0 evidence is a different scope.',
 [],[],[],
 'OMB cloud gate resolves all addresses before decision and pins those addresses for HTTP/CONNECT; address classifier handles IPv4/IPv6, NAT64/6to4, metadata/private/link-local. It permits generic public targets, so it does not establish our Binance host denial, HTTPS-only scope, all-process route coverage, or actual RouterOS enforcement. No upstream runtime/dependency was adopted.',
 ['Use checklist in exact B12 owned native plan: all A/AAAA must pass; mixed public/private DNS, no resolution, resolver/decision error, rebinding/new DNS answer, IPv4-mapped IPv6/NAT64/6to4, redirects/new destinations, metadata/linklocal/private/own addresses, router/LAN/WG/vps/Binance, alternate ports and direct proxy bypass.','Inventory existing actual RouterOS/container policy and retained receipts under its owner before proposing new code. Parent reference audit does not authorize router changes or a new proxy.','Measure OUR pinned CLI hostname/DNS/TLS/telemetry/update destinations with authorized redacted network controls and preserve denies before tightening per-vendor rules. No active capture performed here.'],
 'OPEN: no current all-provider/whole-process Q8/B12 native target receipt supplied or inferred. Existing ARM/P0/role-control receipts are not network-policy acceptance.')
row('OMB-P6-13','Release pins, provenance and runtime activation','B5/B10/B12 current integration dependencies','REFERENCE_ONLY',
 [up('server/drivers/claude.ts','function claudeCliSupports')],
 'Our exact SPECS delivered keys are Claude/agy/Codex/Grok and exact versions above. Actual deciders.toml literal tree_sha256 entries are empty; LaunchProfile.require_ready refuses missing tree/timeout. Delivered release/runtime producers exist and are independently owned, so empty literals alone do not prove all paths permanently held.',
 [own(BS),own('src/trader_safebox/attestd/data/deciders.toml'),own(SP,'require_ready')],
 [test('tests/unit/brain/test_runner.py','test_no_call_without_an_explicit_tree_pin'),test('tests/safebox/attestd/test_protocol.py','test_unknown_release_pins_stay_held_and_models_stay_inside_the_profile')],[],
 'Upstream feature/version floors including unknown-version behavior cannot supply OUR actual binary tree, native version, UID, output/canary or release-witness provenance. Existing historical offline loader success is bounded; current activation/default producers remain OPEN in HANDOFF.',
 ['Reuse exact retained pins/captures/source receipts. Current PR48/foundation union and IMAGE/native startup owner must provide actual immutable tree/version/UID custody and current signed runtime composition, then existing full/ARM/release acceptance.','Do not copy upstream feature-support heuristics, invent a digest from version text, enable unsupported providers, or replay already-qualified unchanged evidence.'],transport)
row('OMB-P6-14','License and enterprise boundary','EXTERNAL-COMPONENTS P6 reference selection','REFERENCE_ONLY',
 [up('LICENSE','Apache License'),up('NOTICE','T3'),up('enterprise/LICENSE','enterprise')],
 'No upstream code/package/install/dependency or executable has been integrated; the fetched files are immutable reference text in ignored canonical cache.',[],[],[],
 'Root Apache-2.0 is not a blanket license for enterprise/. Enterprise license restricts production/redistribution; relevant egress adaptations retain T3 MIT notice. Node built-ins and zod/imported modules are source dependencies, not our installed locked Python runtime.',
 ['NOT_SELECTED: all enterprise code/runtime, unrelated UI/browser stack and general warm tool agent. B9 lifecycle/UI evaluation stays its later existing owner.','Before any future source copying or dependency integration, qualify exact selected-file/transitive license obligations, NOTICE modifications and native ARM/Python/runtime effects; no transitive implementation readiness asserted by this reference-only freeze.'],
 'No native compatibility claim: upstream TypeScript was neither built nor executed.')
# Corpus grades are distinct for parser and login artifacts.
corpus_groups={}
for group in ['parser','login']:
 fs=[x for x in T['fixture_metadata_only'] if ('/login/' in x['path'])==(group=='login')]
 corpus_groups[group]={'count':len(fs),'grades':[{'provider':p,'provenance':g,'count':n} for (p,g),n in sorted(Counter((x['provider'],x.get('provenance')) for x in fs).items())]}
provenance=read('OWN_RETAINED_CAPTURE_DIGEST_QUALIFICATION.json');assert len(provenance['rows'])==28 and all(x['status']=='MATCHING_RETAINED_CAPTURE_DIGEST_PREFIX' for x in provenance['rows'])
# Snapshot only selected existing coordination rows; no transcript or credential content.
hf=R/'docs/HANDOFF.md';hl=hf.read_text(encoding='utf-8').splitlines(); hfrows=[]
for i,s in enumerate(hl):
 if any(s.startswith('| '+x+' |') for x in ['P6 owned IMAGE transport and execution adapter','P6 full offline SafeBox release runtime qualification','P6 SI6A durable attestation producer and client','P6 foundation group integration train (PR48 + 106/128/131/135/136/140/142 + stacked 25/51/68/124/150)']):
  hfrows.append({'line_at_read':i+1,'text':s})
existing=[]
for rel in ['.cache/p6-full-closure/full-offline-release-v1/native-first/P6-OFFLINE-FULL-FIRST-b3f/result.json','.cache/p6-full-closure/sbox-attest-producer-v1/native-first/P6-SBOX-ATTEST-FIRST-c516-result.json','.cache/brain-impl/B5/results.json','.cache/brain-impl/B5-FIX/results.json']:
 p=R/rel;x=json.loads(p.read_text(encoding='utf-8')); e={'path':rel,'sha256':digest(p),'reuse':'HISTORICAL_BOUNDED_RECEIPT_NOT_REPLAYED_NOT_UPGRADED_TO_CURRENT_FULL_ACCEPTANCE'}
 if isinstance(x,dict):e.update({k:x[k] for k in ['head','state','scope','qualified','label'] if k in x})
 else:e.update({'record_count':len(x),'verdict_counts':dict(Counter(a.get('verdict','UNKNOWN') for a in x)),'source_identity_requalification':'NOT_PERFORMED_BY_THIS_AUDIT'})
 existing.append(e)
record={'utc':now,'task':'Current P6 bounded OpenMausBot reference qualification; Root/team ownership; Claude extra assignment WITHDRAWN','status':'COMPLETED_REFERENCE_QUALIFICATION_WITH_EXPLICIT_NATIVE_AND_CAPTURE_DEBT_OPEN','upstream_repository':'https://github.com/milind-soni/OpenMausBot','upstream_commit':'5e3b992220cb04b02590ab338f5ebd6e8fef81c0','effective_scope_inputs':inputs,'effective_scope':'EXTERNAL-COMPONENTS-20261107: B5/B6/B7+B12-14 current P6/prerequisite reference assessment. No later B9/UI/enterprise/source implementation expansion. Existing no-tools, per-provider UID, SafeBox, one Core/Store/risk and closed5/6 priority unchanged.','source_identity':{'canonical_main_at_inventory':MAIN,'actual_delivered_PR48':D['pr48_at_read'],'current_main_at_report':git('rev-parse','HEAD').strip(),'brain_cli_same_bytes_main_and_delivered':D['trees']['canonical_main']['files'][BCLI]['sha256']==T['files'][BCLI]['sha256'],'missing_main_is_not_missing_delivered':'Actual PR48 execution.py exists; generic attestd/core_rpc.py is not actual path: native account/status RPC modules have distinct names. No false absence finding.'},'artifacts':{p.name:digest(p) for p in Q.glob('*.json')},'corpus_groups':corpus_groups,'provenance_result':'ALL28_DECLARED_CAPTURE_DIGEST_PREFIXES_MATCH; no fixture grade promotion. Parser corpus and login corpus counted separately.','rows':rows,'existing_bounded_evidence':existing,'current_handoff_context':{'sha256_at_read':digest(hf),'selected_existing_rows':hfrows,'qualification':'Current owner-reported integrated status only; these are not new reviews or rejudged test receipts.'},'negative_selection':['Enterprise restricted code','Credential readers/imported sign-ins/API keys/paid provider fallback','Warm general-purpose tool agent','ACP runtime substitution without OWN no-tools/schema/provenance proof','Later B9/UI framework expansion'],'remaining_owner_actions':['Root records dispositions and named OPEN dependencies in current HANDOFF/phase56 acceptance without assigning more work to Claude during TRAIN7.','Provider source owners select only measured missing cases; existing pinned captured success and completed native controls are reused. New capture remains a separately authorized, controlled, redacted action.','Actual integration/native/ARM/Q8/default production startup/SI9/deployment/full5/6 acceptance remains with existing claimed owners. This reference audit neither grants nor closes those authorities.'],'actions_performed':'Read immutable upstream public raw text only; read immutable OWN Git/AST/fixture metadata, hash exact retained sanitized declared captures; save ignored canonical cache. No source edit/import/install/script execution/provider call/sign-in/credential file/network capture/native/Docker/router/deploy.','parent_frozen_work':'SYSTEM cbeb195 remains frozen; Root preparation review CLOSED0_SOURCE_PREPARATION_ONLY/main12acc. Original SYSTEM causal/native still UNRUN; no product fix authorized before actual diagnostic. QUERY b9/f1 PAPER reviews retained.'}
out=Q/'P6_REFERENCE_QUALIFICATION.json';out.write_text(json.dumps(record,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
report=['# P6 OpenMausBot reference qualification','',f'Frozen upstream: `{record["upstream_commit"]}`. OWN main `{MAIN}`, delivered PR48 `{H}`.','', 'Disposition: **REFERENCE_ONLY**. The useful output is a bounded checklist of quota/error/no-tools/network/lifecycle cases. No external runtime or dependency is adopted. Native release, current all-owner gates, provider-specific missing captures and phase acceptance remain OPEN.','', 'All 28 declared CAPTURED fixture source-digest prefixes match retained sanitized bytes. The parser and login corpora remain separately graded; synthetic/DOC/vendor examples are not promoted. Later genuine Codex S01/S02 captures are preserved despite older unverified narrative.','', '| Case | Topic | Proposed disposition | Measured difference / next step |','|---|---|---|---|']
for x in rows:report.append('| '+x['id']+' | '+x['topic']+' | '+x['proposed_disposition']+' | '+x['measured_gap_or_difference'].replace('|','/')+' |')
report+=['','The JSON contains exact primary URLs/SHA256, OWN Git/AST anchors, existing literal test selectors and each remaining owner action. Existing passing controls were inventoried and preserved; no native test was run.','', 'License boundary: Apache-2.0 root plus NOTICE/T3 MIT for relevant adapted egress source. Enterprise code is NOT_SELECTED. Any future copying requires its own exact selected-file and transitive qualification.','', 'No changes to product, credentials, provider sessions, router or frozen SYSTEM/query branches.']
md=Q/'REPORT.md';md.write_text('\n'.join(report)+'\n',encoding='utf-8')
proof={'utc':datetime.now(timezone.utc).isoformat(),'status':'QUALIFIED_REFERENCE_ONLY_SOURCE_AND_PROVENANCE','row_count':len(rows),'literal_test_selector_count':sum(len(x['existing_literal_test_selectors']) for x in rows),'all_literal_selectors_validated_against_frozen_ast':True,'all_primary_saved_bytes_rehashed':True,'all28_capture_source_prefixes_match':True,'current_brain_plan':inputs[0],'report_sha256':digest(md),'qualification_sha256':digest(out),'no_native_or_product_authority':'No native run/fullgate/target/release/phase closure granted. Existing physical/UID/clock/custody scopes retain their owners and OPEN status.'}
p=Q/'SOURCE_PROOF.json';p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof,indent=2));print('SOURCE_PROOF_SHA256',digest(p));print('Q',Q)
