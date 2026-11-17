from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal');D=P/'dependency';name='docs/ARCHITECTURE.md'
def sha(x):return hashlib.sha256(x).hexdigest()
base=(P/'base'/name).read_bytes();text=base.decode('utf-8');assert text.encode('utf-8')==base
meta=(D/'meta-e557'/name).read_text(encoding='utf-8')
paragraph=next(line for line in meta.splitlines() if line.startswith('The current S1 `market.db` baseline'))
anchor='AR-DB-01. A state change,';assert text.count(anchor)==1 and paragraph not in text
old='(per-file in `core.db` and `paper.db`)';new='(per-file in `core.db`, `paper.db` and `market.db`)'
row=next(line for line in text.splitlines() if line.startswith('| AR-S-11 |'))
assert row.count(old)==1 and text.index(old)==text.index(row)+row.index(old)
minimal=text.replace(anchor,paragraph+'\n\n'+anchor,1).replace(old,new,1).encode('utf-8')
assert minimal!=base
assert minimal.decode('utf-8').replace(paragraph+'\n\n','',1).replace(new,old,1).encode('utf-8')==base
append=(P/'doc-appends'/name).read_text(encoding='utf-8').encode('utf-8')
prior=(P/'target'/name).read_bytes();oldreceipt=(D/'DOC_SCOPE_CORRECTION.json').read_bytes()
(D/'target'/name).write_bytes(minimal);(P/'target'/name).write_bytes(minimal+append)
out={'at':datetime.now(timezone.utc).isoformat(),'status':'EXACT_META10_DOC_TWO_ISLANDS_AND_BYTE_INVERSE_PROVEN','base_sha256':sha(base),'dependency_sha256':sha(minimal),'target_sha256':sha(minimal+append),'actual_byte_change':True,'inverse_exact':True,'paragraph_from_Meta_e557':paragraph,'old_ledger_fragment':old,'new_ledger_fragment':new,'superseded_receipt_sha256':sha(oldreceipt),'prior_target_sha256':sha(prior),'preserved_failure':'Previous git-apply receipt is UNQUALIFIED: nested repository prefix silently skipped the patch with exit0, detected because minimal hash equaled base. Its raw script/receipts remain. This final explicit two-island transformation and exact byte inverse prove the real change, not process exit alone. No other provider/doc scope remains.','physical_source_or_index_edits':False}
(D/'DOC_SCOPE_FINAL.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:out[k] for k in ('status','dependency_sha256','target_sha256','actual_byte_change','inverse_exact')},indent=2))
