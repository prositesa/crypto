from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
lines=raw.decode('utf-8').splitlines()
matches=[i for i,line in enumerate(lines) if line.startswith('- **P5 E11 remaining configuration controls CLAIM ')]
assert len(matches)==1
lines[matches[0]]+=' Exactfollowupfileleases BEFOREedits: tests/unit/config/test_protection_keys.py ONLYtest_desk_keys_are_built_from_the_settings_snapshot fixtureDATA setsettle4000besideverify4000andmatchingexplicitfrom_settingsargument; ALLassertions/default5000controls retained. config/settings/defaults.export.toml exactactualregistrygeneratedupdate REQUIRED; Rootregeneratesafteradoption(no activeWTimportsbyagent). Reportkeyowngeneratedexportdebt remainsRootseparateupstreamstep; no silentacceptance.'
assert path.read_bytes()==raw
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim exact E11 protection fixture and defaults export updates'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
