from pathlib import Path
import json, subprocess
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); D=R/'.cache/p5-native-fixed-compilers-20261125'; D.mkdir(exist_ok=False)
p=subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-X','utf8',str(R/'.cache/p5-closure-20261123/measure_native_schema_construction_20261125.py')],capture_output=True)
(D/'construction.stdout').write_bytes(p.stdout); (D/'construction.stderr').write_bytes(p.stderr); assert p.returncode==0; v=json.loads(p.stdout); (D/'construction-cost.json').write_text(json.dumps(v,indent=2)+'\n'); print(json.dumps(v))
