from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
old = path.read_bytes()
text = old.decode('utf-8')
entry = '- **P5 E17 actual OMS engine-port runtime CLAIM (ROOT01a187fc / p6_helper_runtime / win-naji):** NEWcache-onlyoms_runtime.py+meaningfulnativeintegrationtests; compose existingactualOMS/NativeOmsPublication overSAMEExecutionStoreRuntime+existingDurableRiskPublication. NativeACK/fill/O2/outcome delegates/originalwriter+Clock+registeredwait identity; no secondwriter/SQLoutsideStore/new financialstate/defaultlimits/approval/dispatch/signing/network/effectconsumer. P5a370E11/E17/AM3/AM5/QSI3A3 unchanged. Goal isactual OMS ports for laterExecEngine composition; completeengine/Guard/Recon/venues/Bus/Timers/intake stillOPEN. NEXTimmutablecode+tests<=400orhonestHELD, Rootnative+SAMEreview/gates/phaseOPEN.\n\n'
anchor = '## Now (current entries only; 2026-11-04)\n\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + entry)
row = '| P5 E17 actual OMS engine-port runtime | ROOT01a187fc / p6_helper_runtime / win-naji | NEWcache-onlyoms_runtime.py/tests; realSAMEStore/OMS/financialpub ACK/fill/O2; no fabricated producer/defaults/sender. ImmutableREADY next. |\n'
anchor_row = '| P5 E17 actual control owner composition |'
assert text.count(anchor_row) == 1
text = text.replace(anchor_row, row + anchor_row)
assert path.read_bytes() == old
path.write_bytes(text.encode('utf-8'))
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: claim actual store-bound OMS service ports'], cwd=root, check=True)
