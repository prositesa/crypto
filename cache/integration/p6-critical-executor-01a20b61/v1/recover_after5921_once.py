"""One distinct recovery after the measured fixed-PID absence; no automatic retry."""
import ast
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
A = Path(__file__).resolve().parent
V5 = C / '.cache/integration/p6-core-portal-12ff-custody-01a20b61/v5-distinct-current-recovery'
OUT = V5 / 'after-fixed5921-absent'
decision = A / 'ROOT-ONE-AFTER-FIXED5921-ABSENT.json'
if OUT.exists() or decision.exists():
    raise RuntimeError('ONE already consumed; no retry')
fact_path=A/'fixed5921-observation/facts.json'
record=json.loads((A/'fixed5921-observation/RESULT.json').read_bytes())
facts=json.loads(fact_path.read_bytes())
if not (record['exit']==0 and record['source_held'] is True and record['tool_source_held'] is True
        and facts['expected_birth_state']=='ABSENT_AT_READ' and facts['effects'] is False):
    raise RuntimeError('Actual fixed-PID absence unproven')
old_raw=(V5/'dispose_once.py').read_bytes()
old=old_raw.decode('utf-8')
new=old.replace('RECOVER-P6-CORE-PORTAL-12FF-6D296-R2-20261125',
                'RECOVER-P6-CORE-PORTAL-12FF-6D296-AFTER5921-20261125')
new=new.replace('output = A / "disposition"','output = A / "after-fixed5921-absent"')
new=new.replace('A / "ARCHIVE.json"','A / "ARCHIVE-AFTER5921.json"')
back=new.replace('RECOVER-P6-CORE-PORTAL-12FF-6D296-AFTER5921-20261125',
                 'RECOVER-P6-CORE-PORTAL-12FF-6D296-R2-20261125')
back=back.replace('output = A / "after-fixed5921-absent"','output = A / "disposition"')
back=back.replace('A / "ARCHIVE-AFTER5921.json"','A / "ARCHIVE.json"')
assert back==old
compile(new,'<existing-host-label-output-only>','exec')
decision.write_text(json.dumps({
 'decision':'ONE_DISTINCT_CURRENT_REMAINING_RECOVERY_AFTER_ACTUAL5921_ABSENCE',
 'authority':'Root delegated 2026-11-25; actual same-birth ABSENT permits fresh decision',
 'prior_decision':'4a3ddd77e9e569c28f230a6294b3ebe5aca5c5df787df598bc4dd5be9c794a2b',
 'prior_outcome':'REFUSED_PRECHECK_ROOT5921_NO_EFFECTS',
 'actual_pid_fact':str(fact_path),'actual_pid_fact_sha256':hashlib.sha256(fact_path.read_bytes()).hexdigest(),
 'native_source_change':False,'host_change':'label/output/archive names only; exact inverse bytes',
 'fresh_guards_required':True,'no_prefix_DATAeffects':True,'no_retry':True,
 'real_deadlines_ns':[30000000000,2000000000],
 'missing_changed_or_unknown':'REFUSE_WITHOUT_RECONSTRUCTION',
},indent=2)+'\n',encoding='utf-8')
module=type(sys)('fixed_after5921_existing_host')
module.__file__=str(V5/'dispose_once.py')
sys.modules[module.__name__]=module
exec(compile(new,str(V5/'dispose_once.py'),'exec'),module.__dict__)
raise SystemExit(module.execute())
