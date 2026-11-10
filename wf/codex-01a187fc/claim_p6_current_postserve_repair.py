from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/project-status-remaining-dd262f'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
Q = B / 'current-coherent-6a24/postserve-repair'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
assert git('rev-parse', 'HEAD').decode().strip() == '6a24ad4ec53d908c5345bc4bbd90e0e052621267'
assert not git('status', '--porcelain') and not Q.exists()
raw = (B / 'current-coherent-6a24/affected-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '13fc59740eb0aab7083b11ce4f91d11485273b336b7049972062b3cca3df437f'
actual = json.loads(raw)
assert actual['outcomes'] == {'failed': 3, 'passed': 7386, 'skipped': 1}
Q.mkdir()
paths = ['scripts/linux_si9_root_control.py', 'tests/unit/deploy/test_si9_route_b_controls.py', 'tests/unit/scaffold/test_linux_si9_root_control.py']
baseline = {name: {'sha256': hashlib.sha256((W / name).read_bytes()).hexdigest()} for name in paths}
sbx = (W / 'src/trader_safebox/sbx.py').read_text(encoding='utf-8')
assert 'def _stop_run(' in sbx and 'web.close()' in sbx and 'self.pairing.close()' in sbx and 'self.devices.close()' in sbx
proof = {'status': 'CLAIMED_BEFORE_EDIT; ACTUAL_CURRENT_STOP_LIFETIME_CONTRACT_READ', 'source': '6a24ad4ec53d908c5345bc4bbd90e0e052621267', 'actual_complete_RED': '13fc59740eb0aab7083b11ce4f91d11485273b336b7049972062b3cca3df437f', 'actual_failures': [row['id'] for row in actual['failures']], 'lease': paths, 'baseline': baseline, 'measured_postserve': ['backup', 'journal', 'sbox.db', 'stars.db', 'stars.db-shm', 'stars.db-wal', 'vault.lock', 'vault.tv1', 'vault.tv1.prev'], 'source_cause': 'Current SI8 _run/_stop_run owns and closes Pairing/Devices after listeners stop; old8e _side_listeners created Devices without its lifetime close. Raw _step4_serve captures state_serving before SIGTERM and post_serve after actual waitpid; two current positives report missing only the old leaked sbox WAL pair after graceful stop.', 'correction': 'Exact postserve DATA pins/companion expected rows only; strengthen original current-live/graceful-cleanup measurement. Express existing typed constant as literal Assign with type comment, preserving strict definitions-only AST oracle. Recompute native AST pin through original algorithm after ONLY two literal removals in _si9b_tables; other26 native functions and135asserts must hold.', 'holds': ['No product/SBX/kernel/FD/timer/control-flow/exception/skip/oracle-policy change', 'No old KIT/R8/currentimage acceptance', 'No source/template blind replacement', 'No new test/native dispatch until static/inverse/frozen preflight', 'No7386 replay or whole RED upgrade']}
(Q / 'CLAIM.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
hf = W / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT: SourceclaimBEFOREedit SAMEPR1666a24 Rootpersonalpostserve/definition repair, currentnormalA7386P3F1approvedskip/CLEAN13fc5974/Balreadyrunningfrozenindependent. Exact3paths scripts/linux_si9_root_control.py +wholeRouteBtest +scaffoldRootControltest; product/SBX/kernel/timers/FD/casepolicyuntouched. CurrentSBXnew_stop_run closesownedPairing+Devices afterlisteners; rawhelperpostserve snapshotAFTERgracefulwaitpid, actualtwofailuresexcludeonlyoldSboxWALpair. UpdateEXACTmeasuredpostserve9names/data+companion+strictcleanupassertion; nooptionalunknownnames/retirewaiver. TopROUTE_B_DATA_PINS typedAnnAssign→literalAssign+typecomment keepsstrictdefinitions-onlyoracle unchanged. Native27 includetable: originalalgorithmnewpinonlyaftertwoDATALiteralremovals, allother26+135assertsheld/inverseproof. CLAIMpacketcurrent-coherent-6a24/postserve-repair/CLAIM.json; Source static/freeze/currentPG/actualfailed+affectedchecks beforebuild, preserveRED7386/no wholepromotion; oldKIT/R8notcurrent. NoRole/RouterOS/device/operator/Claudeinboxact.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
prefix = '| P6 SI9 authenticated initialization and recovery |'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '| P6 SI9 authenticated initialization and recovery | Root01a187fc personal repair / win-naji | Current6a24 normalA7386P3F1approvedskip/CLEAN13fc5974/Bindependentongoing. Root3pathrepairCLAIMBEFOREedit exactcurrentpostserve9names+typedliteralconstant declaration, native27/tablepinqualifiedandother26/135assertsheld. No product/SBX/kernel/FD/timer/policy change. Static/currentPG/failed+actualaffected/sourcefreeze/newimage/R8/KIT/nativeRootroles/release/full6OPEN. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim current SafeBox shutdown pins and static data declaration repair'], ['push', 'origin', 'claude/p6-si9-init']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True)
print('CURRENT_POSTSERVE_REPAIR_CLAIM_PUSHED', git('rev-parse', 'HEAD').decode().strip())
