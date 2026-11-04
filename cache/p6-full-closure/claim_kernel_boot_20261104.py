from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
before = path.read_bytes()
text = before.decode('utf-8')
entry = '- **P5 E5 fixed native kernel boot producer CLAIM (ROOT01a187fc / p6_helper_runtime / win-naji):** Genuine no-caller-UUID kernel-path producer from frozenSafety43bd; NEWkernel_boot.py+meaningful native FD/custody tests only/cache packet. Preserve original fixedpath/flags/UID/mode/stat/UUID checks; no Root/mount authenticity or LIVE/P6 approval claim. Extract producer as reusable independent goal; originalSafety tests/asserts retained under Root. P5a370E5/AM3/AM5/QSI3A3 inputs unchanged. NEXTimmutableREADY; RootSafety binding/native/review/finalCORE400 remainsOPEN.\n\n'
anchor = '## Now (current entries only; 2026-11-04)\n\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + entry)
row = '| P5 E5 native kernel boot producer | ROOT01a187fc / p6_helper_runtime / win-naji | Cache-only NEWkernel_boot.py/tests; fixed actual proc custody/FD/UUID; immutableREADY next. No privileged mount/factory/phase acceptance. |\n'
anchor_row = '| P5 E17 actual control owner composition |'
assert text.count(anchor_row) == 1
text = text.replace(anchor_row, row + anchor_row)
assert path.read_bytes() == before
path.write_bytes(text.encode('utf-8'))
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: claim independent native kernel boot producer'], cwd=root, check=True)
