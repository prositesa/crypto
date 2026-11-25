from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
assert subprocess.check_output(['git','status','--porcelain'],cwd=root,text=True)==''
p=root/'docs/HANDOFF.md'
before=p.read_bytes()
entry='''- **P7 ACCOUNT X86 + NATIVE QUALIFIED / OWNED CLEANUP, 2026-11-25:** ORIGINAL QUAL-P7-ACCOUNT-545A8-NATIVE-B-20261125 on clean545a8090/base18f92bba passed fullPG0 + complete selected B12 native test2/aarch64/Python3.14.8:263PASS503.91s, zero other outcomes, literalA[]. Archivec26c84bd/15 CRC+byte members and parentca5957a3 prove source/index identity, official remote removal, fresh owned run/scratchB absence and frozen cleanup. Exact545 differs from x86-qualified23d09 only by docs3; x86263/archive83ca remains source-bound. Before/during/after public load points3.76/3.91/3.28,3.95/3.97/3.45,3.58/4.03/3.71 are recorded without peak or controlled timing credit. Native plan33857ea5/ZIPfe2994ad14 remains frozen. test2 released; P7 native jobs0. R8 old owned source WT250a was removed once by normal nonforce git worktree remove after clean/remote/adoption/archive proofs; dispositionea9ccc8c and parentca5957a3 preserve refs/all canonical evidence. PR204 pushed9acddc8e7d records current result. Shared reader8c7 remains RETURN EXCLUSIVELY P6; property RootP7. Old B19RED4306 remains historical. Current account affected acceptance is complete, while whole composed/native/vendor/account-canary/B12/PAPER→durable result→restart/recovery/prior5+6/finaltrain/release/deploy and about3s remain OPEN. Prepared protected HYG/keys/lifetime overlay still needs its actual owner adoption/release. Normal final sync follows; locks/refusals stay preserved.

'''.encode()
assert b'P7 ACCOUNT X86 + NATIVE QUALIFIED / OWNED CLEANUP' not in before
assert p.read_bytes()==before
p.write_bytes(entry+before)
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
existing=memory.read_bytes()
note='''
The R11 account affected scope also passed original native B12 on dedicated test2 (545a8090,263PASS/archivec26c84bd/parentca5957a3);545 is source-equivalent to qualified23d09 except docs3. Generic router-pytest has its own official target/pack/lock/receipt/cleanup contracts and is distinct from privileged vendor/composed Root controls. Do not treat this independent affected result as whole runtime/phase readiness. Three public before/during/after load points are contemporaneous context, never a peak or controlled timing result. Official removal and fresh absence were verified; oldR8 owned source WT was archived and removed normally with all refs retained. Exact current ownership and remaining obligations stay in HANDOFF.
'''.encode()
assert b'The R11 account affected scope also passed original native B12' not in existing
assert memory.read_bytes()==existing
memory.write_bytes(existing+note)
print('Native result/cleanup recorded; historical bytes preserved')
