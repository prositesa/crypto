from pathlib import Path
import subprocess
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/activation-build-web-source/candidate/tests/unit/deploy/test_safebox_bootstrap_context.py')
r=subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check','--fix','--stdin-filename','tests/unit/deploy/test_safebox_bootstrap_context.py','-'],input=p.read_bytes(),capture_output=True,cwd='C:/Users/NSDAA/CRYPTO')
assert r.returncode==0,r.stderr
p.write_bytes(r.stdout)
print(r.stderr.decode())