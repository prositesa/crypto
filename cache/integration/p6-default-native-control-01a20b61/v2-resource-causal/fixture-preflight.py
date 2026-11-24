import argparse,subprocess
from pathlib import Path
a=argparse.ArgumentParser();a.add_argument("--repo",type=Path,required=True);a.add_argument("--head",required=True);o=a.parse_args()
def g(*v):return subprocess.run(["git",*v],cwd=o.repo,check=True,stdout=subprocess.PIPE).stdout
assert g("rev-parse","HEAD").decode().strip()==o.head
assert set(g("diff","--name-only").decode().splitlines())=={"tests/unit/service/test_default_ca_native_controls.py","docs/HANDOFF.md","docs/spec/mistakes-ledger.md"}
assert not g("ls-files","--others","--exclude-standard")
