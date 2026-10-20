from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
PLANS={'enum':('next-risk-projection-enum-origin-counterexample-v1','4306b0822da44d88a041a4c8496a31166ded51d4a46a9ac7b4df7152a752bead')}
folder,expected=PLANS[sys.argv[1]];raw=(HERE/folder/'exclusive-command-plan.json').read_bytes();assert sha(raw)==expected;plan=json.loads(raw)
for key in ('freeze','helper','source_review'):
 row=plan[key];assert sha((ROOT/row['path']).read_bytes())==row['sha256']
assert subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','HEAD'],cwd=ROOT).decode().strip()==plan['required_source_head']
f=json.loads((ROOT/plan['freeze']['path']).read_bytes())
for n,p in f['files'].items():assert sha((ROOT/n).read_bytes())==p['sha256'],n
outs=[ROOT/plan[k] for k in ('outer_stdout_new_file','outer_stderr_new_file','execution_receipt_new_file')]
assert all(p.is_relative_to(HERE) and not p.exists() for p in outs)
assert not (ROOT/'.cache/linux-gate'/plan['exclusive_label']).exists()
done=subprocess.run(plan['command'],cwd=ROOT,capture_output=True)
for p,b in zip(outs[:2],(done.stdout,done.stderr),strict=True):
 with p.open('xb') as s:s.write(b)
for n,p in f['files'].items():assert sha((ROOT/n).read_bytes())==p['sha256'],n
r={'schema':'next-risk-repaired-diagnostic-root-execution-v1','kind':sys.argv[1],'exit_code':done.returncode,'plan_sha256':sha(raw),'freeze_sha256':plan['freeze']['sha256'],'all945BeforeAfterExact':True,'stdout_sha256':sha(done.stdout),'stderr_sha256':sha(done.stderr)}
with outs[2].open('x',encoding='utf8') as s:s.write(json.dumps(r,indent=2)+chr(10))
print(json.dumps(r));print(done.stdout.decode(errors="replace"));print(done.stderr.decode(errors="replace"),file=sys.stderr)
sys.exit(done.returncode)
