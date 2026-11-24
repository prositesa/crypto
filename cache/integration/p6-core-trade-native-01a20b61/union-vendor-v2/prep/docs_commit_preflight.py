import argparse,hashlib,json,pathlib,subprocess
p=argparse.ArgumentParser();p.add_argument("--repo",type=pathlib.Path,required=True);p.add_argument("--head",required=True);a=p.parse_args();g=lambda *x:subprocess.run(["git","-C",str(a.repo),*x],check=True,capture_output=True).stdout
assert g("rev-parse","HEAD").decode().strip()==a.head=="dde7b12f63bcd83596d5a313bbd1c0f40c79659b";assert set(g("diff","--name-only").decode().splitlines())=={"docs/HANDOFF.md"}
b=pathlib.Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\p6-core-trade-native-01a20b61\\union-vendor-v2');rows=json.loads((b/"SOURCE8-PINS.json").read_text())["source_paths"]
for row in rows:
 assert hashlib.sha256(g("show",a.head+":"+row["path"])).hexdigest()==row["after_sha256"]
assert not g("diff","--name-only","--","src","deploy","scripts","tests");print("DOCS_ONLY_SOURCE8_HELD_GREEN")
