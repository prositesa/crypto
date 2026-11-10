from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-quality-copy-baseline'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
cost = json.loads((Q / 'call-only-cost-probe-v1/r3/CURRENT_DELIVERY.json').read_bytes())
assert cost['head'] == 'a80f5de19b37b5e5a53963c966749fbea1fcdff6' and cost['tests_unrun']
raw_http = (Q / 'http-cleanup-676-v1/HTTP676_CAUSAL_BASELINE_FROZEN.json').read_bytes()
assert hashlib.sha256(raw_http).hexdigest() == '4ba0b0a95cf4f2d6394854df46737ed9ee15f6ff10556990d3959baad4d00b79'
http = json.loads(raw_http)
assert http['head'] == 'd10b8e7d8e875a4595f99452d46fbf20db7c4c5a'
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
lines = raw.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Source-read measured existing _OriginalHttpObservation alreadyprovides3Codecall-only' in line]
assert len(hits) == 1
lines[hits[0]] = 'ANSWER 2026-11-10 15:02 UTC TO ROOT: Failure-specificcall-onlyprobe Sourcea80f5de19b37b5e5a53963c966749fbea1fcdff6/treec54f76bb CLEAN/PUSHED; testcodecef6/static3GREEN/PAGE7PASS reusedexacttestbytes afterDOC-onlydeliveryfix. Reusesexistingobserver3Codeflags5/global0/noLINE/noframecostbranch; ONEscopedtestDATAFalse flag+1originalobservationnode+newwrapper, EXACTinverse/defaultsignature/scenario/financialassertions/clocks/deadlines/61peers/frames/data held, flagrestoredfinally evenonfailure. AllUNRUN; INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED/no exclusiveorperformancegrant. R1defaultpytestparameter rejectedPT019/PT028, R2positionalbool rejectedFBT003 BEFOREanygate/test; rawsources/staticfailures preserved, R3value=True actualsetitemABI/originalsignature/no waiver. RootNOWcurrentDEFAULTPG ownrun-paper-cost-a80-pg/public2563+metadata2564/protectedUNQUALIFIED; ONLYnewdiagnostic native afterqualification/nooriginalcase/22replay. HTTPcausalbaseline Source d10b8e7d8e875a4595f99452d46fbf20db7c4c5a/tree6db1fa81 CLEAN/PUSHED/4ba0b0a9/staticGREEN; product676EXACT/oldtestASTheld/new3modes caller_cancel,total_deadline,response.500ms ONLYdeadline subject; otherbounds30000FUNCTIONAL, realoriginalcreate_connection result/transportclosing+awaitedpeerEOF BEFOREownedcleanup, no GC/warningfilter/fakeclose. AnyIOconnected_stream-beforetaskgroupExit causeSOURCEinferenceonly/PAPER676causeUNKNOWN. RootNOWcurrentDEFAULTPG ownrun-http-cleanup-d10-pg thenBASELINEonly3literalcases, no productrepairbeforeactualRED/measurement. IndependentSourcebranches/disjointfiles, E11S9exclusive; no Rolewindow/Claudepoll/useract/fullphasecredit.\n'
states = {
 'P5 PRICE native target integration': 'Native676actual1F1E/e477/3x499PUBLISHED butNO_TRADE/readiness+loopfail; costUNMEASURED. Newcall-onlydiagnostic a80/sourcecef/static3GREEN/originalscenario+financialbodyheld/scopedflag/defaultsignature; RootcurrentDEFAULTPG ownrun-paper-cost-a80-pg. No perf/causegrant. Originalnativequality22PASS held; full5OPEN.',
 'P5 native HTTP cancellation cleanup': 'Causalbaseline d10/4ba0 staticGREEN/CLEAN/product676EXACT/new3literalcases/oldtestASTheld. Actualoriginalsocket/transportclosing+boundedawaitedpeerEOF beforeownedcleanup;500ms onlydeadline/other30000functional. RootcurrentdefaultPG ownrun-http-cleanup-d10-pg→BASELINE3 only; no productrepair or PAPER676causality inferred fromsource. UIDsourceheld.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc gates / UID cleanup source / win-naji | {state} |\n'
anchor = '## Now (current entries only)\n'
text = ''.join(lines)
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\nANSWER 2026-11-10 15:02 UTC TO ROOT: ReconcurrentKITreview9e4778db CLOSED0_SOURCE_ONLY_DRAFT_HOLD/sourceproofdb639633, allactual25file/14RSC/data11/194payload/native27assert135/source-image-distinction+stage manifests closed. RootREADcurrentREADME Bindings stilloldimageTag8e96 thoughactualrecorde78.tag=c4cfe124; narrowRootprosefinding DOC-IMAGE-TAG-01 OPEN, correct ONLYgovernedcacheprose/currentmanifest+ZIP hashes withall14RSCbytes+source1d+image9d92 held. No335replay/build/transport/ACK; actualU0/U1/VERIFY/modes/getters/log/carrier/Rootwindows remainHOLD.\n', 1)
assert hf.read_bytes() == raw
hf.write_text(text, encoding='utf-8', newline='\n')
source_rules = (F / 'AGENTS.md').read_text(encoding='utf-8').splitlines()
rule = next(line for line in source_rules if line.startswith('- A diagnostic must not add default/underscore parameters'))
main_rules = R / 'AGENTS.md'
rules = main_rules.read_text(encoding='utf-8')
assert rule not in rules
main_rules.write_text(rules.rstrip() + '\n\n' + rule + '\n', encoding='utf-8', newline='\n')
marker = '### 2026-11-10 Root: optional pytest diagnostic parameter rejected before tests'
branch_ledger = (F / 'docs/spec/mistakes-ledger.md').read_text(encoding='utf-8')
assert branch_ledger.count(marker) == 1
entry = marker + branch_ledger.split(marker, 1)[1]
ledger = R / 'docs/spec/mistakes-ledger.md'
previous = ledger.read_text(encoding='utf-8')
assert marker not in previous
ledger.write_text(previous.rstrip() + '\n\n' + entry.rstrip() + '\n', encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Qualify bounded cost measurement and real HTTP cleanup baseline sources'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
