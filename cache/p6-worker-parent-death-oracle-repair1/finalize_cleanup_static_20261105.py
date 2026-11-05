from pathlib import Path
import ast, hashlib, json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
out=root/'.cache/p6-worker-parent-death-oracle-repair1/cleanup-candidate'
name='tests/unit/deploy/test_brain_worker_parent_death.py'
p=out/'candidate'/name
raw=p.read_bytes();(out/'candidate-first-formatted.py').write_bytes(raw)
t=raw.decode('utf-8');old='            assert "worker" not in statuses and len(statuses) == 2';assert t.count(old)==1;t=t.replace(old,'            assert "worker" not in statuses\n            assert len(statuses) == 2');ast.parse(t);p.write_bytes(t.encode('utf-8'))
checker=(out.parent/'check_cleanup_candidate_20261105.py').read_text(encoding='utf-8')
checker=checker.replace("'candidate-preformat.py'","'candidate-before-final-format.py'").replace("'static-first.json'","'static-final.json'")
check=out/'run-static-final.py';check.write_bytes(checker.encode('utf-8'))
subprocess.run(['C:/Python314/python.exe','-I','-X','utf8',str(check)],cwd=root,check=True)
print(json.dumps({'candidate_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'source_lines':len(p.read_text(encoding='utf-8').splitlines()),'original_ruff_composite_assertion_failure_preserved':True}))
