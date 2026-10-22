import ast
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
old=(here/'audit_combined_whole_root.py').read_text(encoding='utf-8')
new=old.replace('combined-whole-before.json','combined-whole2-before.json').replace('combined-whole-host','combined-whole2-host').replace('combined-whole-completed-root-audit.json','combined-whole2-completed-root-audit.json').replace("'run-0001'","'run-0002'")
ast.parse(new)
p=here/'audit_combined_whole2_root_v1.py'; assert not p.exists()
p.write_bytes(new.encode())
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
receipt={'status':'PREPARED_ONLY_NOT_EXECUTED_NO_PARTIAL_RAW_READ','path':str(p),'sha256':sha(p),'derived_from_root_completed_RED1auditor_sha256':sha(here/'audit_combined_whole_root.py'),'fresh_freeze':'994a06110781dfc8c65a50fb5c095b777c56630fb0ab56cda2029fb2655480af','changes':'Only fresh freeze/host/output filenames and run0002; normal concise stdout vs raw3 checked and original known-debt comparisons retained. Count observed, no individual pass-node credit.','metadata_prep_shell_quote_syntax_stop':'Prior inline PowerShell -c command failed syntax before creating this prepared auditor; no product/source/runtime was affected.'}
(here/'whole2-root-auditor-preparation-v1.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt))
