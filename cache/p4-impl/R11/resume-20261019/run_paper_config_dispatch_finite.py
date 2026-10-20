"""Run one already-reviewed finite pytest command; preserve every raw byte."""
import argparse, hashlib, json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('config')
parser.add_argument('leg',choices=('windows','linux'))
args=parser.parse_args()
config_path=Path(args.config).resolve(strict=True)
assert config_path.is_relative_to(HERE)
config_raw=config_path.read_bytes();config=json.loads(config_raw)
assert sha(Path(__file__).read_bytes())==config['launcher_sha256']
for name,digest in config['helper_pins'].items():
 assert sha((HERE/name).read_bytes())==digest,name
canonical_raw=(HERE/config['canonical_file']).read_bytes()
assert sha(canonical_raw)==config['canonical_sha256']
expected=json.loads(canonical_raw);assert len(expected)==945
def inventory():
 result={}
 for name in sorted(expected):
  path=ROOT/name
  assert path.is_file() and not path.is_symlink() and not path.is_junction(),name
  assert path.resolve(strict=True)==path.absolute(),name
  result[name]=sha(path.read_bytes())
 assert result==expected,'canonical945 changed'
 return result
before=inventory()
entry=config['legs'][args.leg]
if args.leg=='windows':
 for relative in ('temp','pycache'):
  path=(ROOT/entry[relative]).resolve()
  assert path.is_relative_to(ROOT/'.cache') and not path.exists(),str(path)
stdout=HERE/entry['stdout'];stderr=HERE/entry['stderr'];result=HERE/entry['result']
assert not any(path.exists() for path in (stdout,stderr,result))
print('START '+args.leg+' '+datetime.now(timezone.utc).isoformat(),flush=True)
try:
 done=subprocess.run(entry['command'],cwd=ROOT,capture_output=True,timeout=1200,check=False)
 out,err,code=done.stdout,done.stderr,done.returncode
except subprocess.TimeoutExpired as exc:
 out,err,code=exc.stdout or b'',exc.stderr or b'',124
stdout.write_bytes(out);stderr.write_bytes(err)
after=inventory()
receipt={'schema':'same-r11-paper-config-dispatch-repair-finite-launch-result-v1','leg':args.leg,'command':entry['command'],'exit':code,'all945BeforeAfterExact':before==after,'canonical_sha256':sha(canonical_raw),'config_sha256':sha(config_raw),'stdout':{'path':str(stdout),'sha256':sha(out),'bytes':len(out)},'stderr':{'path':str(stderr),'sha256':sha(err),'bytes':len(err)}}
with result.open('x',encoding='utf8') as stream:json.dump(receipt,stream,indent=2);stream.write('\n')
for line in out.decode('utf8',errors='replace').splitlines():
 if len(line)<2000 and not line.startswith('PAPER-CONFIG-PROOF '):print(line)
if err:print(err.decode('utf8',errors='replace')[-4000:],file=sys.stderr)
print(json.dumps(receipt),flush=True)
raise SystemExit(code)
