"""Only run after a fresh app usage receipt confirms the user's 98% threshold."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,re,subprocess,sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';GH='C:/Program Files/GitHub CLI/gh.exe';H=lambda b:hashlib.sha256(b).hexdigest();xp=lambda p:Path(str(p)if str(p).startswith('\\\\?\\')else'\\\\?\\'+str(p));env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
assert len(sys.argv)==3 and sys.argv[1]=='--confirmed-threshold-receipt'
quota_path=Path(sys.argv[2]);quota=json.loads(quota_path.read_bytes());assert quota['usedPercent']>=98 and quota['windowDurationMins']==10080
stop_path=TA/'HANDOVER_ALL_OWNED_WORK_STOPPED_20261117.json';stop=json.loads(stop_path.read_bytes());assert stop['root_children_terminal']and stop['p6_tree_terminal']and stop['owned_runtime_jobs_terminal']and stop['claims_release_authorized_by_threshold']
def git(cwd,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=cwd,env=env)
def checked(p,h):
    b=xp(p).read_bytes();assert H(b)==h,str(p);return json.loads(b)
def save(p,j):
    with p.open('xb')as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return H(p.read_bytes())
head=git(R,'rev-parse','HEAD').decode().strip();assert git(R,'symbolic-ref','HEAD').decode().strip()=='refs/heads/main'
meta=git(R,'ls-files','-s','-z');entries=[e.split(b'\t',1)for e in meta.split(b'\0')if e];assert len(entries)==2487
for fields,name in entries:assert fields.split()[2]==b'0'and fields.split()[1]!=b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'and name!=b'deploy/router/bootstrap.toml'
inventory_path=TA/'HANDOVER_OPEN_PRS_AND_BRANCH_RECORDS_20261117.json';inventory=checked(inventory_path,'5046c4e86c545557304a2db65fa88a23248852d0ae382517b5fd82b60b65fab0')
prs=json.loads(subprocess.check_output([GH,'pr','list','--repo','prositesa/crypto','--state','open','--limit','100','--json','number,title,url,headRefName,headRefOid,baseRefName,isDraft,updatedAt'],cwd=R,env=env))
root_head=git(W,'rev-parse','HEAD').decode().strip();root_tree=git(W,'rev-parse','HEAD^{tree}').decode().strip()
p6_path=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/handover-budget-20261117-v1/P6_CURRENT.json';p6raw=p6_path.read_bytes();assert H(p6raw)=='300f6059aa5d0823902680c25f0c3fb06a4928ac9dfe59eaa8bd337559195065';p6=json.loads(p6raw)
source_plan=json.loads((R/'.cache/p5-birth8-factory20-type3-preparation/INPUT_JOIN_FINAL.json').read_bytes());N=xp(source_plan['birth_packet_path']).parent.parent;F=N.parent.parent;Q=F/'original-pre-s9-recovery-source3-r21-v1';R22=Q/'failed-start-physical-drain-source3-r22-v1'
checked(R22/'freeze-r2/SOURCE_FREEZE.json','f983d51bc31ff5d3fb51c47290eaea2e889bddedceb4a4dbea6d571d82c92183')
checked(R22/'freeze-r2/independent-composition-review-v1/RESULT.json','de749e61144079364d879148d81a3b1af0a9d4f065379b64d33f6489980d276d')
checked(R/'.cache/p5-pending-startup-composite-type1/RESULT.json','609c1501a550a04b8af26e21b34db8a39cb53c3fb1ad51c17e1b540671e2bf2a')
merge=checked(TA/'pr206-verified-merge-20261117-v1/RESULT.json','7a7eea4e43b6c07c7ce2ae48a8bab8227b90b466200c4081eb5d125ee909cfa9');adoption=checked(TA/'pr206-verified-merge-20261117-v1/CANONICAL_ADOPTION.json','5b6e5454b8811c330480c815f077dc7a00cfd32454ef32bf9464905dd4bf37cc')
at=datetime.now(timezone.utc).isoformat();records={
 'at':at,'status':'FINAL_SINGLE_HANDOVER_TO_CLAUDE_85437152_AT_USER_THRESHOLD','quota':quota,'owned_work_stopped':stop,
 'canonical':str(R),'canonical_parent_head':head,'root_worktree':str(W),'root_branch':'claude/p5-primary-receiver','root_head':root_head,'root_tree':root_tree,
 'open_prs_current':prs,'branch_inventory_path':str(inventory_path),'branch_inventory_sha256':'5046c4e86c545557304a2db65fa88a23248852d0ae382517b5fd82b60b65fab0','local_branches_fresh':git(R,'for-each-ref','--format=%(refname)%09%(objectname)','refs/heads').decode('utf-8').splitlines(),
 'p6_snapshot':{'path':str(p6_path),'sha256':H(p6raw)},'source3_current':{'freeze':str(R22/'freeze-r2/SOURCE_FREEZE.json'),'sha256':'f983d51bc31ff5d3fb51c47290eaea2e889bddedceb4a4dbea6d571d82c92183','independent_source_review':'de749e61144079364d879148d81a3b1af0a9d4f065379b64d33f6489980d276d','type3':'UNRUN','H':'STRUCTURAL_SPLIT_DEBT_OPEN','runtime':'UNRUN'},
 'claims':'ALL CODEX/ROOT/P6/CHILD-AGENT PROJECT CLAIMS AND FILE LEASES RELEASED TO CLAUDE 85437152; no active Codex writer/job remains',
 'sync':'NOT_RUN_UNSAFE_LEGACY_WORKTREE_PRESTATUS_207_UNMERGED; branch commits pushed; cache+memory mirror UNCONFIRMED; no LOCK_HELD invention',
 'plan':'Descriptive current state only, no fixed future plan; Claude chooses from actual state under existing user rules',
}
record_path=TA/'FINAL_SINGLE_HANDOVER_STATE_20261117.json';record_sha=save(record_path,records)
def rel(p):return str(p).replace('\\','/')
pr_lines=[]
known={181:'Current active-source PR; exact current permanent fixture is committed. Latest source3 R22 remains cache-only; H/type3/runtime/open full acceptance.',207:'Privacy fix draft: dependency integration/current input/readers/gates incomplete; see updated P6 snapshot and addendum. Never infer normal sync safe from source C0.',173:'Foundation integration ea90 supplier packet; whole combined admission incomplete, no full gate credit from prior suppliers.',188:'AnyIO cancelled-connection/source packet remains draft; exact source/gates/dependency disposition in retained packet.'}
for p in prs:
    status=known.get(p['number'],'OPEN/DRAFT or recorded branch state; no new acceptance inferred. Retained branch HANDOFF and immutable receipts are authoritative.')
    if p['number']in(31,45,53,143,204,205)or re.search(r'(?i)(?:phase|p)\s*(?:7|8|9|10|11|12|13|14|15|16|17|18|19|20)(?:\b|[-_])',p['headRefName']+' '+p['title']):status='PAUSED/SAVED later-phase work; no active Codex lane. Existing user 5/6-first rule remains.'
    pr_lines.append(f'| [{p["number"]}]({p["url"]}) | `{p["headRefOid"]}` | `{p["headRefName"]}` | {status} Read-only record command: `gh pr view {p["number"]} --repo prositesa/crypto --json headRefOid,body`. |')
block=f'''## NOW — ONE FINAL CODEX HANDOVER TO CLAUDE 85437152 ({at})

ACK / EXECUTED USER DECISION `CODEX-HANDOVER-AT-98-TO-CLAUDE-20261117`, including clarification on main26e: the verified account window is **{quota['usedPercent']}% used / {max(0,100-quota['usedPercent'])}% remaining**. Codex has stopped all its project work. **ALL Codex/Root/P6/helper file claims, work-board ownership and leases are RELEASED TO CLAUDE 85437152 now.** No transfer was activated earlier at14/8/6/4/3%. This is the state actually found at stop, not a fixed plan for Claude. Existing user rules continue; full5/6 remain OPEN, later7–20 remain saved/paused until their allowed turn. LIVE/paid/provider sign-ins/credential entry/RouterOS remain the user's.

### Same source and preservation

- Canonical coordination/cache/memory owner: `{rel(R)}`, canonical parent at handover `{head}`. Existing shared memory is `C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/`; do not create provider memory. P6 updated existing `project_pr-workflow.md` at SHA3784f907e93bd676648bd2018cfb2edb01771f438a1027d70bfa39578cc11c41; cache/memory mirror is not claimed.
- SAME unfinished P5 source: `{rel(W)}`, branch `claude/p5-primary-receiver`, PR181 head `{root_head}`, tree `{root_tree}`. Continue this work; preserve every private worktree and `.cache` delivery. Current physical product remains Source8: Servicefd076209 / Execution01b706e6 / Bootstrap247f3ee6, Sourcea07cf40e; permanent test fixture62c77f31 is committed, no transient observer remains. Do not mistake cache R22 for deployed/committed product.
- Final machine-readable snapshot `{rel(record_path)}` SHA`{record_sha}`; full current62/open-PR context and all2003/local branch NAME/OID records are in `{rel(inventory_path)}` SHA5046c4e86c545557304a2db65fa88a23248852d0ae382517b5fd82b60b65fab0. Inventory branch excerpts are recorded context and can be historical; unknown last acceptance remains verification debt. No refs/worktrees were deleted/rebased/reset/force-pushed.
- Root action journal `{rel(TA/'ACTIONS_01A1D35D.jsonl')}` records every repair/check/result/claim/merge and failed preparation. Preserve original RED/UNQUALIFIED/interrupted runs, do not replay GREEN without a changed/failed/concretely affected scope.
- **Protected** actual `deploy/router/bootstrap.toml`, oldOID007735c8c2f6a76bc7e5788597dbf8b32228b47f and all aliases: no body/stat/hash/materialization. Opaque old public-name recovery is under `.git/local-opaque-recovery/root-pr203-20261117-85010c6bffe446b99e942c085aba3bff/opaque/deploy/router/bootstrap.example.toml`; it was renamed only, NOT integrity-hashed. Do not inspect/delete it. Main is7-free; P5 worktree retains the privateNAME/oldOID as metadata-only skipped absent leaf. Do not blindly merge/copy/status unsafe legacy trees.

### Running/terminal work and actual process disposition

All owned processes are terminal per `{rel(stop_path)}` SHA`{H(stop_path.read_bytes())}`. Root child-agent dispositions and P6's final process statement are inside the final JSON above. Original test cleanup, source identities, exceptions and interrupted/preparation states remain separate. No trader-vps/.2 process was touched; production recorder/archive/model keep running.

| Frozen scope / worktree | Target and state | Exact retained result |
| --- | --- | --- |
| Source8 native first ENTRY, d2bf; same P5 source | .3/aarch64/Py3.14.8: first failed+teardown error, other2UNRUN, originalremovedtrue | `.cache/p5-birth8-positive3-native/DIAG-P5-BIRTH8-POSITIVE3-NATIVE-A/ROOT_ACTUAL_RESULT.json` SHA49f9b222d815e2d73d678568405e8a00d524dad02566e80e0df7a4c75ee62c77 |
| Original readiness-return one,971fa | .3: failed+error; genuine result seen1/overflow0 readyFalse missing USD_Mlisting/COIN_Mlisting/mark heartbeat; duplicate print was one event; cleanuptrue | `.cache/p5-native-readiness-return-one/DIAG-P5-NATIVE-READINESS-RETURN-ONE-A/ROOT_ACTUAL_RESULT.json` SHA5f93df728d89083791464040863dc425b081b461c64461e0f26eda7aa8592171 |
| Original producer observer2 one,8b083 | .3:69.4s firstpreludeFAIL/zero packets; originalremovedtrue; did not reach observer | `.cache/p5-native-universe-producer-one/DIAG-P5-NATIVE-UNIVERSE-PRODUCER-ONE-A/ROOT_ACTUAL_RESULT.json` SHA19cba99fe40eb0e01d5628944774f3265bd4e927ff44bd211b88e2dc862c92dc |
| Factory failed6, d2bf exact Source8 | original LinuxA: ALL6PASS/CLEAN, no fundingPASS replay | `.cache/p5-birth8-factory-failed6/DIAG-P5-BIRTH8-FACTORY-FAILED6-A/ROOT_ACTUAL_RESULT.json` SHAfec838b270f8d3a3ac96253c045a7dfaf28913f95a58f27b8401db47aa91677d |
| Source healthy1 / rest53 / restoredcold1 | original Linux diagnostics: healthy1PASSa870;52PASS1FAILd54 oldcut; cold1PASS/CLEANe038 after exact observer retirement | `.cache/p5-source-home-fix-healthy1`, `.cache/p5-candle-failed53-home`, `.cache/p5-cold-json-restored1`; exact receipts remain in current P5 report/journal |
| Current composite bd82 typing | Mypy1 PASS/162.085s; original2115+longshort+1686tools+Rsrc704/.pth identitytrue; no native run on pending-fix yet | `.cache/p5-pending-startup-composite-type1/RESULT.json` SHA609c1501a550a04b8af26e21b34db8a39cb53c3fb1ad51c17e1b540671e2bf2a |
| Older pre-S9 f5 typing | firstRED4 preserved, changed2PASS293 withExecutioncontextonly; not evidence for new R22 | `.cache/p5-pre-s9-source3-first-type/RESULT.json` SHA635ce952687f530cd006dda8619087ec8cbd75bdadc7e70bada76a901386aa35; secondfailed2 SHA293ac6a78807588e8ccbdc8f2b217b0506d9c86f5c513de06619ab634840e5e3 |
| PR206 formal7/current41a7 source; finalc599 | x86A/B1982PASS+1approvedskip each; nativeA.4/B.5 1983PASS0skip each; ownedlocks/rundirs clean | P6 current snapshot `{rel(p6_path)}` SHA`{H(p6raw)}`; final component admission3b5da5fd, evidence71f1523f; old origin/archive failed controllers unchanged and explicitly qualified reuse/bytecopy retained |

### Furthest P5 path proven and unresolved facts

No first accepted complete native PAPER order/save/physicalclose/restart path exists yet. Actual native first positive reached Service startup and owner, then original `wait_until_ready` returned false before ENTRY. Original source-return DATA shows listing trackers absent for BOTHvenues and markcount0; proof categories are suppressed without listings and their omission does NOT prove proofGREEN. Native code/fixture endpoint coverage exists for bothvenues; this is not proof requests succeeded. Underlying producer fault remains UNKNOWN. Do not guess crypto price/clock/network or relax readiness/TTL/deadlines.

The producer probe19cba stopped earlier because `start()` legitimately returned PENDINGNone while the SAME startupTask continued; `service.runtime` wasNone too, so old NoneISNone passed thenownerassertfailed. Fixturefinallyclosed service and set_closed before startup resumed643, explaining lifetime555 CLOSEDarm. **No settings identity/proxy-refresh bug was proved.** Source trace `.cache/p5-native19cba-prelude-source-trace-v1/FACTS.json` SHA2e91e61e6a68b21b8e086820884712fdfeba5a11bb5cc1a686d85d51feed631a.

Permanent fix62c77f3169d9beead5e8c23821b82a409c60edc52a3f0fbae2adeaa1d9182681 observes the original publicstartONCE then shields its same original native startupTask only onPENDING, holds it locally and verifies holderIS/resultNONNULL/publicruntimeIS/actualowner. No restart/newTask/clock/newtimeout/physicaldeadline reset; originalfinally alreadyjoinedthatTask. There is NO hard local fixturetimeout; faulthandler120 onlydumps. Delivery `.cache/p5-pending-startup-fixture1-remedy-v1/DELIVERY.json` SHA72e4a6944bfba42d4ec66794c2ee178973519f3c9b9ff2fbe6043e8a106ddadb; SourceC0f45663837edde7607f2ea28c2006b47023fd8631af0efeb54cc0dc0682b78c42. Actual Mypy609 applies COMPOSITEbd82ad7962a9fdc0841e05de42762233ccf7c4f025421505add157bdb0745e0b, not a new standalone62 typing/wholegate claim. Exact observer removal yields permanent62; do not restoreold574 and lose the correction.

Composite is a ready SOURCE/TYPE-qualified diagnostic only, nativeUNRUN: 4originalproducer roles+onewait task snapshot, max32/8perrole, passive native currentTask(loop) diagnostic identity on same thread only, otherwiseUNATTRIBUTED. No Taskauthority/frame/Root/clock/URL/body/header/credential/message read. Source scope/IR5d09/delta6e1cd/freez1815/oldRED0d489 kept. Old runnera952 pins old8362/oldhead and MUST NOT execute as-is. A fresh checked snapshot/HEAD/map/receipt/native-one starter is required for currentbd82; no copy/paste of stale launcher. The read-only command `Get-Content -LiteralPath C:/Users/NSDAA/CRYPTO/.cache/p5-pending-startup-fixture1-remedy-v1/DELIVERY.json -Encoding utf8` identifies actual permanent/composite paths. These are pending controls for actual state, not a plan imposed on Claude.

### Source3 pre-S9 + actual failed-start physical cleanup delivery

Latest SOURCE-ONLY R22 is `{rel(R22/'freeze-r2/SOURCE_FREEZE.json')}` SHAf983d51bc31ff5d3fb51c47290eaea2e889bddedceb4a4dbea6d571d82c92183. Product hashes: Execution1d85154a0957bb28de3b6a9d9813e8430ef9d8965e4a15466a0471d68c2b7b09, Service4097089096455bf7016b2b4b109ed734eeb2962b2c841aa327fe53ae21e83c30, testb27861c8977ed52dae2adcda9e0719f9f2e0022acc9bc6d4944205eaaabe0188. Products equal R1C022699c99beceafd48aba474aa4a00c416b7b35af331fa23a1ae71973281e895b; final helper-only composition C0de749e61144079364d879148d81a3b1af0a9d4f065379b64d33f6489980d276d; old50+new6 cases preserved, Ruff/format/compilePASS. **R22 Mypy3 and runtime are UNRUN; publicclose structural split has H acceptance DEBT OPEN.** Do not mark finished, promote older293, or waive H/gates.

The SAME genuinely staged preview/risk/Engine resumes original durable records BEFORE unchangedS9+configactivation, stays private untilpublication; CREATED/SENT same-file tests and strongsame original Task identity/cancellation controls are sourceauthored. Failurecleanup actual source/log proves final originalExecution_close reported retained startup error AFTER its own task/economic/request/actor drain, and Service aborted remaining preview/quote/context/clock/Runtime. Borrowed Hub.stop belongs contextfinally, so was not attempted. Receipt `{rel(Q/'failed-start-retirement-readonly-v1/ACTUAL_FAILED_START_RETIREMENT_TRIAGE.json')}` SHA0005537f025602f3738d450675f93ad1b7e5a015d14a31783e85132196672c2e. R22 privatecenseddrain keeps SAMEcreatedCloseTask via originalissuedweakref+owner-local strong sentinel retention beforeawait; currentfield/message/_closed/.done alone are NOT retirementproof. Publicclose preserves same originalerrorgroup, Service continues borrowers onlyafter genuinecompletion and reportserrorsatend. No newregistry/Root or operationalgrant.

Preparation `.cache/p5-failed-start-drain3-type-preparation/PREPARATION_FREEZE.json` SHA64e61ada22808600e4c1f014fc0628e5012fd5e93cadce472fb3481116791f55 is an OLD HOLD template forR1/old8f60/currentaec+old907f. **Do not run it as-is.** NewR2f983/testb278/currentpermanent62-map3b05 andcurrentHEAD/C0must be rebound, complete NAME/OID/private exclusion +all2115/archive3/long-short/tools1686/canonicalRsrc704/.pth checked. Same actual `_asyncio`/loopAPI is diagnostic only; Windows onlystdLib/build/type/sync, producttests originalLinux/native. No source3 work was installed in P5 W; preserve both prior f5 and R22 deliveries.

### Merge/source queue, P6 and sync state

PR203 is verifiedMERGEDca17c2cd193bcecc2613697f897cb3c145985f14. PR206 is verifiedMERGED `{merge['merge_commit']}`, tree `{merge['merge_tree']}`, parents26e+c599; canonical adopted/preserved5publicfiles/index2487 proof `{rel(TA/'pr206-verified-merge-20261117-v1/CANONICAL_ADOPTION.json')}` SHA5b6e5454b8811c330480c815f077dc7a00cfd32454ef32bf9464905dd4bf37cc; actualmainHFdoc3f6. Source3selector589348/d9e928/c39c147 is onmain. Original3containers wereused9smallPASS; threeheavy capacity stillUNPROVEN; at most2heavy native untilmeasured, .3 wasfirstP5 and.4/.5 formallegs. Userstarts/stopsRouterOScontainers; nevertests.2/emulatesARM/deployLIVE.

Persistent allow_auto_merge was explicitlyrequested and attempted(PATCH200) but returnedfalse, so doNOTclaimenabled; responsibleverifiedmanualmerges werecompleted. Full5/6OPEN. PreviousRoot merge queue after203/206 listed173,188,181 andactualprerequisites;207privacyfix is currentlyinflight/prepared perP6 snapshot. This records priorities asfound, not a fixed futurehandoverplan. Source3normalstrategy/filled/nonflat/CREATED/SENT/midnight/all17exits/HYG82+mutable5RED/defaultAdminC/pairMARKET/wholeauthoritativeLinux+ARM/integratedreview/mainmerges/requiredrelease+deploy remain unfinished; no boundedpass substitutesfullphase.

P6 final descriptive snapshot `{rel(p6_path)}` SHA`{H(p6raw)}` gives native201/Core19/paired13/portal/canary/SI9 and exactleases/PRheads/results. Effective P6exit audit36aefa and all originalsourcepackets are retained; React17/real sign-in deferral doNOTwaive original6portal/TEST/canary obligations. 207 uses `.cache/p56-sync-prestatus-worktree`; latest actual branch/merge/cleanup state is in the stopJSON/P6snapshot, do not assume the older0bf/frozen343 ascurrentafter a dependencymerge. Preflightfe363/source-diffreviewffaac/addendumc2ee/originalmanifest58889 remain; these are NOT PG/runtime acceptance. Private/controller hardcoded26e readers needcurrent3f6/post206qualification; no PG207/test was credited. Worktree/viewcopies are temporary andmustnotdeletewithoutverifiedrecovery.

**Normal sync was NOT run because the current pre-status traversal can stat/hash old007735 aliases across1912legacy registeredtrees beforefilter;207unmerged/unqualified.** There is no discovered bounded approved sync path. No fakeLOCK_HELD/imaginedmirror success. All Root tracked source/fixture commits wereordinarypushed; ignoredcache/sharedmemory mirror remains UNCONFIRMED. Existing localcanonicalcache is available toClaude onthissame laptop. Do not invoke unsafeCLI, readprivatebootstrap, deletelegacytrees, breakwatchlocks, or improvise anothermirror tohide debt. Keep existing background userproduction/archive tasks separate from ownedCodexjobs.

### Exact current open PR heads and saved records

No acceptance is inferred from DRAFT/MERGEABLE/emptyCI. Branch descriptions/old HANDOFF may be historical; immutable qualifiedreceipts remainauthoritative. This table plus the full357KB inventory covers every openhead and all localbranch NAME/OIDmetadata without lostrefs. For unresolved receipt qualification, the exactread-only command given inspects the recordedbranch; no GREEN isinvented.

| PR | Exact head at handover | Branch | Current recorded disposition / read-only next command |
| --- | --- | --- | --- |
{chr(10).join(pr_lines)}

**End of the ONE handover entry.** Claude85437152 owns all releasedCodexwork andchooses nextactions fromthisactualstate underuser'sexistingrules. No fixedfutureplan or newroutinehandoverquestion.

---

'''
p=R/'docs/HANDOFF.md';old=p.read_bytes();assert old==git(R,'cat-file','blob',head+':docs/HANDOFF.md'),'canonical HANDOFF has unrelated uncommitted bytes'
assert git(R,'diff','--cached','--name-only','--','docs/HANDOFF.md')==b''
text=old.decode('utf-8');assert '## NOW — ONE FINAL CODEX HANDOVER TO CLAUDE 85437152 ('not in text
lines=text.splitlines();assert lines and lines[0].startswith('# HANDOFF')
released_rows=0
for i,line in enumerate(lines):
    if not line.startswith('|'):continue
    cells=line.split('|')
    if len(cells)>=5 and re.search(r'(?i)codex|root|postcommit_controls|recovery_source|native_quote_integrated_review',cells[2]):
        cells[2]=cells[2].strip()+'; RELEASED TO CLAUDE 85437152 at verified98% '
        cells[-2]=' STOPPED CODEX OWNER; prior state/evidence retained: '+cells[-2].strip()+' '
        lines[i]='|'.join(cells);released_rows+=1
summary='## ملخص للمستخدم (Arabic summary for the user)'
if summary in lines:
    si=lines.index(summary);lines.insert(si+1,'');lines.insert(si+2,'- وصل رصيد كوديكس إلى ٩٨٪ استخدام، فتوقف كل عمله وسلّم جميع مهامه وملفاته إلى Claude 85437152 في مدخل التسليم الواحد أعلى هذا الملف. طلب٢٠٦ مدموج ومثبت محليًا؛ ٥ و٦ مفتوحتان، والمزامنة العامة غير مأمونة حتى تأهيل إصلاح٢٠٧. لا خطة مسبقة مفروضة على الاستلام.')
new=lines[0]+'\n\n'+block+'\n'.join(lines[1:]).lstrip('\n')+'\n'
assert p.read_bytes()==old;p.write_bytes(new.encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--','docs/HANDOFF.md'],cwd=R,env=env,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','docs: hand all Codex work to Claude at the verified weekly threshold','--','docs/HANDOFF.md'],cwd=R,env=env,check=True)
commit=git(R,'rev-parse','HEAD').decode().strip();subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD:refs/heads/main'],cwd=R,env=env,check=True);assert git(R,'ls-remote','origin','refs/heads/main').decode().split()[0]==commit
receipt={'at':datetime.now(timezone.utc).isoformat(),'status':'ONE_HANDOVER_MAIN_COMMITTED_PUSH_VERIFIED_ALL_CLAIMS_RELEASED_TO_CLAUDE85437152','head':commit,'parent':head,'handoff':'docs/HANDOFF.md','quota':quota,'state_record_sha256':record_sha,'state_path':str(record_path),'stopped_proof_sha256':H(stop_path.read_bytes()),'global_sync':'NOT_RUN_UNSAFE207_UNMERGED_EXPLICIT_DEBT','all_projectwork_stopped':True}
rh=save(TA/'FINAL_SINGLE_HANDOVER_COMMIT_20261117.json',receipt)
print(json.dumps({'handover_commit':commit,'receipt_sha256':rh,'state_sha256':record_sha,'open_prs':len(prs),'canonical_handoff':str(p),'global_sync':receipt['global_sync']}),flush=True)
