from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
target = root / '.cache/p5-kernel-boot-procfs-repair1'
records = []
for name, count in [('P5-KERNEL-PROCFS-REPAIR-X86-result.json', 22), ('P5-KERNEL-PROCFS-REPAIR-ARM-router-result.json', 22), ('P5-KERNEL-PROCFS-AFFECTED-TRIPWIRES-X86-result.json', 8), ('P5-KERNEL-PROCFS-AFFECTED-TRIPWIRES-ARM-router-result.json', 8)]:
    data = json.loads((target / name).read_text(encoding='utf-8'))
    assert data['qualified'] and data['head'] == '9ea6552b756c79256c5227e4500fbdb3eeb30788'
    assert data['summary']['steps']['pytest-B']['report']['outcomes'] == {'passed': count}
    records.append({'path': name, 'count': count, 'raw': data['log_sha256']})
for base in (root, work):
    path = base / 'docs/HANDOFF.md'
    old = path.read_bytes()
    lines = old.decode('utf-8').splitlines()
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E5 fixed native kernel boot producer CURRENT REMEDY'):
            lines[index] = '- **P5 E5 fixed native kernel boot producer CURRENT (ROOT01a187fc / win-naji):** Actual9ea/2035ZIP10b58 new19+real-tree3=22PASSeach x86a0f655/ARMd33b8; actualaffected8globaltripwiresPASSeach x86c8b01c/ARM4aea0e/sourceimage+fullpackcleanupheld (separate22+8, NOTfresh30/fullgate). Source280/nativeprocfsFD/samekernelowner/no UIDallowlist; originalcec416x86/ARM9P9F+metadatafcb6UID65534/0555 preserved. SAMEc963 boundedCLOSED0/no Root-mountauth/lateleafguard-specific coverage claim; Safety34e stilloldreader/ARM8OPEN. NEXTstrictwholegate/finalactualCORE400+source/verifiedmain/Safetycaller; fullphaseOPEN.'
        elif line.startswith('| P5 E5 native kernel boot producer |'):
            lines[index] = '| P5 E5 native kernel boot producer | ROOT01a187fc / win-naji; codex/p5-native-kernel-boot | Current9ea22PASSeach +separate8globalPASSeach/source2035+cleanupheld/SAMEc963 boundedCLOSED0; source280. Fullgate/finalSIZE/main/SafetycallerOPEN; no fresh30 or wholephaseclaim. |'
    assert path.read_bytes() == old
    path.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'docs: record current kernel producer and affected architecture native passes'], cwd=base, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip()
diff = subprocess.check_output(['git', 'diff', '--name-only', '9ea6552b756c79256c5227e4500fbdb3eeb30788', head], cwd=work, text=True).splitlines()
assert diff == ['docs/HANDOFF.md']
out = root / '.cache/p6-full-closure/p5-native-kernel-boot-20261104/procfs-custody-repair/CURRENT-NATIVE-AND-DOC-BRIDGE.json'
out.write_text(json.dumps({'head': head, 'native_source': '9ea6552b756c79256c5227e4500fbdb3eeb30788', 'only_procedural_handoff_changed': diff, 'all_other_tracked_source_and_inputs_identical': True, 'records': records, 'whole_gate': 'NEXT', 'phase_closed': False}, indent=2) + '\n', encoding='utf-8')
print(head)
