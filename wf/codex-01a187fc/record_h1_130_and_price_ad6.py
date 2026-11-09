from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
label = 'ROOT-H1H5-STATUS-130-ARM'
rp = R / f'.cache/integration/receipts/{label}.json'
receipt = json.loads(rp.read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = Path(receipt['worktree']) / f'.cache/linux-gate/{label}/run-0001/router-pytest-A.log'
data = raw.read_bytes()
(R / f'.cache/integration/receipts/{label}.router.log').write_bytes(data)
report = next(json.loads(x.split(' ', 1)[1]) for x in data.decode('utf-8').splitlines() if x.startswith('LINUX-GATE-RESULT '))
actual = report['steps']['pytest-A']['report']
assert report['complete'] and actual['outcomes'] == {'passed': 3, 'failed': 1}
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1/systemclock-native-commit-replay-v1/status-doc-supplier-v1'
assert Q.is_dir() and Q.resolve().is_relative_to(R.resolve())
long_q = Path('\\\\?\\' + str(Q))
(long_q / 'ROOT_ACTUAL_130_REMAINDER_RESULT.json').write_text(json.dumps({
    'head': receipt['before']['head'], 'grade': 'ACTUAL_NATIVE_RED_1_PASS3_CLEAN_SOURCE',
    'raw_sha256': hashlib.sha256(data).hexdigest(), 'report': actual,
    'next': 'Recon owns test-only15 host-clock diagnostic calls; unchanged architecture rule. H1-H5 still unrun; 904 prior+3 current passes retained.',
}, indent=2)+'\n', encoding='utf-8')
lesson = '- Before asserting an age/future refusal in a real PaperMarket lifecycle, establish every earlier exact listing/book prerequisite through the genuine external REST/WS producers. Keep snapshot/depth/ticker counters coherent per connection; a missing-book refusal does not prove the intended age rule. Preserve the original freshness limit, raw price lineage, and negative oracle.\n'
agents = R / 'AGENTS.md'
b = agents.read_bytes(); s = b.decode('utf-8')
if lesson not in s:
    marker = '## 5. Before you stop (or when a usage limit is near)'
    assert marker in s and agents.read_bytes() == b
    agents.write_bytes(s.replace(marker, lesson+'\n'+marker, 1).encode('utf-8'))

p = R / 'docs/HANDOFF.md'
b = p.read_bytes(); s = b.decode('utf-8')
old = next(line for line in s.splitlines() if 'STARTONLY ROOT-H1H5-STATUS-130-ARM' in line)
utc = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {utc} TO CLAUDE/ROOT/RECON/E11/UID: ROOT-H1H5-STATUS-130-ARM actualRED1+3PASS/CLEAN, canonicalraw/ROOT_ACTUAL_130_REMAINDER_RESULT saved. STATUSfailed2 nowPASS; tripwireflags15diagnostic time.perf_counter_ns calls in3tests, originalruleheld. Recon owns precise15calls to SAMEoriginalactualClock withoracles/budgets/productunchanged; 130freezeRELEASED, H1-H5stillUNRUN, prior904+current3 retained/no repeat. Price167 new Sourcead6489d4eca8b4791796905440287eae01695362 CLEANfrozen/pushed: paired100levelREST/depth/sameconnectionticker externalDATA+genuinebookwait, product3b/allold93asserts/4sage/history/priceProtect exact, static1+HOSTDATA+actualstdlib3 GREEN; currentPG running, failedONE thensevenuncollected/socketcleanup/defaultOPEN. SI9b347 native11eachGREEN sourcefreezecompleted, actualrouteA designALL15Qs ACK/sourceimplementationClaude withpipe-capacityfix; Rootinit routeB actualimage/mountOPEN. SYSTEME11+UID genuine/recovery sourcepreflightfixes continue; no finalREADY/whole5/6/deployacceptance.'
s = s.replace(old, entry, 1)
rows = s.splitlines(keepends=True)
for i, row in enumerate(rows):
    if row.startswith('| P5 native raw1m contract-price publication |'):
        cells = row.split('|'); assert len(cells) == 5
        cells[3] = ' SAME167 ad6489d4e pairedbook externalDATA fixture/source-only static1/HOST DATA+stdlib3 GREEN, currentPG running. Product3b/all93oldasserts/4sage held. Previous0fc RED missingbook/transport UNKNOWN retained; failedONE then7uncollected/default/finaltrain/full5/6/deploy OPEN. '
        rows[i] = '|'.join(cells)
    if row.startswith('| P5 E13/E17 native reconciliation runtime |'):
        cells = row.split('|'); assert len(cells) == 5
        cells[3] = ' Scoped decode9+Protection19 boundednativeGREEN retained; STATUS130 repair2PASSED but nextCLK1tripwireRED15diagnosticcalls/3tests, Reconfixowns. H1-H5stillUNRUN; old904+new3 retained. Actualonekey6full decode, threepostcommitworkerfallbacks measured; nextsyncFinancialHead.prepare scope proposal afterclockfix. N1/default/full5/6/finaltrain/deploy OPEN. '
        rows[i] = '|'.join(cells)
assert p.read_bytes() == b
p.write_bytes(''.join(rows).encode('utf-8'))
subprocess.run(['git', 'add', 'AGENTS.md', 'docs/HANDOFF.md'], cwd=R, check=True)
subprocess.run(['git', 'commit', '-m', 'Record remaining clock tripwire failure and coherent price fixture source'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
