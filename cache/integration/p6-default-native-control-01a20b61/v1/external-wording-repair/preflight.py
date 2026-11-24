import argparse,subprocess,json,hashlib,ast
from pathlib import Path
a=argparse.ArgumentParser();a.add_argument("--repo",type=Path,required=True);a.add_argument("--head",required=True);o=a.parse_args()
def g(*argv):return subprocess.run(["git",*argv],cwd=o.repo,check=True,stdout=subprocess.PIPE).stdout
assert g("rev-parse","HEAD").decode().strip()==o.head
n="tests/unit/service/test_trade_portal_native_controls.py"
base="2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6"
b=g("show",base+":"+n);c=(o.repo/n).read_bytes()
old=b"test_actual_control_peer_cannot_donate_duplicate_or_nonfinite_document";new=b"test_actual_control_peer_cannot_send_duplicate_or_nonfinite_document"
assert b.count(old)==1 and c==b.replace(old,new) and c.replace(new,old)==b
a=ast.parse(b);d=ast.parse(c);next(x for x in d.body if isinstance(x,ast.FunctionDef) and x.name==new.decode()).name=old.decode();assert ast.dump(a,include_attributes=False)==ast.dump(d,include_attributes=False)
script="scripts/linux_trade_portal_control.py";assert g("show",base+":"+script)==(o.repo/script).read_bytes()
p=Path(__file__).with_name("STATIC.json");s=json.loads(p.read_text(encoding="utf-8"));assert s["all_green"] and s["sha256"]==hashlib.sha256(c).hexdigest()
paths=set(g("diff","--name-only").decode().splitlines());assert paths=={n,"docs/HANDOFF.md","docs/spec/mistakes-ledger.md"}
