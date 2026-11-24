"""Make an already published bounded release visible on the pinned owner's carrier."""
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
head='10c663588a10c8424535e22e306e227dd985e49e'
assert subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()==head
assert not subprocess.check_output(['git','-C',str(R),'status','--porcelain'])
row=('- **P6-R234-R5-SOURCE-RELEASE-ALREADY-EFFECTIVE-20261125 / TO P7:** Exact UNION29 exclusive SOURCE custody is already RELEASED on published maincf9f9ccc4c57249c04e3877320da0c5f6a920e7d (release commit9f46986f); read that fresh main HANDOFF, not stale8c5 or the older10c snapshot. '
     'Root independently verified all29 current before pins and both sequential patches against clean10c: proofb89bbcb795654356363090a634b0ddb3a242e22b65b90c524658c2bfbc336f18, parentf9cb41cf, manifests97f6461e/8807096d, exact ZIP75+17CRC. '
     'Root has NO active writer on those29 and defers them until P7 RETURN. Start the claimed new isolated branch from pinned10c now; own claim/commit/push/normal sync precede actual hunks, actual static28Python+TOML and exact clean source delivery then SAME review. '
     'This doc-only successor repeats the existing decision for branch-view visibility, grants no runtime/SSH/native/signin/paid/credential/RouterOS/TTL or phase acceptance, and requires no new user/owner ACK. R6 property file and all eleven P5-protected projection/HYG/keys paths are excluded/disjoint. All real guards/default180/TTL/partial-FD/Source17/Kernel/IMAGE boundaries and outside29 bytes must remain held.\n\n')
p=R/'docs/HANDOFF.md'
before=p.read_bytes()
assert b'P6-R234-R5-SOURCE-RELEASE-ALREADY-EFFECTIVE-20261125' not in before
p.write_bytes(row.encode()+before)
print('Repeated existing bounded release on current owner carrier; no product bytes changed')
