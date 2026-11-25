from pathlib import Path
import hashlib, json, subprocess, sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'
S=R/'.cache/p5-paper-market-gate-cancel-20261125'
D=A/'paper-market-gate-cancel-20261125/repair-v1'; D.mkdir(exist_ok=False)
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/preserve_source_packet.py'),str(S/'repair-v1/manifest.json'),'7227609b2639ef8181c3042eb6efee4bc4931dc1932cd4edab7218ef964d5235',str(D)],check=True)
D=A/'paper-market-gate-cancel-20261125/repair-v2'
delivery=json.loads((S/'repair-v2/DELIVERY.json').read_text()); rows=[{'path':str(S/'repair-v2/DELIVERY.json'),'sha256':'c063c0b6db81bc1f62de3384f82231ede7ca7d93cb342a0058c4464581fab088'},delivery['review_delta'],*delivery['patches']]
for row in rows:
 p=Path(row['path']); data=p.read_bytes(); assert hashlib.sha256(data).hexdigest()==row['sha256']; target=D/p.relative_to(S/'repair-v2'); assert not target.exists() or target.read_bytes()==data; target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(data)
S=R/'.cache/p5-native-fixed-compilers-20261125'; D=A/'native-fixed-compilers-host-measurement-20261125'; D.mkdir(exist_ok=False)
for name in ['construction-cost.json','construction.stdout','construction.stderr']:
 data=(S/name).read_bytes(); (D/name).write_bytes(data)
(D/'disposition.json').write_text(json.dumps({'scope':'WINDOWS_CONSTRUCTION_MEASUREMENT_ONLY_NOT_NATIVE_OR_QUALIFYING','CPU_granularity_ns':15625000,'actual_native_gain':'UNKNOWN','source_changes':0,'decision':'NO_SPECULATIVE_COMPILER_PATCH_FROM_COARSE_HOST_COST'},indent=2)+'\n')
print(json.dumps({'source7_v1_and_v2_metadata_preserved':True,'host_measurement_source_changes':0}))
