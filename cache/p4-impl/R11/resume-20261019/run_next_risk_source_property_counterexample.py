from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
p=HERE/'next-risk-projection-source-property-counterexample-v1/exclusive-command-plan.json';raw=p.read_bytes()
assert sha(raw)=='f1a0a20a534003ffc7b501d0ad44492696d667fe926cdbaeac87cf54a9c97877'
plan=json.loads(raw)
for name in ('freeze','helper','source_review'):
 row=plan[name];assert sha((ROOT/row['path']).read_bytes())==row['sha256']
assert sha((HERE/'next-risk-projection-source-property-counterexample-v1/publication-source-review.json').read_bytes())=='e1794fecc354f147ae5c993215906e7a3352d6f83f04a16346b76e36fd150492'
f=json.loads((ROOT/plan['freeze']['path']).read_bytes())
for name,pin in f['files'].items():assert sha((ROOT/name).read_bytes())==pin['sha256'],name
out=HERE/'next-risk-projection-source-property-counterexample-v1'
for n in ('counterexample.outer.stdout','counterexample.outer.stderr','counterexample.execution-receipt.json'):assert not (out/n).exists()
assert not (ROOT/'.cache/linux-gate'/plan['exclusive_label']).exists()
done=subprocess.run(plan['command'],cwd=ROOT,capture_output=True)
with (out/'counterexample.outer.stdout').open('xb') as stream:stream.write(done.stdout)
with (out/'counterexample.outer.stderr').open('xb') as stream:stream.write(done.stderr)
for name,pin in f['files'].items():assert sha((ROOT/name).read_bytes())==pin['sha256'],name
r={'schema':'next-risk-source-property-counterexample-execution-v1','plan_sha256':sha(raw),'exit_code':done.returncode,'freeze_sha256':plan['freeze']['sha256'],'all945BeforeAfterExact':True,'stdout_sha256':sha(done.stdout),'stderr_sha256':sha(done.stderr),'noAutomaticRetry':True}
with (out/'counterexample.execution-receipt.json').open('x',encoding='utf8') as stream:stream.write(json.dumps(r,indent=2)+chr(10))
print(json.dumps(r));print(done.stdout.decode(errors="replace"));print(done.stderr.decode(errors="replace"),file=sys.stderr)
sys.exit(done.returncode)
