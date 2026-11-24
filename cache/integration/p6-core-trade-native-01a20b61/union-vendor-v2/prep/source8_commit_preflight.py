import argparse,hashlib,json,pathlib,subprocess
parser=argparse.ArgumentParser();parser.add_argument('--repo',type=pathlib.Path,required=True);parser.add_argument('--head',required=True);args=parser.parse_args();b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2');p=json.loads((b/'SOURCE8-PINS.json').read_text(encoding='utf-8'));git=lambda *a:subprocess.run(['git','-C',str(args.repo),*a],check=True,capture_output=True).stdout
assert git('rev-parse','HEAD').decode().strip()==args.head==p['head_before'];allowed={r['path'] for r in p['source_paths']}|{'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'};dirty=set(git('diff','--name-only','--').decode().splitlines());assert dirty<=allowed,dirty-allowed
for row in p['source_paths']:
 value=(args.repo/row['path']).read_bytes().replace(b'\r\n',b'\n');assert hashlib.sha256(value).hexdigest()==row['after_sha256'],row['path']
value=(args.repo/'scripts/linux_cli_incident_retire.py').read_bytes().replace(b'\r\n',b'\n');assert hashlib.sha256(value).hexdigest()==p['held_incidentcontroller_sha256']
assert not git('diff','--name-only','--','src','deploy');print(json.dumps({'status':'SOURCE8_PREFLIGHT_GREEN_NOT_RUNTIME','expected_head':args.head,'paths':len(p['source_paths']),'incidentcontroller_held':True,'other_source_unchanged':True}))
