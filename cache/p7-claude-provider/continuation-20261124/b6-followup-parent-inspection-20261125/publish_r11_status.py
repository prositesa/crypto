from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
assert subprocess.check_output(['git','status','--porcelain'],cwd=root,text=True)==''
p=root/'docs/HANDOFF.md'
before=p.read_bytes()
entry='''- **P7 CURRENT ACCOUNT QUALIFICATION / SHARED READER RETURN, 2026-11-25:** Root-run ORIGINAL QUAL-P7-ACCOUNT-READER-23D09-B-20261125 on exact23d09bfdf/base18f92bba is GREEN: fullPG0, actual complete B12 x86263PASS151.53s/zero other outcomes, literalA[], archive83ca2b74/12 byte-verified CRC members/parentdb3d9558. Source/index PROVEN_CLEAN_AND_UNCHANGED and ownedfreeze absent. Only expected read-only health reader39bca→8c7 changed;208 otherassertions/normalized wholeAST, property4a4/fixtured721 and HUMAN/solewriter/runtime guards held. Clean pushed docs-only545a809099f421c4051b9385b1c6bdb32b3a41ab explicitly RETURNS tests/unit/brain/test_admin_accounts.py EXCLUSIVELY P6; no P7 writer remains on shared file, property remains RootP7. Actualstatic1/PG1d072742/leafbcb5006b and R11 qualificationjoin7b6bf454 retained; oldB19RED4306/501passes and malformedpatch refusal preserved, never relabelled. PR204 eadee6a8e records current result. Native plan is CACHE-only/read-only preparation on dedicated test2; no native/phase grant. Full native PAPER→durable result→restart/recovery remains unaccepted under P5 owner; current HYG/keys/lifetime overlay, wholetrain/prior5+6/vendor/account/3s/release/deploy remain OPEN. Normal finishsync follows, no lock breaking.

'''.encode()
assert b'P7 CURRENT ACCOUNT QUALIFICATION / SHARED READER RETURN' not in before
assert p.read_bytes()==before
p.write_bytes(entry+before)
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
existing=memory.read_bytes()
note='''

### ACCOUNT-V2-READER-EXPECTATION-20261125
An existing read-only health projection may read BrainAdminRecordV2 through isinstance without constructing, appending or authorizing ACCOUNT_ACTIVATE. Keep reader and writer assertions distinct; add only a proven reader to the expected census, preserving HUMAN/sole-writer/runtime guards. The R11 one-string repair preserved208 other assertions and qualified complete tool-selected B12 with263PASS; old B19 remains RED501PASS/1FAIL. Use actual PREGATE-LEG-A marker and literal affected lists, never a remembered scope from another job. Current exact receipts, ownership and unfinished whole-phase acceptance remain in HANDOFF.
'''.encode()
assert b'ACCOUNT-V2-READER-EXPECTATION-20261125' not in existing
assert memory.read_bytes()==existing
memory.write_bytes(existing+note)
print('P7 status and technical memory appended; historical bytes preserved')
