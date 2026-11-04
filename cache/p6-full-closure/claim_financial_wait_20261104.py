from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
raw = path.read_bytes()
text = raw.decode('utf-8')
entry = '**P5 E17 native financial writer-wait integration CLAIM (ROOT01a187fc / p6_helper_runtime / win-naji):** OMS packetd395 found actual original unbounded writer waits, not a nativeRED. Cache-only lease src/trader/execution/oms.py, src/trader/store/repos/risk_publication.py, src/trader/sys/service/risk_wiring.py, src/trader/risk/durable_repository.py only if required, plus new focused tests. P5a370 E4/E11/E17/AM3/AM5; journal500 is the existing DbJournal key, not a newly invented global financial deadline. Preserve lock-before-writer ordering, FULL transactions/native original-method seals, late-commit semantics/root consistency; no outerwriter wrapper, cancellation rollback/retry promise or new key. Deliver genuine bounded goals <=400 or SIZE_HELD. NEXT causal blocker tests and explicit validated operational wait propagation; lock wait/total deadline separately honest if unproven.'
anchor = '## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n- ' + entry + '\n', 1)
anchor = '| Task | Machine | State |\n|---|---|---|\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '| P5 E17 native financial writer-wait integration | ROOT01a187fc / p6_helper_runtime / win-naji | Cache-only declared original OMS/financial writer propagation + causal tests; actual original gap, no nativeRED/operational finite-owner claim yet. |\n', 1)
assert path.read_bytes() == raw
path.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git','commit','-m','docs: claim native financial writer wait propagation'], cwd=root, check=True)
subprocess.run(['git','push','origin','main'], cwd=root, check=True)
