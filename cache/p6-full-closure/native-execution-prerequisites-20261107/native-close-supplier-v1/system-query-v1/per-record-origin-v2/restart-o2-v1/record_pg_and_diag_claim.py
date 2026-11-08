import hashlib
import json
from pathlib import Path
q=Path(__file__).parent
log=q/'PREGATE_64E5.log'
assert 'PREGATE GREEN (static)' in log.read_text(encoding='utf-8')
result={'head':'64e5a0f03439fc5a333033707a961e52182f2671','clean_before_after':True,'exit_code':0,'affected_paths':159,'pg_path':str(log),'pg_sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'imports_path':str(q/'IMPORTS_64E5.log'),'imports32':'32 kept, 0 broken','native5':'UNRUN'}
(q/'CURRENT_STATIC_TERMINAL.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
p=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine/docs/HANDOFF.md')
s=p.read_text(encoding='utf-8').replace('**SAME134 CURRENT restart source:**','**SAME134 HISTORICAL restart source checkpoint:**')
current='Restart source64e5 coherent WIP; clean HOST PG5959 exit0 GREEN159 (log01e23219) +actual import32 kept0broken +Ruff/format/mypy4 PASS. New5 restart native UNRUN. Root actual e1 SYS diagnostic cleanRED1 proves REFUSED/RISK.CALC_FAILURE/row_stateNone/emptyV2, not clock/funding cause. HOST Domain template probe stopped BEFORETARGET fcntl, no cause/acceptance credit. Claim TESTONLY new wrapper test_original_native_system_record_failure_phase_diagnostic in owned whole test_native_system_query.py: fixed original Engine/builder CodeObjects, owned RAISE/EXCEPTION_HANDLED global-event API callbacks filtered before observation, bounded32 only function/class/offset metadata/no arguments/locals/messages. Original complete positive/oracles and ALLproduct bytes unchanged; original cleanup and unconditional own tool retirement. Global event observer overhead is diagnostic, not performance or native producer authority. Actual prior failures retained; Root coordinates exact native diagnostic1.'
s=s.replace('## Now\n','## Now\n\n- **SAME134 CURRENT / UID successor:** '+current+'\n',1)
start=s.index('| P5 native Guard work supplier | UID successor')
end=s.index('\n',start)
s=s[:start]+'| P5 native Guard work supplier | UID successor uid_peer_causal_repair / win-naji / SAME134 | '+current+' | Source/integrated/native5/ARCH38/actual producer acceptance OPEN. |'+s[end:]
s=s.replace('3ملفات أصلية و3ضوابط nativeمؤلفة','3ملفات أصلية و5ضوابط nativeمؤلفة')
p.write_text(s,encoding='utf-8')
