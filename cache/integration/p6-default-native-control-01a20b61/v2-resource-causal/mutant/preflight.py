import argparse,subprocess,json,hashlib
from pathlib import Path
a=argparse.ArgumentParser();a.add_argument("--repo",type=Path,required=True);a.add_argument("--head",required=True);o=a.parse_args()
def g(*v):return subprocess.run(["git",*v],cwd=o.repo,check=True,stdout=subprocess.PIPE).stdout
assert g("rev-parse","HEAD").decode().strip()==o.head
n="tests/unit/service/default_ca_native_controls.py";b=g("show","70c3f0e20ac8c2d78c2e03e6d4f7d6adde9acbc4:"+n);c=(o.repo/n).read_bytes();assert c==b.replace(b"kernel._close_spawn_owned([closing])",b"os.close(closing)")
assert set(g("diff","--name-only").decode().splitlines())=={n,"docs/HANDOFF.md","docs/spec/mistakes-ledger.md"}
assert not g("ls-files","--others","--exclude-standard")
