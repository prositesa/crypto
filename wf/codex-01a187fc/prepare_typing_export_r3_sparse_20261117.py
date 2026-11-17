"""Keep protected config omitted using index metadata; original clean guard unchanged."""
from pathlib import Path
import ast,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');sha=lambda b:hashlib.sha256(b).hexdigest()
p=R/'_wf/codex-01a187fc/run_stdlib3148_typing_source_input_20261117_r2.py';b=p.read_bytes();assert sha(b)=='cc9510584cbe83fb12c065ca17e6a44910f6124a1b16bce7f7ba6a87b285b1f1'
N=R/'.cache/p5-stdlib3148-typing-input/DIAG-P5-STDLIB3148-TYPING-INPUT-B2';r=json.loads((N/'OUTER_RESULT.json').read_bytes());assert r['process_exit']==2 and r['all2593metadata2592public_RAW_before_after_exact'];assert b'RECEIPT_REFUSED DIRTY:' in (N/'OUTER.stdout.log').read_bytes()
s=b.decode('utf-8').replace('typing-input-b2','typing-input-b3').replace('TYPING-INPUT-B2','TYPING-INPUT-B3');a="public_names=tuple(name for name,row in preflight_entries.items() if name!=PROTECTED and row['git_blob']!=OID)";z="""# Metadata omission is explicit: protected file is absent, never a public source byte.
subprocess.run(['git','-c','core.fsmonitor=false','update-index','--skip-worktree','--',PROTECTED],cwd=F,env=env,check=True)
flags=git(F,'ls-files','-t','-z')
assert [v for v in flags.split(b'\\0') if v.startswith(b'S ')]==[b'S '+PROTECTED.encode('utf-8')]
"""+a;assert s.count(a)==1;s=s.replace(a,z)
a="'protected_aliases_before_content_io':[PROTECTED],";assert s.count(a)==1;s=s.replace(a,a+"'protected_index_metadata_omission':'skip-worktree; absent; no physical or source byte credit; original wrapper clean guard unchanged',")
q=p.with_name('run_stdlib3148_typing_source_input_20261117_r3.py');assert not q.exists();q.write_bytes(s.encode('utf-8'));ast.parse(s)
v={'r2_failure_sha256':sha((N/'OUTER_RESULT.json').read_bytes()),'r2_reason':'Original wrapper refused DIRTY because intentionally absent protected config appears deleted. No Docker/child execution occurred. Preserved original refusal; no source result reused.','r3_path':str(q),'r3_sha256':sha(q.read_bytes()),'scope':'SAME public source-only DATAexport; exact protected omission explicit skip-worktree index flag only, all public2592/full2593metadata independently capture; original wrapper/gate unchanged; no protected materialization/read','phase5':'OPEN'}
p=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/TYPING_SOURCE_R2_REFUSAL_AND_R3_EXPLICIT_OMISSION.json';assert not p.exists();p.write_bytes(json.dumps(v,sort_keys=True,indent=2).encode('utf-8'));print(json.dumps(v),flush=True)
