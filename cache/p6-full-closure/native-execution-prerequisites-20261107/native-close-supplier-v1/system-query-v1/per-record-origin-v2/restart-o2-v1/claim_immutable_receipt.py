import hashlib
import json
from pathlib import Path
q=Path(__file__).parent
log=q/'PREGATE_E61B_IDENTITY.log'
assert 'PREGATE GREEN (static)' in log.read_text(encoding='utf-8')
(q/'PREGATE_E61B_TERMINAL.json').write_text(json.dumps({'head':'e61bba6f9','exit_code':0,'clean_before_after':True,'path':str(log),'sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'scope':'HOST static159 only; native6 UNRUN'},indent=2)+'\n',encoding='utf-8')
p=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine/docs/HANDOFF.md')
s=p.read_text(encoding='utf-8')
s=s.replace('## Now\n','## Now\n\n- **SAME134 immutable original read-return continuation CLAIM:** after clean e61 HOST PG34864 exit0 GREEN159, UID claims only existing O2 private receipt/new capture/observe nodes and new mutation branch in owned service test. Root ACK: canonical actual record.body and original baseline order_json captured in SAME Writer read; verify returned body before recovery issuance, no extra read/wire/schema/math or validation cache. Add actual issued read-return mutation refusal; keep descriptor-first and original physical marker/baseline rules. Original _system_unobserved is NOT cleared; exact successful barrier/physical-reap proposal follows separately. Root/Claude native resource HOLD, no native launch. Diagnostic12bb/e1 patch remains frozen independent.\n',1)
p.write_text(s,encoding='utf-8')
