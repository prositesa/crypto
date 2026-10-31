from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def output(*a):return subprocess.check_output(['git',*a],cwd=WORK,encoding='utf-8').strip()
assert output('rev-parse','HEAD')=='5136e7d910c7e81bb3e0f5cd6045da5000723cc3'
assert not output('status','--porcelain')
review=ROOT/'.cache/p6-full-closure/integrated-ir26-status-source-review.json'
assert sha(review)=='93f073382188f2d847de1a9a56810944de208a680c1ce29072f37a1098937110'
name='src/trader/agent/brain/runtime.py'
new='tests/unit/brain/test_status_cancel_cleanup_lifetime.py'
assert not (WORK/new).exists()
claim=dict(format='p6.r12-status-cancel-context-lifetime-code.v1',owner='ROOT01a187fc/win-naji; codeauthor /root/p6_helper_runtime',source_basis=output('rev-parse','HEAD'),effective_scope='SAME R12 contract511/full6/amendments6/SI6A/QSI3-1A3, correct cancellation composition within existing Core APIs/wire. No feature expansion.',cause='IR26 source-confirmed EXITED-before-C followed by immediate Core permit retirement makes Root postfence helper.failure; no genuine cleanupACK reaches Core and CANCELLING/UNKNOWN stays busy. Actual native causal witness still needed; not nativeRED.',existing_only=[name],new_only=[new],before_sha256={name:sha(WORK/name)},goal='Implement bounded Core cancellation/permit lifetime using existing authenticated cleanup evidence: mark cancel/non-admissible immediately; exact protected STATUS permit retirement and physical-debt release follow actual proven cleanup for dispatched operation. Known no-start can retire immediately. If safe within contract, current exact authenticated late cleaned status.report may consume ONLY cleanup debt, never positive report/DONE_OK or session revival. No guessed/native-free ACK.',nonchanges='Root status_fence/helper.failure/EOF/nonce one-shot/custody/UID/protocol/cancel budgets unchanged. Never clear UNKNOWN by time/socketEOF/JSON/desiredcode/cross-session report; never reuse/revive permit/op/SID, add cleanup refund, admit new provider work, or weaken owner.retire_status fsync/identity checks. No new retries/sleeps/timeouts/fields or old test weakening.',tests='New meaningful literal DATA Core state transitions/admission/late report denial/actual owner retirement ordering, using existing honest DATA fixtures. No nativeRoot/UID/auth fixture claim. Existing tests readonly. Parent will run focused meaningful controls; actual Root causal witness remains explicit.',read_only_dependencies=['src/trader/sys/service/brain_account_context.py','src/trader_domain/brain_adminwire.py','src/trader_domain/brain_invocation.py','src/trader_safebox/attestd/status_execution.py','deploy/router/brain_account_homes.py','deploy/router/brain_root_policy.py','deploy/router/brain_spawn_helper.py'],code_output=str(HERE/'files'),scope_boundary='If evidence requires another existing file or contract amendment, STOP before editing it and send exact required delta; do not invent an unsafe partial correction.',parallel='Parent source5136 frozen first70+affected20 native running; author writes cache ONLY, no Git/WT/docs/manifest/native/router/CLI/agents. Same integrated reviewer is completeIR26, no per-slice blocking requirement.',phase_ready=False)
for dependency in claim['read_only_dependencies']:
    claim.setdefault('readonly_sha256',{})[dependency]=sha(WORK/dependency)
path=HERE/'CLAIM.json';assert not path.exists();path.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
before=HERE/'before'/name;before.parent.mkdir(parents=True,exist_ok=True);before.write_bytes((WORK/name).read_bytes())
pin=sha(path)
p=WORK/'docs/HANDOFF.md';original=p.read_bytes();lines=original.decode('utf-8').splitlines()
at=next(i for i,x in enumerate(lines) if x.startswith('- **P6 integrated startup CURRENT CLAIM'))
lines[at]+=' NEW IR26sourcefinding93f07338 STATIC_CAUSAL_PATH_NEEDS_NATIVE_WITNESS: immediatepermitretire+racyEXITED canleaveCANCELLING busy; notnativeRED. ClaimedBEFOREcode '+pin+' CoreONLYruntime+newcleanup-lifetimetest/cacheproposal; preserveRootpostfence/unknown/one-shot/allbudgets, no fabricatedACK. NEXT codeauthor actualdispatch/READY thenparentCAS/focusedcontrols/actualcausalwitness/SAMEreviewclosure. FirstSBox70+affected20 actualnativeRUNNING on5136/2177/ZIP35728375; no finalverdict.'
at=next(i for i,x in enumerate(lines) if x.startswith('| P6 R12 SBox STATUS binding'))
lines.insert(at+1,'| P6 R12 cancellation context lifetime | ROOT01a187fc / win-naji; claimed '+pin[:16]+' before author dispatch | OPEN IR26 sourcefinding93f07338, actualcausalnativewitness pending. Core runtime ONLY+newtest cacheproposal; delay exactpermit retirement untilgenuineknowncleanup fordispatchedoperation ifcontractsafe, canceladmissionimmediate/no latepositive. KeepRootpostfence/UNKNOWN/identity/wire/budgets. No source edits yet; parentfirstSBoxnative running. |')
at=next(i for i,x in enumerate(lines) if x.startswith('- 2026-10-30 (ROOT '))
lines[at]+=' IR26 sourcefindingOPEN: immediateSTATUSpermitretire canpreventgenuineRootcleanupACK; newCore-onlyrepairclaimedbeforecachecode. ActualRootcausalwitness pending; no falseACK/UNKNOWNwaiver.'
assert p.read_bytes()==original;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): claim STATUS cancellation lifetime repair'],['git','push','origin','claude/p6-attestd-runkinds']):subprocess.run(a,cwd=WORK,check=True)
print(json.dumps({'claim_sha256':pin,'before':claim['before_sha256'],'source_after_claim':output('rev-parse','HEAD')}),flush=True)
