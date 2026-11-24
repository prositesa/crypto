"""Prepare exactly two P5-authorized fixture pins; no financial source write."""
from pathlib import Path
import ast,difflib,hashlib,json,subprocess
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-phase-join-01a20b61';O=C/'.cache/integration/p6-phase-join-01a20b61/p5-order-enum-literal-pins-v1'
H='7a7cf63af09fe13a52a1790fda259612ccc02dd8';P='tests/unit/service/test_native_paper_order_records.py'
raw=subprocess.check_output(['git','-C',str(R),'show',H+':'+P]);s=raw.decode();before='    def occupied(self, _intent: TradeIntent) -> OccupiedInstruments:\n        owners = {}\n';after='    def occupied(self, _intent: TradeIntent) -> OccupiedInstruments:\n        assert DispatchPurpose.SETTING_MARGIN.value == "SETTING_MARGIN"\n        assert DispatchPurpose.SETTING_LEVERAGE.value == "SETTING_LEVERAGE"\n        owners = {}\n'
assert s.count(before)==1
candidate=s.replace(before,after,1);assert candidate.replace(after,before,1)==s
t=ast.parse(candidate);cls=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='_ActualPaperOccupancy');fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='occupied')
assert len(fn.body)>=4 and all(isinstance(n,ast.Assert) for n in fn.body[:2]);fn.body=fn.body[2:];assert ast.dump(t)==ast.dump(ast.parse(raw))
assert not O.exists();O.mkdir(parents=True)
(O/'test_native_paper_order_records.py').write_bytes(candidate.encode())
patch=''.join(difflib.unified_diff(s.splitlines(True),candidate.splitlines(True),fromfile='a/'+P,tofile='b/'+P)).encode();(O/'TWO_LITERAL_PINS.patch').write_bytes(patch)
sha=lambda b:hashlib.sha256(b).hexdigest()
record={'status':'CACHE_TWO_LITERAL_ASSERTIONS_ONLY_READY_FOR_P5_CONTEXTUAL_ADOPTION_NOT_RUNTIME','source_head':H,'path':P,'before_sha256':sha(raw),'after_sha256':sha(candidate.encode()),'patch_sha256':sha(patch),'exact_inverse_bytes':True,'all_existing_AST_including_occupied_branch_held':True,'assertions_added':2,'scope':'Direct same occupied helper scope; original self_oracle_guard reachable_direct and pins[scope] contracts read, no if/loop or new collected test','release':'Explicit RootP5 message to prepare TWOONLY literalpins; product/financialbody lease not inferred','guard_or_runtime_executed':False}
(O/'PROPOSAL.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(record))
