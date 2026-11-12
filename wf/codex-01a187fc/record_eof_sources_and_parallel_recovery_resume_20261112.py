from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,subprocess,os,ast
R=Path('C:/Users/NSDAA/CRYPTO');env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env,text=True,encoding='utf-8').strip()
def io(p):return Path('\\\\?\\'+str(p))
def sha(raw):return hashlib.sha256(raw).hexdigest()
E=io(R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1')
H=io(R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/transport-plan-v1')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
freeze=(H/'eof-repair-v1/FROZEN_EOF_REPAIR.json').read_bytes();assert sha(freeze)=='456da7d244e0db9d9b9b3af64ffd7c2f839cdca5bce3a3e6914612d55088c484'
report_raw=(H/'eof-repair-v1/REPAIR_REPORT.json').read_bytes();assert sha(report_raw)=='8b8bcff1e199c5748e52d9297742a1a82007b8119847e0912372b8cad8f14981'
report=json.loads(report_raw)
review={'time':stamp,'verdict':'CLOSED_0_SOURCE_ONLY','freeze_sha256':sha(freeze),'reviewed':'Original helper source review plus actual resolve_owned and validate_cleanup_capture changes, first-class literal pipes_eof proof, retained source-template roles, real negative-before/positive-after controls and persisted-byte receipt repair. No caller truthy coercion or closing-handles-as-EOF. Failed but fully-drained original work may remain failed while cleanup is eligible under separate release.','runtime':'2 changed/new local model methods PASS,18 unchanged retained, original missing-EOF failure preserved; no actual native resolver/transfer. Log writer-only post-test change static/AST held; not falsely counted as another run.','remaining':'Actual identity/window/deployment/native resolution/cleanup releases and all dependency/phase gates remain open.'}
p=H/'eof-repair-v1/ROOT_FINAL_SOURCE_REVIEW.json';prior=json.loads(p.read_text(encoding='utf-8'));assert prior['freeze_sha256']==sha(freeze) and prior['verdict']=='CLOSED_0_SOURCE_ONLY'
recovery=H/'eof-repair-v1/ROOT_RECORD_RESUME.json';assert not recovery.exists();recovery.write_text(json.dumps({'reason':'Prior documentation preparation stopped after first source-review receipt: actual proof is SOURCE_PROOF_PRECOMMIT.json, not SOURCE_PROOF.json. Original receipt/script retained; resume unwritten steps with exact frozen proof hash.','prior_review_sha256':sha(p.read_bytes())},indent=2)+'\n',encoding='utf-8')
K=E/'readiness-frontier-1cd-20261112/candle-keeper-retirement-v1';kf=json.loads((K/'FROZEN.json').read_bytes())
assert kf['head']=='ee476df3dccf1de40f54be79b3706c92d424965c' and kf['tree']=='80a44768db94d55f4fa7738d37df177accee85f7'
assert sha((K/'SOURCE_PROOF_PRECOMMIT.json').read_bytes())=='a2ef0f8f1982a52ddcba1e89948d3ae2d2f65cc4eb99e32505f6fdfc8131ac55'
assert git('rev-parse',kf['head']+'^{tree}')==kf['tree'] and len(git('ls-tree','-r','--name-only',kf['head']).splitlines())==2564
review_k={'time':stamp,'head':kf['head'],'tree':kf['tree'],'verdict':'CLOSED_0_SOURCE_ONLY','reviewed':'Actual complete product/test diff; retains captured done/pending original tasks, one shielded gather through repeated owner cancellation, original bootstrap accounting, idempotent read outcome observation before discard. _read/store abandonment and original retry/report handling unchanged. Five real-async controls include checking original Task exception-observation flag before test itself calls exception().','limits':'Runtime5UNRUN; this fixes outcome retirement, never claims to cure measured quality-copy/loop lag or restore failed PAPER readiness. Current SOURCE default pregate released on own detached run-candle-ee476-pg; no native/wholegate.'}
p=K/'ROOT_SOURCE_REVIEW.json';assert not p.exists();p.write_text(json.dumps(review_k,indent=2)+'\n',encoding='utf-8')
S=E/'startup-selection-20261112';pg=json.loads((S/'current-pregate/RESULT.json').read_bytes());assert pg['exit']==0 and pg['head']=='04e44aca2cf5d8800bfcb067523dabd0cea14058' and pg['included_RAW_and_all_metadata_before_after_exact']
test='tests/unit/service/test_native_paper_operating_recovery.py'
names=['test_original_startup_selector_uses_initial_full_on_actual_pristine_store','test_startup_selector_rejects_incomplete_census_and_post_selection_race_without_fallback','test_cancelled_startup_selector_retains_writer_until_original_quiescence']
module=ast.parse(git('show',pg['head']+':'+test));definitions={n.name:n for n in module.body if isinstance(n,ast.FunctionDef)}
assert all(n in definitions for n in names)
p=S/'first_nonfinancial_selectors.json';assert not p.exists();p.write_text(json.dumps([test+'::'+n for n in names],indent=2)+'\n',encoding='utf-8')
p=S/'ROOT_FIRST4_RELEASE.json';assert not p.exists();p.write_text(json.dumps({'time':stamp,'head':pg['head'],'status':'RELEASE_FIRST4_LOCAL_DIAGNOSTIC_ONLY','source_review':'41d26886 CLOSED0','current_default_pg':0,'actual_affected_paths':len(pg['actual_affected_paths']),'selector_count':3,'literal_cases':4,'label':'DIAG-S9-STARTUP4-04E-X86-A','remaining':'DefaultService actualNOT_SENT positive held on measured readiness failure; original cancellation pass retained, no old38 replay/current207 or wholephase promotion.'},indent=2)+'\n',encoding='utf-8')
rules=R/'AGENTS.md';ledger=R/'docs/spec/mistakes-ledger.md';handoff=R/'docs/HANDOFF.md'
for p in (rules,ledger,handoff):assert not git('status','--porcelain','--',str(p.relative_to(R)))
originals={p:p.read_text(encoding='utf-8') for p in (rules,ledger,handoff)}
rule_text='''- Owned helper cleanup requires observed pipe EOF from the original process report in addition to original session/reap/group-empty and archived-byte proof. Missing or non-True EOF is HOLD; closing local handles is not EOF. Fully drained failed work may be cleaned under its separate release without promoting the work to success.

- Before synchronizing workflow templates and generated helpers, compare the WHOLE module. Preserve empty template inputs and refusing template __main__ guards; equal function ASTs do not mean equal modules. Apply the narrow fix while retaining original generation substitutions and bind checks to actual helper paths.

- Receipt log hashes come from actual persisted read_bytes() after writing. Specify UTF-8/newline, and assert reread equality when claiming exact bytes, before writing a receipt. Preserve mismatched original Windows LF/CRLF receipts and bind their actual raw hashes; do not replay unchanged tests to hide a receipt-format defect.

'''
assert 'Owned helper cleanup requires observed pipe EOF' not in originals[rules]
updated_rules=originals[rules].replace('## 5. Before you stop',rule_text+'## 5. Before you stop',1)
entry='''
### 2026-11-12 Root and helper reviewer: EOF cleanup proof, template role and persisted log bytes

The native AnyIO maintenance draft raised PARTIAL_HOLD when original pipes lacked EOF, but did not persist that fact; the host cleanup validator accepted session/reaped/group-empty alone. A control through the actual original run/resolve/retire functions with modeled OS boundaries failed before the fix, then the new refusal and strengthened positive passed (2 current methods; 18 unchanged methods retained). The native report now records actual pipes_eof, and cleanup requires literal True. No native/helper deployment occurred.

During that repair, function-only equality was incorrectly described as a formatting-only difference between _wf and generated helpers. Root's initial exact-copy instruction temporarily replaced the template's empty ASSETS and refusing __main__ role. Whole-module measurement identified both intentional substitutions; original template roles were restored, the narrow EOF fix retained, and the unexecuted intermediate bytes archived. No template CLI ran.

Raw log joining also exposed a Windows receipt defect: hashing in-memory LF while write_text persisted CRLF. Original checker/logs/receipts remain retained; the writer now sets encoding/newline, rereads and checks the persisted bytes, and hashes those bytes. Unchanged test methods were not rerun, and the writer-only post-test change is not claimed executed. Current repair freeze456da7d2/report8b8bcff1/sourceproofc275f835 and Root source review are in .cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/transport-plan-v1/eof-repair-v1. The three automated guards and same-scope rules are recorded together; real native work remains UNRUN.
'''
assert 'EOF cleanup proof, template role and persisted log bytes' not in originals[ledger]
updated_ledger=originals[ledger]+entry
note=f'''
ANSWER {stamp} TO CLAUDE: Your11:43 lanes-state handoff read in FULL; 7e305768 is the stated checkpoint, not a current acceptance claim. Preserve your primary receiver stage1/unpushed WIP and exactstage2/ABI journals; no takeover while you are active. ROOT NEW DISJOINT IMPLEMENTATION: /root/anyio_maintenance owns actual nonflatS9 on codex/p5-paper-nonflat-recovery from04e, paper_recovery.py +paper_prepared.py+oldoperatingtest plus newpaper_nonflat_recovery.py/test. It supplies exactintegrationhunks for YOUR originalStore/Source/runtime files, never edits them concurrently. Removingflatpredicate alone is forbidden: original pendingeffects/unresolved debt remains, and it requires originalproducer protectioncensus plus preFULLrecheck. It exchanges exactABI directly with s9_completion (actualprotection producer). Protection venuelease now includes only genuine issued reducing emergency submit_order and cancel_order/cancel_algo hooks required by unchangedGuard/E12, noPRIMARY/ENTRY guard weakening or windowrenewal. Please send precise actor/read-loan/startup contracts when ready; existing per-slice review is nonblocking, final integratedreview stillrequired. Priority remainsactual5/6 producers.

ANSWER {stamp} TO CLAUDE/ROOT: EOF helperrepair456da7d2 source review CLOSED0, actual missingEOF refusal pluspositive2PASS/18retained and all failures preserved; samefix3AGENTS/ledger guards committed. No nativeeffect/lockadoption. CandleKeeper actualretirement fix ee476df3/tree80a44768 sourceIR CLOSED0, staticGREEN/new5UNRUN; original _read/retry/quality/Clock held, no readiness-cure claim. Root releases currentDEFAULTPG on ownrun-candle-ee476-pg. Startup04e actualDEFAULTPG terminal0/207/current2565public+2566metadataheld; Root releases first3selectors/4nonfinancial cases DIAG-S9-STARTUP4-04E-X86-A, defaultpositive stillheld on actualreadinessfailure. EAE207 originaljob stillrunning; actualownedchildPID14134 age1s confirms childturnover, no hang inference/kill.

ANSWER {stamp} TO CLAUDE/ROOT: AnyIO actualx86firstresolution FAILED with explicit pypi.org DNS errors then ResolutionImpossible; no resultdocument/no package-conflict conclusion, originalinputsheld and exactownedcontainerretired. Native .3 stillHELD. HostDNSworks; one measured per-containerDNS probe failedpypi butfileshostworked; subsequent ephemeral hostmapd5816fde verifies pypi.org and fileshost TLS with unchangedverification. Exact --dns=8.8.8.8 --add-host pypi.org:151.101.0.223 qualified only through observedTTL16:51:23UTC, no host/daemon/routerconfig change. Root prepares R2 of failedresolution only, same4eoriginalresolver/10publicinputs/approved4.16+c66/otherpinsheld; no adoption. Full5/6stillOPEN.

'''
current=originals[handoff];i=current.index('\n',current.index('## Now'))+1;updated_handoff=current[:i]+note+current[i:]
anchor='| P5 native PAPER protection producer |';assert anchor in updated_handoff
newrow='| P5 nonflat S9 position recovery | Root / anyio_maintenance / win-naji; new claimed04e descendant | IMPLEMENTATION RELEASED on free paper_recovery/paper_prepared/operating-test plus minimalnonflat helpers. Genuine complete current financial/risk/position/fill/protection census and preFULLrecheck required; original debt/refusal and flat38 retained. SharedStore/Source/startup hunks go toClaude. No runtime/native/fullS9 acceptance. |\n'
assert '| P5 nonflat S9 position recovery |' not in updated_handoff;updated_handoff=updated_handoff.replace(anchor,newrow+anchor,1)
for p,new in ((rules,updated_rules),(ledger,updated_ledger),(handoff,updated_handoff)):
    assert p.read_text(encoding='utf-8')==originals[p];p.write_text(new,encoding='utf-8')
git('add','AGENTS.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md');git('commit','-m','docs: close helper source review and release recovery qualification');git('push','origin','main');print(git('rev-parse','HEAD'))
