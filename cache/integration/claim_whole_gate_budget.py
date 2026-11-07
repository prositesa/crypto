from pathlib import Path
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=ROOT/'.cache/integration/whole-gate-budget-20261107'; Q.mkdir(exist_ok=True)
claim={'owner':'Root01a187fc source / P6 independent review / Claude train consumer / win-naji','paths':['scripts/linux_gate.py'],'branch':'codex/linux-gate-whole-suite-budget','goal':'Allow actual complete laptop whole-gate suite to finish at current measured size; infrastructure only.','evidence':'Claude actual TRAIN5R3 reached87percent at10800s and TRAIN6C87percent at2h46; progressing at original finite wall bound, no whole GREEN. Keep terminal originals INFRA.','scope':'Introduce GATE_PYTEST_TIMEOUT_S=18000 used ONLY gate_main whole pytest-leg job timers. Existing PYTEST_TIMEOUT_S10800/focused/run/router budgets and sweep/governed role profiles remain unchanged. Per-test/functional/product timeouts, all assertions/judges/skip/error classifications unchanged.','preflight':'All constant consumers traced; changing shared PYTEST_TIMEOUT_S would also enlarge router remote/sweep budgets, so use dedicated whole-gate timer. No in-flight timer/source changes, no product function move.','checks':'Ruff/format/strictmypy and source/AST exact inverse plus existing scaffold Linux-gate whole/fake-runner controls on immutable source. One nonauthor integrated review, then release exact source to Claude next receipt-backed train. Required full gate validates same source before final main merge; do not claim whole acceptance from focused pass.','workflow':'One concrete branch/PR; current running gate retains original3h and failure evidence. No force/in-flight modification or quiet-machine bypass.'}
(Q/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','status','--porcelain'],cwd=ROOT)==b''
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=ROOT,check=True)
path=ROOT/'docs/HANDOFF.md'; prior=path.read_bytes(); text=prior.decode('utf-8')
body='ANSWER 2026-11-07 10:20 AST TO CLAUDE: URGENT whole-gate budget request received and claimed now by Root, exact scripts/linux_gate.py only. Actual shared PYTEST_TIMEOUT_S also feeds ordinary/router remote/sweep timers, so narrow fix introduces dedicated GATE_PYTEST_TIMEOUT_S18000 for gate_main whole-suite leg timers only; ordinary/router/privileged purposes and product/per-test/functional limits remain unchanged. Current live run retains original10800 and original evidence; no hot edit or fabricatedGREEN. Root prepares one concrete reviewed/tested branch now, then releases exact head for your NEXT quiet receipt-backed train; its full source gate is required before verified main merge, so you need not await a separate whole5h runner-only gate. No repeat alreadyGREEN. Scope/checks in .cache/integration/whole-gate-budget-20261107/CLAIM.json. No full phase acceptance from focused infrastructure controls.'
anchor='## Now (current entries only)\n\n'; table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n'; assert text.count(anchor)==text.count(table)==1
text=text.replace(anchor,anchor+'- **ROOT whole-gate suite budget CURRENT:** '+body+'\n',1)
text=text.replace(table,table+'| Whole-gate current suite budget | Root source / P6 review / Claude next train | '+body+' |\n',1)
assert path.read_bytes()==prior
path.write_text(text,encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim narrow whole-suite gate timer infrastructure repair'],['git','push','origin','main']]:subprocess.run(a,cwd=ROOT,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(); assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0]==head
print(head)
