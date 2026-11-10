from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-quality-copy-baseline'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
raw_result = (B / 'DIAG-P6-IMAGE1D-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw_result).hexdigest() == '7ce76186face2fee3c5dda86965689a87faebb3d0cab3e3d2f6d9769d1371164'
r = json.loads(raw_result)
assert r['outcomes'] == {'passed': 335} and r['router']['removed'] and r['included_RAW_and_all_metadata_before_after_exact']
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=F, env=env).decode().strip() == '67681bb8380c209ffbd70c0179a0f241ab149d23'
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT: RootCLAIMS failure-specific boundedcall-cost probe ONLYexisting tests/unit/service/test_native_paper_market_refresh.py onSAMEquality676W/branch; originaltest/Source4/quality22/clock/deadlines/61peers/frames/thresholds/data literallyheld. Newprobe callsoriginalsamecase underEXPLICITseparate3Code PY_START/PY_RETURN/PY_UNWIND mask7/global0/noLINE/noFrame/noValuecapture; fixedboundedcounter byactualthread+Code, inclusive/self timings keptseparate/nestedyield unsupportedrefused; flags/alltoolmasks/overflow+callbackcleanup beforeafter recorded, no falseCOST-OFF or performancegrant. Sourceonly/statics/frozen thenRootnativefailure-specificmeasurement, no originalcase replayunchanged. IndependentUIDclaims actualHTTPcancellation cleanup existing src/trader/adapters/base/transport/httpx2_transport.py +tests/contract/transport/test_lifecycle.py onisolated codex/p5-http-cleanup-676 Wp5-http-cleanup-676 fromexact676, samecanonicalcache/memory; FIRSTreadactual6761F1E/rawresourcewarnings+realclose/contracts/installedlibrary, authorcausalregression onlyandfreeze, RootbaselineREDbeforeproductfix. No guessedcause/ResourceWarningfilter/GCforcing/faketransportclose/deadlineincrease/fundingpermission. Root ownsPAPERhelper/probe, UID transport+contractdisjoint, E11existingS9filesexclusive, ReconKITreviewonly. No .3rolewindow/currentnativequeueFREE. Full5/6OPEN/noClaudepoll/useract.\n'
hf_branch = F / 'docs/HANDOFF.md'
branch_raw = hf_branch.read_bytes()
branch_text = branch_raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert branch_text.count(anchor) == 1
branch_text = branch_text.replace(anchor, anchor + '\n' + entry, 1)
assert hf_branch.read_bytes() == branch_raw
hf_branch.write_text(branch_text, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim bounded paper call-cost measurement after actual native failure'], ['push', 'origin', 'codex/p5-quality-copy-baseline']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env, check=True)
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
old = 'RootRELEASES FIRSTnativecurrent2module335 boundedDIAG-P6-IMAGE1D-ARM-A OWNrun-p6-image1d-diag-arm/official845diagnostic/router-pytest/strictcleanup/all2512RAW; no protectedRolewindow or .4/.5.'
assert text.count(old) == 1
text = text.replace(old, 'ActualFIRSTnativecurrent2modules TERMINAL335PASS0other/33.5s/CLEAN/aarch64Py3.14.8/completeTRUE/removedTRUE/all2512RAWheld/courier2512skip0/7ce76186; oldlocal33596f4+PG0+imageS1actual23PASS retained. No fullphase/RootRolepromotion, no protectedRolewindow or .4/.5.', 1)
lines = text.splitlines(keepends=True)
states = {
 'P6 SI9 authenticated initialization and recovery': '1d actual335PASS x86/96f4 ANDfirstARM/7ce76186/CLEAN/all2512RAWheld/removedTRUE; defaultPG0+imagebuiltc4/new9d92/S1actual23PASS retained. DraftKITe6cd/ZIP261e/doc-onlya1/Source1dheld, Recon integratedreviewrunning. ActualU0/U1/modes/getters/log/Rootroles/window/operatorACK/fullgates/merge/release/deploy/full6OPEN; no transport.',
 'P5 PRICE native target integration': 'PAPER676actual1F1E/c4feb4d8/CLEAN/removed;3x499PUBLISHED butNO_TRADE/loopP993966ms/criticalframes+booksmissing, COSTUNMEASURED. Rootclaims explicitbounded3Codecall-onlytimingprobe existingmarket_refresh test (noLINE/frames/values/thresholdchange). UIDisolatedactualHTTPcancelcleanup causalregression beforeproductfix; quality22ARMpass held, full5OPEN.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / existing disjoint helpers / win-naji | {state} |\n'
row = '| P5 native HTTP cancellation cleanup | UID /root/uid_peer_causal_repair / Root gates / win-naji | Claimed isolated codex/p5-http-cleanup-676 from676; exacttransport+contractlifecycle only. Read actual1F1E/resourcewarnings/currentcontracts, authorrealcausalregression+freeze FIRST; Rootbaselinebeforeproductfix. No warningfilter/GCforcing/deadlineincrease or assumedcause. |\n'
assert '| P5 native HTTP cancellation cleanup |' not in ''.join(lines)
pos = next(i for i, line in enumerate(lines) if line.startswith('| P5 PRICE native target integration |'))
lines.insert(pos + 1, row)
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record native image checks and own measured paper failure diagnostics'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True)
