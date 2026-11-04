from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
before = path.read_bytes()
text = before.decode('utf-8')
entry = '- **P5 E17 actual safety/Admin service binding CLAIM (ROOT01a187fc / p6_helper_runtime / win-naji):** Cache-only existingapp.py/admin_composition.py/server.py plus meaningful newtest_safety_admin_binding.py and only concrete currentfactory testsetup companion ifrequired. BindactualSafetyRuntime34e openexistingfixedE5path afterSAMEStoreopens; actualAuthorityState into existingreadprojection, no effectport fabrication. PreserveAdminServerFactory/CoreServer actualtypes/defaultstandalone path. Serverquiescesclients before ownedRAM/fallback/EJ closes; failedconstruct/start/cancel closesownedresources/leavesborrowedStore to appstack. P5a370E5/E16/E17/AM3/AM5/QSI3A3 unchanged; fullEngine/controlDesk/init/rotation/P0/SI9/gates/review/phaseOPEN. NEXTimmutablecodepacket; RootallGit/native/review/finalCORE400.\n\n'
anchor = '## Now (current entries only; 2026-11-04)\n\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + entry)
row = '| P5 E17 actual safety Admin service binding | ROOT01a187fc / p6_helper_runtime / win-naji | Cache-only app/admin_composition/server +newnative integrationtests; actualsameStore/Safety/Authority and quiescentclose; readonlyintent/no fabricatedeffects; immutableREADY next. |\n'
anchor_row = '| P5 E17 actual control owner composition |'
assert text.count(anchor_row) == 1
text = text.replace(anchor_row, row + anchor_row)
assert path.read_bytes() == before
path.write_bytes(text.encode('utf-8'))
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: claim actual safety owner binding into admin service'], cwd=root, check=True)
