from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
out = root / '.cache/p6-full-closure/p5-native-kernel-boot-20261104/procfs-custody-repair'
proof = json.loads((out / 'ROOT-PROCFS-CUSTODY-REPAIR.json').read_text(encoding='utf-8'))
assert proof['all_green'] and proof['old16_case_function_AST_all_held']
for base in (root, work):
    handoff = base / 'docs/HANDOFF.md'
    old = handoff.read_bytes()
    lines = old.decode('utf-8').splitlines()
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E5 fixed native kernel boot producer CURRENT'):
            lines[index] = '- **P5 E5 fixed native kernel boot producer CURRENT REMEDY (ROOT01a187fc / win-naji):** Originalcec x86416PASSebc1/ARM9P9FAIL010038 held. Actualmetadata c77ARM1FAILfcb6 shows ALLfourprocparents uid65534/mode0555; fixedUID0 assumption incorrectfornativecontainer. New280source+tests/static3GREEN requires actualfstatfsPROC_MAGIC on everyheldparent+leaf, same nativekernel-proc owner/nonwriteable/stamps/mode/nlink/UUID allheld; no arbitrary65534allowlist/Rootauthclaim. Allold16casefunctionASTheld; onlywrongUID0diagnostic oracle replacedbyactualprocfsFDcustody, originalfailure/Git/beforebytes preserved. NEXTcurrent19+affectedreal-tree architecture nativeboth/SAMEreview/fullgates/finalCORE400/Safetycaller; no oldPASStransfer.'
        elif line.startswith('| P5 E5 native kernel boot producer |'):
            lines[index] = '| P5 E5 native kernel boot producer | ROOT01a187fc / win-naji; codex/p5-native-kernel-boot | Originalx86416PASS/ARM9P9F+metadata1F retained. ActualparentsUID65534/0555; nativeprocfs-FD remedy280/static3GREEN/new19+affectedtreeNEXT; noUIDallowlist/Rootapproval/phaseclaim. |'
    assert handoff.read_bytes() == old
    handoff.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    names = ['docs/HANDOFF.md'] + (['src/trader/sys/service/kernel_boot.py', 'tests/unit/service/test_kernel_boot.py'] if base == work else [])
    subprocess.run(['git', 'add', *names], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'fix(service): qualify actual procfs custody across user namespaces' if base == work else 'docs: record actual mapped kernel custody remedy'], cwd=base, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip()
(out / 'ROOT-COMMITTED.json').write_text(json.dumps({'head': head, 'files': {name: hashlib.sha256((work / name).read_bytes()).hexdigest() for name in ['src/trader/sys/service/kernel_boot.py', 'tests/unit/service/test_kernel_boot.py']}, 'native': 'NEXT', 'ready': False}, indent=2) + '\n', encoding='utf-8')
print(head)
