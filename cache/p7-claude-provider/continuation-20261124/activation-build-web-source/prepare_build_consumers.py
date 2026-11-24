from pathlib import Path
import subprocess
repo=Path('C:/Users/NSDAA/CRYPTO');p=repo/'.cache/p7-claude-provider/continuation-20261124/activation-build-web-source'
paths=('scripts/container_checks.py','tests/unit/deploy/test_container_checks.py','tests/unit/deploy/test_image_registry_metadata.py','scripts/deploy/build_si9b_no_healthcheck.py','tests/unit/deploy/test_si9b_no_healthcheck.py')
for name in paths:
    raw=subprocess.run(['git','show','4177daafeb8bc5ec4c1b5c1b890641a857508b29:'+name],cwd=repo,capture_output=True,check=True).stdout
    for kind in ('before','candidate'):
        file=p/kind/name;file.parent.mkdir(parents=True,exist_ok=True)
        assert not file.exists() or file.read_bytes()==raw,name
        file.write_bytes(raw)
print('Copied five additional exact-base consumers')