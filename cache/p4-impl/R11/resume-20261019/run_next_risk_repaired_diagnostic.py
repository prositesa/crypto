from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
PLANS={'owner':('next-risk-projection-owner-dispatch-regression-v2','b86900b0096f4f458da47a025a0cd0f4e824476bd1f4517c6bbe99ed46dbf684'),'properties':('next-risk-projection-source-property-regression-v1','936da1473e85753054ec25d30c883323a144555fa225344fecad34ca42ed02a5')}
folder,expected=PLANS[sys.argv[1]];raw=(HERE/folder/'exclusive-command-plan.json').read_bytes();assert sha(raw)==expected;plan=json.loads(raw)
for key in ('freeze','helper','source_review'):
 row=plan[key];assert sha((ROOT/row['path']).read_bytes())==row['sha256']
assert sha((HERE/'next-risk-projection-root-adoption-v2.json').read_bytes())==plan['required_root_adoption_sha256']
assert sha((HERE/'next-risk-projection-application-receipt-v3.json').read_bytes())==plan['required_application_sha256']
assert sha((HERE/'next-risk-projection-repaired-diagnostics-publication-review.json').read_bytes())=='66fe1a94854e7d386aaf4ac4e151f56f81c9626afd1a247d8b826d7b794c428f'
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
