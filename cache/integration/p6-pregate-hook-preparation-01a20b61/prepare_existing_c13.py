"""Relocate the original thirteen textual policy controls to this CACHE candidate."""
from pathlib import Path
import ast,hashlib,json
C=Path('C:/Users/NSDAA/CRYPTO');O=Path(__file__).resolve().parent
original=C/'_wf/codex-01a20b61/check_historical_pin_tool_v5.py'
raw=original.read_bytes();text=raw.decode()
a='TOOL = C / "_wf/claude-85437152/pregate.py"'
b='OUT = C / ".cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v5-windows-evidence"'
assert text.count(a)==text.count(b)==1
candidate=text.replace(a,'TOOL = Path(__file__).resolve().with_name("pregate.py")',1).replace(b,'OUT = Path(__file__).resolve().parent / "C13"',1)
assert candidate.replace('TOOL = Path(__file__).resolve().with_name("pregate.py")',a,1).replace('OUT = Path(__file__).resolve().parent / "C13"',b,1).encode()==raw
ast.parse(candidate)
(O/'C13').mkdir()
(O/'check_existing_c13.py').write_bytes(candidate.encode())
proof={'original_driver_sha256':hashlib.sha256(raw).hexdigest(),'cache_driver_sha256':hashlib.sha256(candidate.encode()).hexdigest(),'only_changes':['TOOL path to candidate','OUT new C13 output'],'all_control_logic_byte_held':True,'actual_shared_tool_edits':False}
(O/'C13-RELOCATION.json').write_bytes((json.dumps(proof,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(proof))
