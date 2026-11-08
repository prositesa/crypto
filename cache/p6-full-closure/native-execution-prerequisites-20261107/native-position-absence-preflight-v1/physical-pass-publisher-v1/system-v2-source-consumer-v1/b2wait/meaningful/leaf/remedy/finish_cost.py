from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
proof=json.loads((Q/'COST_INVERSE.json').read_text(encoding='utf-8'))
assert hashlib.sha256((W/'src/trader_domain/exec_publication.py').read_bytes()).hexdigest()==proof['source_sha256']
assert hashlib.sha256((W/'tests/unit/domain/test_native_recon_schema_adapter.py').read_bytes()).hexdigest()==proof['test_sha256']
checks={'grade':'ACTUAL_SOURCE_PREPARATION_ONLY_NATIVE_PRIMARY_B2_UNRUN_AFTER_DELTA','source_sha256':proof['source_sha256'],'test_sha256':proof['test_sha256'],'actual_tool_results':[{'chunk':'7ebb0a','operation':'full project Ruff format','exit':0,'stdout':'2 files left unchanged\n'},{'chunk':'41f9f1','operation':'full project Ruff check two affected files','exit':0,'stdout':'All checks passed!\n'},{'chunk':'738c32','operation':'mypy two affected files','exit':0,'stdout':'Success: no issues found in 2 source files\r\n'}],'HOST11':'COST_AFTER_RESULT.json exact source/test hashes matched by COST_INVERSE','imports':'Source import AST unchanged versus9f; existing actualtask32KEPT boundary evidence reused, not rerun','cofactor':'FRACTION_COFACTOR actual deepcopy namespace unchanged/fixedadapterstillcached; hypothesis refuted, no priming added'}
(Q/'COST_CHECKS.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
agent=W/'AGENTS.md'
text=agent.read_text(encoding='utf-8')
anchor='  do not prove native runtime timing or phase acceptance. Resolve an existing helper by its exact\n'
assert text.count(anchor)==1
replacement=('  do not prove native runtime timing or phase acceptance. Measure the declaration guard against\n'
             '  the original compiler too: inspect each known metadata layout once before and once after the\n'
             '  full declaration walk, rather than rebuilding its whole namespace for every field. Retain\n'
             '  every field check and a late-drift refusal control. Use script files for nested shell quoting,\n'
             '  stop dependent commands on nonzero, and retain exact newline bytes when restoring a receipt.\n'
             '  Resolve an existing helper by its exact\n')
agent.write_text(text.replace(anchor,replacement),encoding='utf-8')
hf=W/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
state=('SOURCE_WIP measured metadata-cost fixed delta SAMEcommit/claimcde2a37fc; productsourceadbe3c94/test4dc3ecb4. '
       'Root actual9fCLEANRED1/74.95s earlierPRIMARY publication test1368/30s retained; SYSTEM/B2+old diagnostic UNREACHED, no nativephase/counter claim. CleanupREAD_UNCONFIRMED/AuditWriteError aftertimeout not firstcause; corrected linkedRED9F_CORRECTION retainsoriginal103da. '
       'New exactbounded metadata layouts checked before anyfieldgetter andagainbeforecachedreturn, no persistentmemo/register. HOST oneguard1411->22layoutcalls while ALL23026definition/110classchecks unchanged; measuredHOST19.8-29.6ms vsold55-57ms, comparisonfresh29.7-39.4ms currentrun, no native-speed upgrade. '
       'HOST11PASS original10wholeASTexact+actualoriginalcode late-layout-mutation refusal; sourcewholemodule exactapproveddelta+allfield/config/hooks/factory/adapter/value/30s checks original. '
       'Ruff/format/mypy2GREEN; srcimportAST unchanged/actual32boundary evidence reused. FRACTION_COFACTOR actualdeepcopy leavesnamespace/fixedadapter unchanged, hypothesisREFUTED/no priming. '
       'COST_INVERSE/COST_CHECKS/COST_AFTER_RESULT/HOST_COST_AFTER under remedy; allold9fartifacts/nativeREDs/originalHOST10 receipt preservedexact. NormalSync98821 terminalLOCK_HELD/nooverride. '
       'NEXT currentdefaultPG frozenSource+RootONEsamebatch fixed-deltareview then originalPRIMARY-to-B2none FIRST byRoot; physical2HOLD/metadata16/historicalpriorFULL/default/5+6 OPEN. No authornative.')
prefixes=['SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:','- **P5 E13/E17 native reconciliation runtime CURRENT:**','| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |']
lines=text.splitlines()
for prefix in prefixes:
    indices=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(indices)==1
    lines[indices[0]]=prefix+' '+state+(' |' if prefix.startswith('|') else '')
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
files=['src/trader_domain/exec_publication.py','tests/unit/domain/test_native_recon_schema_adapter.py','AGENTS.md','docs/HANDOFF.md']
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','--',*files],cwd=W,check=True)
subprocess.run(['git','commit','-m','Bound Recon metadata layout checks to each declaration walk'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
status=subprocess.check_output(['git','status','--porcelain=v1'],cwd=W,text=True).strip()
assert status==''
packet={'grade':'FIXED_DELTA_SOURCE_REVIEW_READY_CURRENT_PG_PENDING_NATIVE_UNRUN','head':head,'source_sha256':proof['source_sha256'],'test_sha256':proof['test_sha256'],'status':status,'artifacts':{name:hashlib.sha256((Q/name).read_bytes()).hexdigest() for name in ('COST_INVERSE.json','COST_CHECKS.json','COST_AFTER_RESULT.json','HOST_COST.json','HOST_COST_AFTER.json','RED9F_CORRECTION.json','FRACTION_COFACTOR.json')},'selector':'tests/unit/service/test_native_system_query_receiver.py::test_actual_source_system_trade_fill_close_physical_custody[none]','service_sha256':'ee03ab51a190351d5866e22d8f21a8aa6c076e696b6ffc758d98ecc277e6a5b8','unchanged':'actualPRIMARY/Source/SYSTEM/B2 data/assertions/original30s; physical2HOLD untilpositivePASS; no host/native/phase conflation'}
(Q/'COST_READY.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
