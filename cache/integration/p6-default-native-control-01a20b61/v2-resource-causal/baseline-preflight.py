import argparse,json,subprocess,hashlib
from pathlib import Path
a=argparse.ArgumentParser();a.add_argument("--repo",type=Path,required=True);a.add_argument("--head",required=True);o=a.parse_args()
def g(*v):return subprocess.run(["git",*v],cwd=o.repo,check=True,stdout=subprocess.PIPE).stdout
assert g("rev-parse","HEAD").decode().strip()==o.head
s=json.loads(Path(__file__).with_name("static").joinpath("BASELINE-STATIC.json").read_text(encoding="utf-8"));assert s["all_green"]
for n,pin in s["inputs"].items():assert hashlib.sha256((o.repo/n).read_bytes()).hexdigest()==pin
assert b"c7f2a8ae0ee99834d0f243aa17d8f794893af3070736fb8123f856e92b71dd8b" in (o.repo/"scripts/linux_trade_portal_control.py").read_bytes()
t="tests/unit/service/test_trade_portal_native_controls.py";assert g("show","7a7cf63af09fe13a52a1790fda259612ccc02dd8:"+t)==(o.repo/t).read_bytes().replace(b"\r\n",b"\n")
allowed=set(s["inputs"])|{"docs/HANDOFF.md","docs/spec/mistakes-ledger.md"}
changed=set(g("diff","--name-only").decode().splitlines());assert changed<=allowed
untracked=set(g("ls-files","--others","--exclude-standard").decode().splitlines());assert untracked<=set(s["inputs"])
