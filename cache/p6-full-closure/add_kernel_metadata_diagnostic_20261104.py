from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
path = work / 'tests/unit/service/test_kernel_boot.py'
before = path.read_bytes()
addition = '''\n\ndef test_actual_target_kernel_walk_metadata_diagnostic() -> None:
    paths = ("/proc", "/proc/sys", "/proc/sys/kernel", "/proc/sys/kernel/random")
    observed = [(name, Path(name).stat().st_uid, oct(Path(name).stat().st_mode)) for name in paths]
    assert all(uid == 0 and int(mode, 8) & 0o022 == 0 for _, uid, mode in observed), observed
'''
assert 'test_actual_target_kernel_walk_metadata_diagnostic' not in before.decode('utf-8')
path.write_bytes(before + addition.encode('utf-8'))
for command in [
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-m', 'ruff', 'check', '--no-cache', str(path)],
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-m', 'ruff', 'format', '--no-cache', '--check', str(path)],
]:
    result = subprocess.run(command, cwd=work, capture_output=True, encoding='utf-8', check=False)
    print(result.stdout[-1000:] + result.stderr[-1000:])
    assert result.returncode == 0
for base in (root, work):
    handoff = base / 'docs/HANDOFF.md'
    old = handoff.read_bytes()
    lines = old.decode('utf-8').splitlines()
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E5 fixed native kernel boot producer CURRENT'):
            lines[index] = '- **P5 E5 fixed native kernel boot producer CURRENT (ROOT01a187fc / win-naji):** cec/205source+tests/staticGREEN; x8616+arch400RUNNING59991. ActualARM18=9PASS9FAIL010038/source2035packcleanupheld, allfailedpositive/latefault/readcases refuseparent UID/mode beforeleaf; ninepasses retained. Safety34eARM402P8Fdc9e sameguard; x86410PASS3ee7 held. Whichnativeparent/metadataUNKNOWN; added ONE narrow actualmetadata assertion diagnostic, production/alloldtestsAST unchanged. NEXTofficialsingle diagnostic/fix actualcustody cause, no guardrelax/Root-mount/phaseacceptance.'
        elif line.startswith('| P5 E5 native kernel boot producer |'):
            lines[index] = '| P5 E5 native kernel boot producer | ROOT01a187fc / win-naji; codex/p5-native-kernel-boot | ActualARM9P9F010038 parentUID/mode refusal; x8616+arch400ongoing. ONE actualmetadata diagnostic next; sourceguards/alloldoracles unchanged. FinalSIZE/review/gates/SafetycallerOPEN. |'
    assert handoff.read_bytes() == old
    handoff.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    names = ['docs/HANDOFF.md'] + (['tests/unit/service/test_kernel_boot.py'] if base == work else [])
    subprocess.run(['git', 'add', *names], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'test: expose actual native kernel parent custody mismatch' if base == work else 'docs: preserve native kernel parent refusal and diagnostic scope'], cwd=base, check=True)
print(json.dumps({'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip(), 'production_changed': False, 'original_tests_changed': False}))
