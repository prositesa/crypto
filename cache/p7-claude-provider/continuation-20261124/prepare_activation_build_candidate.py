from pathlib import Path
import subprocess
base='4177daafeb8bc5ec4c1b5c1b890641a857508b29'
repo=Path('C:/Users/NSDAA/CRYPTO')
packet=repo/'.cache/p7-claude-provider/continuation-20261124/activation-build-web-source'
paths=('scripts/deploy/build_sbox_bootstrap.py','scripts/deploy/build_image_context.py','deploy/router/Dockerfile','deploy/router/.dockerignore','tests/unit/deploy/test_safebox_bootstrap_context.py','tests/unit/deploy/test_image_context.py','tests/unit/deploy/test_entrypoint_static.py')
for name in paths:
    raw=subprocess.run(['git','show',base+':'+name],cwd=repo,check=True,capture_output=True).stdout
    for kind in ('before','candidate'):
        p=packet/kind/name
        p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists():
            if p.read_bytes()!=raw: raise SystemExit('existing candidate conflict: '+name)
        else: p.write_bytes(raw)
print('Copied exact base for seven owned paths')