from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
p=HERE/'next-risk-projection-owner-dispatch-diagnostic-v1/exclusive-command-plan.json';raw=p.read_bytes()
assert sha(raw)=='f1a0257169f5c44ec4a5e0b7c0397257c3a554781ce45ce9cf6ffceb298e795d'
plan=json.loads(raw)
for name in ('root_adoption','application','freeze','helper','source_review','peer_review'):
 row=plan[name];assert sha((ROOT/row['path']).read_bytes())==row['sha256']
f=json.loads((ROOT/plan['freeze']['path']).read_bytes())
for name,pin in f['files'].items():assert sha((ROOT/name).read_bytes())==pin['sha256'],name
out=HERE/'next-risk-projection-owner-dispatch-diagnostic-v1'
for n in ('diagnostic.outer.stdout','diagnostic.outer.stderr','diagnostic.execution-receipt.json'):assert not (out/n).exists()
assert not (ROOT/'.cache/linux-gate'/plan['exclusive_label']).exists()
done=subprocess.run(plan['command'],cwd=ROOT,capture_output=True)
(out/'diagnostic.outer.stdout').write_bytes(done.stdout)
(out/'diagnostic.outer.stderr').write_bytes(done.stderr)
for name,pin in f['files'].items():assert sha((ROOT/name).read_bytes())==pin['sha256'],name
r={'schema':'next-risk-fresh-diagnostic-execution-v1','plan_sha256':sha(raw),'exit_code':done.returncode,'freeze_sha256':plan['freeze']['sha256'],'all945BeforeAfterExact':True,'stdout_sha256':sha(done.stdout),'stderr_sha256':sha(done.stderr)}
(out/'diagnostic.execution-receipt.json').write_text(json.dumps(r,indent=2)+chr(10),encoding='utf8')
print(json.dumps(r));print(done.stdout.decode(errors="replace"));print(done.stderr.decode(errors="replace"),file=sys.stderr)
sys.exit(done.returncode)
