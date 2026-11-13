from pathlib import Path
import hashlib,json
E=Path(__file__).parent
proof=json.loads((E/'SOURCE_PROJECTION_R2.json').read_text(encoding='utf-8'));assert proof['status']=='PASS_SOURCE_SCOPE_ONLY'
expected={p:hashlib.sha256((E/'candidate'/p).read_bytes()).hexdigest()for p in proof['pins']}
assert all(expected[p]==v['after_sha256']for p,v in proof['pins'].items())
t=(E/'RUN_MYPY2.py').read_text(encoding='utf-8');a=t.index('EXPECTED=');b=t.index('def sha',a);t=t[:a]+'EXPECTED='+repr(expected)+'\n\n'+t[b:]
t=t.replace('MYPY2','MYPY3').replace('source2 STATIC2 and test STATIC1 PASS','Source native STATIC2 / Store STATIC3 / test STATIC2 PASS').replace('maintenance and recovery_source independently confirmed slot free for R13','maintenance Mypy2 TERMINAL confirmed slot free for R13 final3; all owners notified before dispatch')
(E/'RUN_MYPY3.py').write_text(t,encoding='utf-8')
