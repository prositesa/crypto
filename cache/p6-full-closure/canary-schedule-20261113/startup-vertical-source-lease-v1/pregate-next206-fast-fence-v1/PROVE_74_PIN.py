from pathlib import Path
import hashlib,json,re
E=Path(__file__).parent;raw=(E/'src/pregate.py').read_bytes();expected=json.loads((E/'CONTROLS_RESULT.json').read_text(encoding='utf-8'))['tool_sha256']
values=['PENDING']
for script in ('PREPARE_REPAIR_V2.py','BEGIN.py'):
 pass
# First helper pin was published before Root's combined-query refinement. It is
# recoverable only if exact historical source bytes remain; otherwise mark the
# 74 controls AST-reusable but raw-source qualification unfinished.
for candidate in values:
 text=re.sub(rb'FAST_FENCE_SHA256 = "[^"]+"',b'FAST_FENCE_SHA256 = "'+candidate.encode()+b'"',raw)
 if hashlib.sha256(text).hexdigest()==expected:break
else:text=None
out={'status':'OLD74_RAW_PIN_NOT_RECONSTRUCTED','old_tool_sha256':expected,'final_tool_sha256':hashlib.sha256(raw).hexdigest(),'disposition':'Original class/mainalgorithm AST identical; do not claim exactraw old74 match. Run unchangedoriginal74 againstfinalsource once toqualify concrete changedinput; oldpass retained.'}
p=E/'ORIGINAL74_REUSE_DEBT.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(out['status'])
