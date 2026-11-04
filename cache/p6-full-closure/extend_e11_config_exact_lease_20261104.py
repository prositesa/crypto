from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
old=path.read_bytes()
lines=old.decode('utf-8').splitlines()
matches=[i for i,line in enumerate(lines) if line.startswith('- **P5 E11 remaining actual configuration controls CLAIM ')]
assert len(matches)==1
lines[matches[0]]='- **P5 E11 remaining configuration controls CLAIM (ROOT01a187fc / native_ej_existing / win-naji):** Cache-onlylease keys.py/deferred.py/newtest_e11_control_keys.py/exactgenerateddeferredtable onRootreportkey eaf. NecessaryeffectiveP5a370E11/section13 obligations extendlease BEFOREedits: registry.py ONEexactexec.manual.symbol_lock H/AI NEVER/human_rows_only namespacebeforeexec.*, matchingONE GLOSSARY2.14row; consistency.py ONEsettle_window_ms<=protect.verify_deadline_ms relation+focusednewtests. Existingtest_properties DATA additions permitINT/BOOLnames+explicitinttupleEXPECTED_TYPES ONLY(no stringarraymisclassification/no oldfunctionchanges). Existingdocumenteddefaults unchanged/entryattemptsEXACT0 perN3/no automaticretry/AIrights. E7/C03writeTimeout5000vsolddeferred10000 outofscope debtOPEN. Allactualtrackedsource/tests/docs/coord<=400orHELD/genuinegoals; Rootnative/SAMEreview/consumer/gatesOPEN.'
assert path.read_bytes()==old
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim exact E11 human-only and timing consistency bindings'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
