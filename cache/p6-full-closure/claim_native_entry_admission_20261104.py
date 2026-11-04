from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'\n- **P5 E17 actual native EntryAdmission bridge CLAIM (ROOT01a187fc / native_ej_existing / win-naji):** NEWcache-onlyentry_admission.py+test_entry_admission.py composeexistingExecEngine EntryAdmission/AdmittedEntry contracts withgenuineRiskEngine.prepare_entry andNativeEntryPublication.commit. PreserveactualPreparedEntry SAMEtask/thread/bookadmission/retirement; nevercallRiskEngine.evaluate(twocommits)/forgeapproval/relaxprivatelease/offloadTX1. Delegateactualatomicdispatch/reservation/audit/outboxpublication, truthfuloriginalresult/refusal/no network/send/LIVEgrant. ThiscomponentdoesNOTsolveexistingblockingTX1/fullfiniteEngineownership; debt explicit. EffectiveP5a370E4/E11/E17/AM3/AM5; actualnativepositive/refused/stale/foreign/lifetimecases <=400alltrackedorHELD; Rootnative/SAMEreview/gates/realFactoryOPEN.\n',1)
anchor='| Task | Machine | State |\n|---|---|---|\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'| P5 E17 actual EntryAdmission bridge | ROOT01a187fc / native_ej_existing / win-naji | NEWcache-onlyactualRiskEngine.prepare_entry→NativeEntryPublication port; no fakeapproval/evaluate-doublecommit/leasebypass; synchronousTX1/wholeEnginefiniteownership debtOPEN. |\n',1)
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim actual native execution admission adapter'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
