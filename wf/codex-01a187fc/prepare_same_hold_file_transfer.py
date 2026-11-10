from pathlib import Path
from datetime import datetime, timezone
from types import ModuleType
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
U = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
D = U / 'sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1'
X = Path('\\\\?\\' + str(D))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
SRC_SHA = '276b470893adae770c60ef6d6daf5be85631ce0af5577ec203fe0e7dfe0769fa'
source = X / 'same_hold_original_api_DRAFT.py'
raw = source.read_bytes()
assert sha(raw) == SRC_SHA
assert sha((X / 'DONE_API_REMEDY_FROZEN_PACKET.json').read_bytes()) == '237b4d489edd2410f5ca044a792110cd927030e33fbd6a2a7df6fe2857a59602'
assert sha((X / 'E11_ORIGINAL_DONE_FIXED_SOURCE_REVIEW.json').read_bytes()) == '3024457fca06a1a931f4c73d4a42fd6e557afc72cc264807fd9d2a97bd2d9c64'
module = ModuleType('_root_source_reviewed_api_adapter_prep')
module.__file__ = str(D / 'same_hold_original_api_DRAFT.py')
# This fixed WF has only stdlib imports/constants/definitions at module scope.
# The original project CLI is NOT imported; no run_once or lock/network is called.
exec(compile(raw, module.__file__, 'exec'), module.__dict__)
module._pinned_inputs()
TL = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/deploy-manifest-v1/link-remedy-v1/lock-fixture-v1'
formal_raw = (TL / 'PRE-P6-DEPLOY6E9E-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert sha(formal_raw) == '1f150e8ce2f6137654ad1c679cf42add1c61680f3c7c1acf46a6745054eb6d07'
native_raw = (TL / 'DIAG-P6-DEPLOY6E9E-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert sha(native_raw) == '012c221de1e501f5213e02776eb86a5fc88c96815e19713e99eba8e67b927522'
assert json.loads(formal_raw)['outcomes'] == {'passed': 1894}
assert json.loads(native_raw)['outcomes'] == {'passed': 30}
WAIT = 120.0
ack = {'format': module.ACK_FORMAT, 'scope': module.SCOPE, 'adapter_sha256': SRC_SHA, 'cli_head': module.CLI_HEAD, 'cli_sha256': module.PINS[module.CLI], 'candidate_sha256': module.PINS[R / module.SELECTED], 'default_manifest_sha256': module.PINS[R / '.cache/sync-router/manifest.json'], 'noop_sha256': module.PINS[U / 'pre_transfer_readonly_DRAFT.py'], 'bootstrap_receipt_sha256': module.PINS[U / 'ROOT_ACTUAL_DIRECTORY_BOOTSTRAP.json'], 'original_directory_ids': module.ORIGINAL_IDS, 'target': 'trader@172.31.0.3:22', 'single_attempt': True, 'lock_wait_s': WAIT}
module._validate_ack(ack, SRC_SHA, WAIT)
def put(name, value):
    target = X / name
    assert not target.exists()
    target.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    return sha(target.read_bytes())
review = {'status': 'CLOSED0_SOURCE_ONLY_ORIGINAL_API_INTEGRATION', 'reviewer': 'Root nonauthor', 'source_sha256': SRC_SHA, 'same_finding_peer_review': '3024457fca06a1a931f4c73d4a42fd6e557afc72cc264807fd9d2a97bd2d9c64', 'whole_source_read': True, 'actual_interface_inputs_read': ['Original Context repo/git_dir/common/home/runner/env/windows fields', 'Original Done code/out/err/ok and Runner stdin/env/timeout ABI', 'Qualified exact6e parser/Host/selected-manifest locked_command producer'], 'public_pins_now_held': {str(path.relative_to(R)): value for path, value in module.PINS.items()}, 'reused_actual_qualification': ['6e formal full4affected1894PASS1f150', '6e native new30PASS012c', 'U source policy d69c and original-directory bootstrap9c9c'], 'order': 'ONE original canonical held_lock -> recheck pins -> fresh original3IDs/6absence NoOp -> ONE original selected-manifest locked_command/deploy -> original finally release', 'new_ssh_envelope': 'Original pinned ssh_argv/openssh_tool/quote_argv via actual Runner; exact original NoOp bytes/IDs/120s. Independently reviewed changed envelope, not old runtime credit.', 'past_failure_retained': 'eeef/8ee/stub83 and E11OPEN127eb preserved; actual Done fixed in276b with original-declaration99DATA proof, no actual operation yet', 'scope': 'Only2 public fixture files on trader-test, never Roles/RouterOS/RSC execution/start/P0/production', 'required_after': ['Archive actual native Done NoOp, original result and source before/after', 'Post-copy original3ID join required; self-captured after hooks are not original ID credit', 'Tar remote metadata only; full remote hash remains later governed native prepare', 'Actual target HC U1 before U2/probe/role start'], 'limits': ['Lock wait is nominal120s, original tasklist can exceed it; no elapsed/FIFO repair claimed', 'No nested main/dispatch/second CLI/lock, break_lock, force, retry, adoption, manual SCP', 'No prior ACK reuse, new API ACK single consumed attempt', 'Both phases OPEN']}
review_sha = put('ROOT_ORIGINAL_API_INTEGRATION_REVIEW.json', review)
ack_sha = put('ROOT_SAME_HOLD_FILE_TRANSFER_ACK.json', ack)
release = {'review_sha256': review_sha, 'ack_sha256': ack_sha, 'adapter_sha256': SRC_SHA, 'status': 'ROOT_RELEASED_ONE_FILE_ONLY_OPERATION_AFTER_PAPER_TERMINAL', 'prior_paper': '3bd original financial1F1E/643294e9/CLEAN/removed; no accepted order', 'window': 'Root exclusive ordinary trader-test until adapter terminal. No other native/SSH/copy/Role window.', 'exact_files': [{'image_sha256': '9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c', 'bytes': 168741376}, {'rsc_sha256': 'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb', 'bytes': 15257}], 'roles_start_rsc_root_ack': False, 'actual_operation': 'NOT_STARTED', 'post_original_id_join': 'Recon SOURCE DRAFT in progress, required only after actual success'}
release_sha = put('ROOT_SAME_HOLD_RELEASE.json', release)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main' and not git('status', '--porcelain=v1', '-uno').strip()
head = git('rev-parse', 'HEAD').strip()
P = R / 'docs/HANDOFF.md'
before = P.read_text(encoding='utf-8')
text = before
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
def one(predicate, replacement):
    global text
    rows = [line for line in text.splitlines() if predicate(line)]
    assert len(rows) == 1, len(rows)
    text = text.replace(rows[0], replacement, 1)
one(lambda x: x.startswith('ANSWER ') and 'TO ROOT/UID P5: 3bd64d42e/tree d5a4f290/' in x,
    f'ANSWER {stamp} TO ROOT/UID P5: Original costOFFfinancialPAPER FIRST3bd TERMINAL1FAIL1teardownERROR/89.2s/CLEAN/complete+removed643294e9c8b90981eec94d2633f105132834b90f2a7540b9f9423f5eef82c26d. Boundedactual4x499PUBLISHED1m3m30m1h; 1h499incomplete/coverage0, loopP995617ms/lagP952568ms/clockunusable/resyncinvalid/61breadthUNKNOWN; book1requested1FAILED/0loaded. TraceoverflowTRUE/pagegradeUNKNOWN/costOFF/masksqualified, frontierDATAd7207001 no perfbenefit/solecause inference. Constructorwhole126PASS7a9f/currentPG0/sourceIR16298 remainbounded; no replay126. UID samequalityREADONLY nextcausalproposal fromactualcurrent+oldstacks, no source/observer/tests untilspecificRootdisposition. HTTPe872 currentPG0/207paths/new2baselineUNRUN queuedafterP6filewindow. No acceptedPRIMARY/fill/default/recovery/fullphaseclaim.')
one(lambda x: x.startswith('| Phase 5 full closure |'),
    '| Phase 5 full closure | Root01a187fc runtime / UID nextcausalproposal / win-naji | OPEN. Product3bd actualwhole126PASS7a9f/currentPG0/IR16298; originalfinancial1F1E6432 beforeP4/coverage0, actual4x499pages not performance acceptance. UID readonlynextsourceproposal; HTTPe872 PG0/new2baselinequeuedafterP6filewindow. Accepted order/durableresult/recovery/default/additions/currentaffected/finaltrain/integratedreview/merge/deploy/acceptance OPEN. |')
one(lambda x: x.startswith('| P6 connection-worker parent death kernel controls |'),
    '| P6 connection-worker parent death kernel controls | E11 frozen source / Root qualification / win-naji; PR172DRAFT | Currentd1b51a108/tree38218512/f6cd frozen source600, only oldoutercall→existingrun_bounded/sameargv/inheritedcwd+env/15s+unusedimport. RootSAME sourceIR2d0224dd CLOSED0; old19defs/90asserts andnew6 held byinverse, productionhelper/runner exact. CurrentdefaultPG run-p6-parentd1b-pg INFLIGHT; all10currentUNRUN. Old0b1a/PGRED17b11 retained/no waiver. x86currentaffected/native10/finaltrain/roles/generalproc-failure/full6 OPEN. |')
one(lambda x: x.startswith('| P6 sync/deploy mutex lifecycle |'),
    f'| P6 sync/deploy mutex lifecycle | Root actualone-attempt owner / Recon source / E11 peer review / win-naji | Fixed276b+E11SAME3024457f CLOSED0_SOURCE +RootAPIreview{review_sha[:8]}; originalDone99DATA notnetwork. RootNEWACK{ack_sha} authorizesONE SAMEoriginalheld_lock→freshoriginalIDs/absence→originallocked_command selected2 underSAMEhold; no retry/override/nestedCLI. Current .3filewindowRootreserved, operationNOTSTARTEDuntilrootlauncher. PostoriginalIDjoin required, Recon draftauthoring. TarremoteMETADATAONLY/noRole/RSC/startACK; elapsed/FIFO/full6 OPEN. |')
extra = f'ANSWER {stamp} ROOT P6 FILE-ONLY SAME-HOLD RELEASE: RootAPIreview{review_sha} +E11SAME3024457f fixed276b source accepted forONE governedoriginalAPI attempt. NEWexactACK{ack_sha} atU/sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/ROOT_SAME_HOLD_FILE_TRANSFER_ACK.json; release{release_sha}. Reusesactual6e formal1894/native30/oldUreview/9pinnedinputs+original9c9c3IDs, newactualNoOp AFTER originalacquisition beforeoriginaldeployremotehash/tests/copy. Exclusiveordinary.3 fromnowuntilterminal; noothernative/SSH/rolewindows. PriorSINGLEb074+REARM10d977 zero-copyLOCK_HELD consumed, no oldACKreuse/retry/lockbreak/processcontrol/deletions. TargetONLYtwo public fixture files tar9d92+01c76, originaltest-before-copy/after/rollback/default12 preserved; no RootRole/RSC/RouterOS/probe/start, HC U1HOLD. Post-originalIDjoin remainsmandatory (ReconDRAFTonly), no after-hookself-IDpromotion. BothphasesOPEN; RootWFailure643 archived/currentnextUIDreadonly, HTTP2queued. AllcachecurrentmirrorsUNCONFIRMED; sourcecommits pushed.'
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + extra + '\n\n', 1)
assert git('rev-parse', 'HEAD').strip() == head and P.read_text(encoding='utf-8') == before
P.write_text(text, encoding='utf-8', newline='\n')
git('add', '--', 'docs/HANDOFF.md')
assert git('rev-parse', 'HEAD').strip() == head
print(git('commit', '-m', 'docs: release one governed file-only transfer under original hold'))
print(git('push', 'origin', 'main'))
print('MAIN', git('rev-parse', 'HEAD').strip())
print('ACK_SHA256', ack_sha)
print('REVIEW_SHA256', review_sha)
