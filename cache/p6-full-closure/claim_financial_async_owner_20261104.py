from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'\n- **P5 E17 owned async financial publication CLAIM (ROOT01a187fc / native_ej_existing / win-naji):** Cache-onlyNEWactualfinancialowner+meaningfulnativeintegrationtests over originalNativeOmsPublication/Store. Explore safe retained worker lifetime: callerwait bounded byexistingregisteredexec.report_wait_ms while actualnativepublication lock/transaction/RAMroot completion stayswholeinworker; no timeoutinsidepostcommitseals/no cancel-as-rollback/no duplicate retry. Stopadmission+retainpending task/borrowedStore ownership untilquiescence, explicitpending/error/debt on caller cancellation; no fabricatedexecutionresult/defaultlimit/signing/network. AsyncEngineconsumer/wiring remainslatergoal. ExistingE4/E11/E17/AM3/AM5scope; <=400orhonestHELD. NEXT concretecode+causalrealwriter tests/review/native; safe infeasibility keptasblocker, no wholefinancialdeadline/phaseclaim.\n',1)
anchor='| Task | Machine | State |\n|---|---|---|\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'| P5 E17 async financial publication ownership | ROOT01a187fc / native_ej_existing / win-naji | NEWcache-onlyretainedworker/nativefinancialowner+tests; configuredcallerwait without releasingnative lock before durable+RAM completion; native/review/currentEngineconsumerOPEN. |\n',1)
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim owned async publication without unsafe transaction timeout'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
