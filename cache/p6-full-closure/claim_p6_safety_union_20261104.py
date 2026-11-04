from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'\n- **P6 actual Brain/Core safety-owner integration CLAIM (ROOT01a187fc / p6_helper_runtime / win-naji):** Newcache-onlythree-way sourceproposal fromimmutableP6 2cf andP5 current733/2063, exactactualproduction_brain AND productionAdminSafety/sharedStore/Clock/Coreboundedquiescentowner. Lease app.py/server.py onP6integrationcandidate +ONE newfocusedactual-ownerintegrationtest; P5 frozen733continuesuntouched. Preserve entireexistingBrainServer/BrainService/currentinstallation/STATUS/Runner/authorityguards andP5actualCoreowner/error/debt semantics; no role/default/HELLO/provider activation fabrication. Existing effectivebrain/Linux/SI/P5amendments unchanged; no finishedcheckreplay. NEXT concreteintegrationcode/ASTproof/currentinputdiff/native/SAMEreview; finalgenuineSIZE/P0/wholephasesOPEN.\n',1)
anchor='| Task | Machine | State |\n|---|---|---|\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'| P6 actual Brain + Core safety owner integration | ROOT01a187fc / p6_helper_runtime / win-naji | Cache-only current2cf +P5immutable733 app/server integration +newactualowner test; native/currentinputs/SAMEreview/SIZE/gates/P0OPEN. |\n',1)
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim actual Phase6 integration with current safety owner'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
