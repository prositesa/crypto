from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
q = root / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
p = q / 'DIAG-HTTP-HANDOFF-D10-ARM-A/ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(p.read_bytes()).hexdigest() == '92592a5eac72f047c96ed4152bce2300455c8095dd958bc8e61ce6a76141ae7f'
j = json.loads(p.read_bytes())
assert j['outcomes'] == {'failed': 1, 'passed': 2} and j['router']['removed']
hf = root / 'docs/HANDOFF.md'
raw = hf.read_bytes()
s = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
entry = 'ANSWER ' + datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC') + ' TO ROOT: FIRSTnativeHTTPd10 actual1FAIL2PASS65.5s/CLEAN/public2563RAW+metadata2564held/complete+removedTRUE/92592a5e. caller_cancel passedlocaltransportis_closing butpeerEOFnotobserved, originalassert589kept; totaldeadline+healthyPASS. ActualcauseUNKNOWN: not enough to claim leakedphysicalsocket/AnyIOhandoff or fakeEOFtest. Rootreleases SAMEHTTPbranch/W toRecon failure-specificownedphysicalterminalmeasurement inNEWcontrol only; source676product+old3casesheld, currentfixedbounds/assertionsunchanged, realpeer/thread/socketwitness beforefinally, no warningsuppression/GC/fakeclose/vendorpatch. Statics/proof/freeze only; Rootowns PG/native. UIDindependentqualitycontributorSourcepreparation, E11S9twofindingrepair. Userlogcapacityproposal f1f442a7 prepared/NOEXECUTION, preserveslocalNVMe log snapshot before single memory1000→4096 change. ExplicituserapprovalPENDING because currentKIT P-ROS12 says No log setting is changed; floor4096 neverrelaxed/noRoleACK/window. InitialinlinePowerShellproposal parsefailedBEFOREfile/write/effect; fixedstandaloneWF py_compile0 preservesRouterOS dollar signs/quotes.\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
lines = s.splitlines(keepends=True)
hits = [i for i,l in enumerate(lines) if l.startswith('| P5 native HTTP cancellation cleanup |')]
assert len(hits) == 1
lines[hits[0]] = '| P5 native HTTP cancellation cleanup | Recon failure-specificsource / Rootqualification / win-naji | Actuald10local3PASS0bbb, FIRSTnative1FAIL2PASS65.5s/CLEAN/complete+removed92592a5e. caller_cancel transportclosingPASS/peerEOFfalse; causeUNKNOWN/no productfix or leakclaim. SAMEbranch newterminalmeasurement controlbeforeownedcleanup; old3/product676held, no warningsuppression or budgetrelax. RootPG/native afterfrozen. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
rule = '\n- RouterOS command text containing quotes or dollar variables must be authored in a standalone UTF-8 workflow/data file, never nested inside PowerShell inline Python. Compile the workflow before running it and preserve parse failures; a parser error is not an executed router action.\n'
agents = root / 'AGENTS.md'
agents.write_text(agents.read_text(encoding='utf-8').rstrip() + '\n' + rule, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md', 'AGENTS.md'], ['commit', '-m', 'Preserve native HTTP failure and prepare bounded log-capacity decision'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
