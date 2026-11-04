from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'\n- **P5 E11 remaining actual configuration controls CLAIM (ROOT01a187fc / native_ej_existing / win-naji):** Cache-onlydeclaredkeys.py/deferred.py+NEWtest_e11_control_keys.py+exactgenerateddeferred-evidence rows andintegerpropertyDATA lease, basedonactualRootreportkey eafsource. PromoteexistingdocumentedE11 maxrevisions/settle/indeterminate/retrydefaults andregisterdocumentedfault/manualcontrols; verifyeffectiveP5a370E11/E6 constraints beforetypes. Report8000existingregisteredconstant remainsunchanged; no new numericpolicy/default/entryretryenable/AIrights/consumer/readiness inferred. Includegeneratedevidencetable withsamecode, no oldassertcuts. Actualconsumer/Engine/remainingdeadlinebindinglater; exactalltracked<=400orhonestHELD; Rootnative/SAMEreview/gatesneeded.\n',1)
anchor='| Task | Machine | State |\n|---|---|---|\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'| P5 E11 remaining configuration controls | ROOT01a187fc / native_ej_existing / win-naji | Cache-onlyactualSettingskeypromotion/typedH+AI NEVER+generatedevidencetable, onRootreportkeydependency; effectiveplan/defaults/tests/native/review/gatesOPEN. |\n',1)
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim complete remaining E11 configuration controls'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
