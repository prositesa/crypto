"""Development-host compiler cost only; no runtime, payload, deadline or acceptance."""
from pathlib import Path
import hashlib, json, sys, time
sys.dont_write_bytecode=True
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); D=R/'.cache/p5-native-fixed-compilers-20261125'
sys.path.insert(0,str(R/'src'))
from pydantic import TypeAdapter
from trader.risk.native_paper import PaperRiskRoot, PaperRiskStep
from trader_domain.exec_machine import OrderEffect, OrderRecord
source=R/'src/trader/risk/native_paper.py'; before=source.read_bytes(); rows={}
for name,kind in [('OrderRecord',OrderRecord),('OrderEffects',tuple[OrderEffect,...]),('PaperRiskRoot',PaperRiskRoot),('PaperRiskStep',PaperRiskStep)]:
 samples=[]
 for _ in range(8):
  started=time.process_time_ns(); TypeAdapter(kind); samples.append(time.process_time_ns()-started)
 rows[name]={'constructor_cpu_ns':samples,'calls':8}
assert source.read_bytes()==before
v={'scope':'DEVELOPMENT_WINDOWS_COMPILER_CONSTRUCTION_ONLY_NOT_TARGET_GAIN_OR_QUALIFICATION','source_sha256':hashlib.sha256(before).hexdigest(),'source_head':'1e6f87ffb159c86f469078005bc1a1f0fac01608','python':sys.version,'rows':rows,'parsed_payloads':0,'runtime_operations':0}; print(json.dumps(v))
