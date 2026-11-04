from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
old = path.read_bytes()
text = old.decode('utf-8')
entry = '- **P5 E5 existing-only native EJ owner CLAIM (ROOT01a187fc / native_ej_existing / win-naji):** SAMEreview found openexistingSafetypreflight closesFDs thennormalEJmaycreate lostactive/lock/spares. Cache-onlyejournal.py+newmeaningful nativeexistingtests and Safetycaller companion/racewitness under Rootintegration; actualnative no-create-open under sameownerlock, defaultEJcreationunchanged. P5a370E5/E13/E16/E17/AM3/AM5/QSI3A3 inputs unchanged. Preserveordinarybaseline race beforefix; no kernelguardmask/no autoheal/authority/phaseclaims. NEXTimmutablecode+tests, Rootactualbaseline/native/gates/SAMEreview/finalCORE400.\n\n'
anchor = '## Now (current entries only; 2026-11-04)\n\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + entry)
row = '| P5 E5 existing-only native EJ owner | ROOT01a187fc / native_ej_existing / win-naji | Cache-only EJopenexisting mode/native tests+Safetycaller racecompanion; actualpreflight deletion witness beforefix, no autoheal/defaultbehaviorchange. |\n'
anchor_row = '| P5 E17 actual control owner composition |'
assert text.count(anchor_row) == 1
text = text.replace(anchor_row, row + anchor_row)
assert path.read_bytes() == old
path.write_bytes(text.encode('utf-8'))
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: claim existing-only native emergency journal owner'], cwd=root, check=True)
