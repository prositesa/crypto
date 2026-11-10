from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/first-primary-market-union-v1/cost-only-off-v1/owned-cleanup-v1/E11_PER_PAGE_RECEIPT_SOURCE_PROPOSAL.json'
D = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/UID_STEP4_EXEC_ORCHESTRATOR_PROPOSAL.json'
assert P.is_relative_to(R)
long_path = str(P)
P = Path('\\\\?\\' + long_path)
failure = {'status': 'PRESERVED_PREPARATION_FAILURE_BEFORE_ANY_MUTATION_OR_LEASE', 'error': 'Nonextended canonical long Windows Path.read_bytes returned FileNotFoundError; PowerShell had read it. Existing long-path rule requires checked containment plus extended path; exact bytes/SHA qualified below before any lease.', 'logical_path': long_path}
(R / '.cache/claude-85437152/si8/ROOT_SUCCESSOR_CLAIM_LONG_PATH_FAILURE.json').write_text(json.dumps(failure, indent=2) + '\n', encoding='utf-8', newline='\n')
assert hashlib.sha256(P.read_bytes()).hexdigest() == 'e81fe84a248ba0a644bb6ade63d886fb097c14a4febe273fd03ad6106f6f101d'
assert hashlib.sha256(D.read_bytes()).hexdigest() == '5264147442c3339ae6dae011ec8746301fe18342fc2ea7eb9b6e439008983821'
proposal = json.loads(P.read_text(encoding='utf-8'))
W = R / '.claude/worktrees/p5-paper-current-integration'
for path, input_row in proposal['source_inputs'].items():
    assert hashlib.sha256((W / path).read_bytes()).hexdigest() == input_row['sha256'], path
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO RECON/UID/E11: Root FULLreadactualE11pageproposal e81fe84a+7currentinputhashes VERIFIED and UIDexecproposal52641474+actualFD3/36009ec4. RELEASE exactdisjoint TEST-only successors, SAMEownedbranches, claimBEFOREedit theninverse/static/freeze/Rootchecks. RECON currentPAPER56e/748 ONLY3test observer+keywordnodes: defaultFalse observe_pages, samefailedONE costFalse/pagesTrue,6originalCodes/32boundednativeUTCscalar slots, HTTPresponse→JSON→KlinePage→HistoryMerge→scopedPUBLISHED|STALE. No startTimeinvented (actualqueryendTime+interval+limit), handlerpagesseparateHANDLER_GENERATED; missing/overflow/ambiguousUNKNOWN, no bodies/prices/objects/frames retained, no newClock/Rootreads, HTTP5/COSTOFF/caps/61peer/30s/alloracles/product unchanged. Shared_complete ONLYactualsynchronousadd_history854→855/857/directoriginalcaller; ensure ownbracketretirement onalloriginalexception/unwindpaths, no globals/unownedcallbacks andscopeproofbeforeactualnative. UID RouteB7a ONLYNEWtestexec helpers+twooriginalpositive callsites+newOWN256pressureexecpositive+ONEoriginalheldinode refusalcontrol; originalrawhelper/pressure/native/controlbytes/oldasserts/1024/900/60+30 held. EXISTINGrun_bounded90s cleanexecorchestrator→SAME0400/publicKAT/originalverify_bound_state(existingledger)→UNCHANGEDrawforkserve; compareoriginalownedpath/inode/binding, no BoundState/keyserialization/import/init/newGENESIS/Popen/ambientFDclose. Ownsessionkillpg/reap originalhelper; allparentownedpipesstayvaliduntilfinally. No actor/permission/device/production action. E11 owns readonlysourceproof/review onlyafterhandover; Root owns tests/native/finaltrain. Full5/6OPEN, no passedreplay/wholegateupgrade.\n'
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
rows = text.splitlines(keepends=True)
for title, owner, state in (
    ('P5 current PAPER consumer integration', 'Recon /root/recon_takeover /win-naji; E11 readonly sourceproof, Root queue', 'Actual748costOFF RED1+teardownERROR1/CLEAN retained. Rootfullproposal e81fe84a/hash7qualified; RELEASE finiteSAME3TESTpageDATA observer source toReco: actualHTTP→decode→merge→scopedpublication withUTC/32slots, noClock/product/budget/inputchange. Authorclaim/inverse/static/freeze thenRootONEchangedfailednative; no14/4cold/3/19 replay, firstPRIMARY/full5 OPEN.'),
    ('P6 SI9 init, binding verifier, sbox health, ADV-12 key owners', 'UID /root/uid_peer_causal_repair source / Root queue / win-naji', 'ActualFD3 3PASS/CLEAN36009ec4, baseline14/14 vsOWNpressure270 beforeoriginalguard; historicalwholebcfREDcauseUNKNOWN. UID cleanexec test-only finitelease52641474 nowRELEASED: sameheld/state originalverification thenunchangedfork, ownrun_bounded90s, no1024/900/pin/productchange. e36failed14PASS retained; sourcefreeze+focused4next, no7136replay/full6/actualroles acceptance.')
):
    prefix = '| ' + title + ' |'
    hits = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    assert len(hits) == 1
    rows[hits[0]] = f'| {title} | {owner} | {state} |\n'
assert hf.read_bytes() == before
hf.write_text(''.join(rows), encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim measured page receipt and clean child descriptor remedies'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('FINITE_DISJOINT_SUCCESSOR_SOURCE_LEASES_RECORDED')
