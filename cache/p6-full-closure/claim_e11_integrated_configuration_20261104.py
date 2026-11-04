from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
raw = path.read_bytes()
lines = raw.decode('utf-8').splitlines()
remaining = next(i for i, line in enumerate(lines) if line.startswith('- **P5 E11 remaining configuration controls CLAIM'))
report = next(i for i, line in enumerate(lines) if line.startswith('- **P5 E11 report-wait key CURRENT'))
lines[remaining] = '- **P5 E11 execution configuration integration CLAIM (ROOT01a187fc / win-naji):** One coherent reviewable goal: register the original effective P5a370 E11 execution controls including report-wait8000 and all remaining10 documented controls, typed defaults/bounds/namespace authority/settle consistency plus generated defaults/evidence; no runtime-consumer or phase acceptance claim. Reuse existing44a/eaf/d879 report source and author packet709ba37b (leases e0dd/97c9/7f322) on SAME report-key branch; 55+267 source/test/doc lines before final generated export/HANDOFF, final ALLtracked CORE400 measured or HELD. Root leases9 exact candidate paths plus generated defaults and current coordination; original key predicates/assertions/fixtures preserved. Native key first559P1F each (table), failedtable ARM1PASS86c99 +x86 failedtable/export2PASS292aa18b, generatedexportARM1PASS7132c500; no fresh560 claim. New45/changed fixture/affected config/property domains/architecture/SAME review/current whole gate/merge OPEN. Existing E7/C03 HTTP write5000 migration remains separate debt.'
lines[report] = ''
for i, line in enumerate(lines):
    if line.startswith('| P5 E11 remaining configuration controls |'):
        lines[i] = '| P5 E11 execution configuration integration | ROOT01a187fc / win-naji | CLAIM before adoption: original E11 report-wait+remaining10 controls form one configuration goal; actual final all-file CORE400 required. Prior key focused evidence retained; new45+affected config/architecture/SAME review/gates next. |'
    elif line.startswith('| P5 E11 report wait key promotion |'):
        lines[i] = ''
    elif line.startswith('| P6 actual Brain + Core safety owner integration |'):
        lines[i] = '| P6 actual Brain + Core safety owner integration | ROOT01a187fc / win-naji | Actual union e3; original2 overlay fixture failures retained, test-DATA-only9b703 repaired; changed2 PASS each x86c9c85615/ARM3ee6e937 (2261 official projection), prior listener2 precisely retained; final gates/P0 OPEN. |'
    elif line.startswith('- **P6 actual connection-worker parent-death guard kernel checks CLAIM'):
        lines[i] = '- **P6 connection-worker parent-death primitive checks CURRENT (ROOT01a187fc / win-naji):** Adopted test308/helpercd242 unchanged/source269070b70/2263ZIP35b67. First x864 PASS0ddc3421; official ARM4 FAIL889f8a54 at finally reading /proc/self/task/<getpid>/children ENOENT. This may mask earlier body errors; no inference that ARM product assertions passed and no kernel-config claim. Original markers/raw waits/pidfd/FD/original cases retained. NEXT test-only strict native post-reap ECHILD oracle, preserving known positive-PID cleanup and detecting unknown current children; pre-report unregistered-orphan cleanup debt stays explicit, no empty-success fallback. Current review/native repair/full Root birth/UID-drop/IMAGE/P0 remain OPEN.'
    elif line.startswith('- **Generated cache cleanup CURRENT'):
        lines[i] += ' Cleanup expansion now stopped to prioritize5/6: v3 failed-hardlink+new long-path2 PASS, prior16 bridge recorded; actual broader plan STOPPED on unsupported historical non-object manifest metadata, no complete inventory/plan or duplicate-source deletion. Do not treat unsupported metadata as empty or change more cleanup code now.'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i] = '- ROOT current2026-11-04: Main priority full5/6 closure. Admin/safety106 each and EJ full46686 each retained. Generic retained-job8 PASS each/PR92DRAFT source1a8/actual311diff/current full gate52466 running; kernel/live whole gates continue. E11 config integrated claim now reuses actual report key/export fixes and adopts remaining10 documented controls next. P6 shared owner fixture2 now PASS each; parent primitive x864PASS/ARM4FAIL on finally proc-child census (body unqualified), precise repair next. FinancialV3 remains11PASS1FAIL each; delegated diagnostic packet ready/native pending. Cleanup verified8549 old local files2356354921B and6244 remote paths98632724B; broader unsupported metadata STOP/nodeletions, cleanup expansion stopped. No full phase accepted.'
header = next(i for i, line in enumerate(lines) if line == '| Task | Machine | State |')
if not any(line.startswith('| Generated cache cleanup |') for line in lines):
    lines.insert(header + 2, '| Generated cache cleanup | ROOT01a187fc / win-naji | Bounded verified8549 old local files/2356354921B and6244 remote paths/98632724B removed. Expansion stopped for5/6; broader unsupported metadata remains UNCLASSIFIED, source/evidence retained. |')
assert path.read_bytes() == raw
path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: prioritize phase 5 and 6 integration and claim E11 config closure'], cwd=root, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=root, check=True)
