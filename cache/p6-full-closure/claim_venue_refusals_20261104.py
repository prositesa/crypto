from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
entry='\n- **P5 actual Bybit/OKX write refusal classification CLAIM (ROOT01a187fc / native_ej_existing / win-naji):** Follow ClaudeMV16 reportedB1/O1/O2 actualproductdefects; ClaudeownsTESTONLYvenuefakes, no duplicatework. Exclusivecachecandidatelease src/trader/adapters/bybit/outcomes.py + src/trader/adapters/okx/outcomes.py +NEWfocusedunitclassificationtests only. Verifyofficialvenuecodedocs/currenteffectiveMV/FVscope; definite refusal vs indeterminate, OKXpermission50120 haltwrites without weakeningunknownoutcome/orderid/query/retryrules. Do not touch recon/trailing/tdMode or Claude existingtests. NEXT causalregressions/originaloracles/source<=400orSIZE_HELD/Rootnative/SAMEreview/PRgates. No LIVE/paid/realorders/credentialaccess.\n'
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+entry,1)
anchor='| Task | Machine | State |\n|---|---|---|\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'| P5 Bybit/OKX definite write refusals | ROOT01a187fc / native_ej_existing / win-naji | Productoutcomes2files+NEWfocusedunit tests cache-only; ClaudeMV16testlease separate; officialcodeverification/causalregression/Rootnative/SAMEreview/gatesOPEN. |\n',1)
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim venue refusal defects reported by MV16 tests'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
