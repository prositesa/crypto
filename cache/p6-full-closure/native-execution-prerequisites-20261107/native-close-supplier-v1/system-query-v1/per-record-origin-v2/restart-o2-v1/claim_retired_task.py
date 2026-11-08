import hashlib
import json
from pathlib import Path
q=Path(__file__).parent
log=q/'PREGATE_617F_IMMUTABLE.log'
assert 'PREGATE GREEN (static)' in log.read_text(encoding='utf-8')
(q/'PREGATE_617F_TERMINAL.json').write_text(json.dumps({'head':'617f3c451','exit_code':0,'clean_before_after':True,'affected_paths':159,'path':str(log),'sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'native7':'UNRUN'},indent=2)+'\n',encoding='utf-8')
p=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine/docs/HANDOFF.md')
s=p.read_text(encoding='utf-8')
s=s.replace('## Now\n','## Now\n\n- **SAME134 exact retired Task reference CLAIM before source:** Root mainb24151b9e /ROOT_RETIRED_TASK_REFERENCE_RELEASE.json b5225b6f releases ONLY AsyncOmsRuntime._reap +EOF defining original physical_reaped descriptor/fget capture. UID owns; no other source edits. Actual user leases then original pools then successful sameWriter snapshot barrier, closed/nofailures/all original physical accounting and unchanged captured owner/engine/call/Task/Writer/Clock required before removing ONLY exact completed call references. Unknown/new/changed/failed entries remain; _closed true, no rows/financial/horizon/availability change. Current immutable617 source/checks: clean PG10063 exit0 GREEN159 (449a6059), Ruff/format/mypy4 PASS; restart7 nativeUNRUN. Existing final dynamic getter/Records retire getter path is under bounded technical disposition so changed namespace cannot execute favourable getter. Diagnostic12bb/e1 frozen independent; Claude native HOLD.\n',1)
p.write_text(s,encoding='utf-8')
