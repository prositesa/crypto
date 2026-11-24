import argparse,subprocess,hashlib,json
from pathlib import Path
a=argparse.ArgumentParser();a.add_argument("--repo",type=Path,required=True);a.add_argument("--head",required=True);o=a.parse_args()
def g(*v):return subprocess.run(["git",*v],cwd=o.repo,check=True,stdout=subprocess.PIPE).stdout
assert g("rev-parse","HEAD").decode().strip()==o.head
s="scripts/linux_trade_portal_control.py";base=g("show","878d566aa140ad9a2e779b7eae2ace3d9033fb51:"+s);current=(o.repo/s).read_bytes()
old=b"91c8f3f097f59f7ae5482aff2bd6400bf9cbf920fa1be0bd37fbb8d101360bb4";new=b"c7f2a8ae0ee99834d0f243aa17d8f794893af3070736fb8123f856e92b71dd8b"
assert base.count(old)==1 and current==base.replace(old,new) and current.replace(new,old)==base
helper=g("show","9b8c483bfa2b261c317ab6726a79ff2aaaaeb2be:tests/unit/dash/test_server_inherited_tls.py");assert hashlib.sha256(helper).hexdigest().encode()==new
t="tests/unit/service/test_trade_portal_native_controls.py";assert g("show","878d566aa140ad9a2e779b7eae2ace3d9033fb51:"+t)==(o.repo/t).read_bytes()
report=json.loads(Path(__file__).with_name("PIN-STATIC.json").read_text(encoding="utf-8"));assert report["all_green"] and report["sha256"]==hashlib.sha256(current).hexdigest()
assert set(g("diff","--name-only").decode().splitlines())=={s,"docs/HANDOFF.md","docs/spec/mistakes-ledger.md"}
