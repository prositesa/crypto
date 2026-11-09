from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/integration/receipts'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
P = Q / 'native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
old_label = 'DIAG-PRIMARY-FIRST-5B-X86-A'
folder = R / '.claude/worktrees/run-first-primary-5b-x86/.cache/linux-gate' / old_label / 'run-0001'
for filename, suffix in [('pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json')]:
    data = (folder / filename).read_bytes()
    target = C / (old_label + suffix)
    if target.exists():
        assert target.read_bytes() == data
    else:
        target.write_bytes(data)
receipt = json.loads((C / (old_label + '.json')).read_text(encoding='utf-8'))
result = json.loads((C / (old_label + '.RESULT.json')).read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
assert result['steps']['pytest-A']['report']['outcomes'] == {'error': 1, 'failed': 1}
raw = (C / (old_label + '.raw.log')).read_text(encoding='utf-8')
line = next(line for line in raw.splitlines() if line.startswith('E ') and 'paired_quality=' in line)
decoder = json.JSONDecoder()
quality, _end = decoder.raw_decode(line.split('paired_quality=', 1)[1])
trace, _end = decoder.raw_decode(line.split('original_http_trace=', 1)[1])
actual = {'grade': 'ACTUAL_X86_FIRST_NEW_PATH_BLOCKED_PRE_P4_NOT_NATIVE_ACCEPTANCE',
          'head': receipt['before']['head'], 'label': old_label, 'source_held': True,
          'seconds': result['steps']['pytest-A']['seconds'], 'outcomes': result['steps']['pytest-A']['report']['outcomes'],
          'before_primary_economic_code': True, 'paired_quality': quality,
          'original_trace_costs': trace['cost_count_total_max_ns'], 'trace_overflow': trace['overflow'],
          'limits': 'Inclusive diagnostic timings/observer overhead not separately qualified. Do not add nested costs or infer sole cause. BREADTH61 fresh; book/history/latency fail. No PRIMARY accepted/scalar or native-axis progress.'}
out = (Q / 'native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/ROOT_ACTUAL_FIRST_DIAGNOSTIC_RESULT.json').resolve()
assert out.is_relative_to(R.resolve())
Path('\\\\?\\' + str(out)).write_text(json.dumps(actual, indent=2) + '\n', encoding='utf-8')
frozen = json.loads((P / 'ROOT_H3_SOURCE_FROZEN.json').read_text(encoding='utf-8'))
head = frozen['head']
assert head == '5567bb1274cf55ed434bd1b06a8a67f0718917ea'
F = R / '.claude/worktrees/run-funding-provenance-5567-x86'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
paths = ['tests/unit/transport/test_paper_funding_provenance.py', 'tests/unit/service/test_paper_funding.py', 'tests/hardening/h3/test_write_paths.py']
for path in paths:
    ast.parse((F/path).read_text(encoding='utf-8'))
for path in ['src/trader/adapters/base/transport/httpx2_transport.py', 'src/trader/sys/service/paper_funding.py']:
    assert hashlib.sha256((F/path).read_bytes()).hexdigest() == frozen[path]['sha256']
assert hashlib.sha256((F/paths[0]).read_bytes()).hexdigest() == frozen['test_sha256']
label = 'DIAG-H3-FUNDING-5567-X86-A'
args = ['pytest', '--leg', 'A', '--label', label, '--', *paths]
for leg in ['A', 'B']:
    r = json.loads((C / f'PRE-si9-8e96-{leg}.json').read_text(encoding='utf-8'))
    assert r['exit'] == 0 and r['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert r['before']['head'] == '8e96edfe40701ad4d4504073d46d5d563a830023'
    assert r['scope']['delta'] and len(r['scope']['required']) == 10
review_path = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/RECON_SI9_8E96_COFACTOR_REVIEW.json'
assert hashlib.sha256(review_path.read_bytes()).hexdigest() == 'f044600a58f775c42f06481336916c85886ae6c4c4534a5d8ec506b495fb96e7'
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE: FULL19:10/19:35/19:20 SI9 cofactor messages READ. Actual current8e96 A/B receipts held/exit0/full10affected delta againstdfdd verified; reported2177PASS+approvedSI5router-onlyskip1 each remains bounded, originalfull60 reused. Independent same-source review f044600a CLOSED0_SOURCE_ONLY recomputed29functions/53assertions/5fforacle, olddrop/absence/retire/native22functions plus23pins/bothprograms/24retirehostnodes preserved. Root owns fresh7artifact packet and actualinstalled retry from OWNfrozen8e96 after originalproducer/source qualification; no directproduction/RouteB acceptance. Actual /data750uid1000/groups0 evidence retained; capped words/mount/kernel predictions must be measured, not tuned. No after-failure uncapped acceptance invented; failure remains failed/retained. Originald856INFRA/actual8768retirement evidence unchanged.\n'
entry += f'\nANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {old_label} REDcall+teardown/CLEAN52.8s, noP4/PRIMARY code reached. BREADTH61fresh, actualbookBUFFERING93/0loaded/3timeouts and missinghistory; globalNO_TRADE lag3581ms/loopP994887ms. Existingcosttrace typedcopy32387calls15.248s vsriskpublish32320/17.120s nested/quality21/1.626s, overflow+overheadUNQUALIFIED; no solecause/double-add or quality-onlyremedy assumed. Canonicalraw+RESULT+perleafsaved/nativeaxisunchanged. Root H3source5567 nowcommitted/pushed; all24oldtransportfuncs and12otherfundingfuncs/factory/H3/oldtests exact; static3GREEN/new16unrun/formalledger+rule samefix. STARTONLY {label} OWN clean detached {str(F).replace(chr(92), "/")} exact5567 WHOLEnew16+existingfundingfile+wholeoriginalH3module, NO-x; OFFICIAL --diagnostic/currentinheritedPG82guarddebt notupgraded, no fullqualification/phaseREADY. Before anyqualitycopy optimization, measuredhotkind/realpeerload analysis delegatedRecon. E11NEWstartup+3EOFroles andUIDMARKETSource+twoVenuecofactors+EOFclockmetadata remainactive/disjoint, noStore/Risk/schema/math changes. Full5/6open.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
lines = s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P5 PAPER owned native funding facts |'):
        lines[i] = '| P5 PAPER owned native funding facts | Root01a187fc / Recon NEWtest / PR162 finaltrain dependency | Source5567 committed/pushed/static3GREEN; actual new16+wholefunding+originalH3 diagnostic RUNNING from ownfrozen5567. Original1329PASS1RED retained; no H3 waiver/wholequalification/phase acceptance. |'
    elif line.startswith('| P5 native PAPER SYSTEM setting producer |'):
        lines[i] = '| P5 native PAPER SYSTEM setting producer | E11 coherentunion/startup / UID scalar+MARKET / Root actual queue | Corrected5b officialdefaultPG175STATIC GREEN, FIRSTnewx86 actualRED/CLEAN52.8s PRE-P4 history/book/latency, BREADTH61fresh; no PRIMARY code reached. Raw+RESULT saved. UIDMARKET+startuprealfactory underway; first acceptedorder/durable/restart/recovery still OPEN. |'
s = '\n'.join(lines)+'\n'
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for cmd in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record real PRIMARY pre-P4 failure and run transport boundary controls'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *cmd], cwd=R, check=True)
raise SystemExit(subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(F), label, '--diagnostic', *args], cwd=R).returncode)
