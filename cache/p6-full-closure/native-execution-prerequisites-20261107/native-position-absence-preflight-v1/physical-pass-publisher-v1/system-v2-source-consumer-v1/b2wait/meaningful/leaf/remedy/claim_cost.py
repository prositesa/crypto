from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
raw=W/'.cache/linux-gate/ROOT-SOURCE-B2SCHEMA-9F-ARM/run-0001/router-pytest-A.log'
payload=raw.read_bytes()
assert b'SOURCE_B2_PUBLICATION_DIAG' not in payload
assert b'SYSTEM_SOURCE_PRIMARY_QUERY_FILL' in payload
assert b'test_native_system_query_receiver.py:1368' in payload
assert b'RECON_NATIVE_READ_UNCONFIRMED' in payload
(Q/'NATIVE9F.log').write_bytes(payload)
red={'grade':'ACTUAL_NATIVE_CLEAN_RED_EARLIER_PRIMARY_PUBLICATION_B2_UNREACHED','head':'9f61684093e57161759d5b49fc0cd091025914b1','raw_sha256':hashlib.sha256(payload).hexdigest(),'root_original_result_sha256':hashlib.sha256((Q/'ROOT_B2_SCHEMA_NATIVE_RED.json').read_bytes()).hexdigest(),'selector':'tests/unit/service/test_native_system_query_receiver.py::test_actual_source_system_trade_fill_close_physical_custody[none]','actual_failed_stage':'first recon.full SYSTEM_SOURCE_PRIMARY_QUERY_FILL test1368, BEFORE original diagnostic and SYSTEM/B2 close','actual_timeout':'unchanged30s observer','cleanup_chain':'_validate_full_pass4199->_check733 RECON_NATIVE_READ_UNCONFIRMED then AuditWriteError; cleanup after timeout is not pre-timeout cause','phase_leaf_measurements':'ABSENT_NOT_ZERO; diagnostic never entered','limits':'No current native cached/fallback/compiler/cost count or B2-positive proof. Physical2HOLD.'}
(Q/'RED9F_CORRECTION.json').write_text(json.dumps(red,indent=2)+'\n',encoding='utf-8')
cost=json.loads((Q/'HOST_COST.json').read_text(encoding='utf-8'))
proposal={'grade':'HOST_MEASURED_REDUNDANT_METADATA_COST_REMEDY_SOURCE_CLAIM','base':red['head'],'lease':'Root explicit bounded ACK after actual native firstPRIMARYRED and HOST55-57ms guard vs24-26ms originalcompiler; no nativecause upgraded','nodes':['exec_publication._recon_schema_definition remove ONLY repeated per-value metadata class-layout check','NEW private _recon_schema_metadata_intact checks all original metadata class layouts before any field getter','exec_publication._recon_schema_adapter gate metadata before110declarations and again before cachedreturn','EOF original baseline metadata definitions gate before their initial getters','append one closed pureL0 actual-code monitoring late-layout-mutation refusal test'],'preserved':'all110field/config/hooks/fnCode/compiledrefs/factory/adapter/value/strictvalidate/byte/hash/owner/30s checks; no persistent current-metadata memo/newregister/value cache','HOST_before':cost['one_adapter_check_metadata_counts'],'native':'B2none/firstPRIMARY positive FIRST by Root only; physical2HOLD'}
(Q/'COST_DELTA_CLAIM.json').write_text(json.dumps(proposal,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
state=('SOURCE_WIP product9f6168409 unchanged; actualROOT-SOURCE-B2SCHEMA-9F-ARM CLEANRED1/74.95s at EARLIER PRIMARY pass test1368/SYSTEM_SOURCE_PRIMARY_QUERY_FILL/original30s. '
       'B2 itself UNREACHED; old diagnostic neverentered so PHASE/LEAF ABSENT notzero. Cleanup Writer check733 READ_UNCONFIRMED/AuditWriteError aftertimeout is not originalcause. '
       'OriginalROOTresult103da retained; linked RED9F_CORRECTION correctsstage. HOST_COST pureL0 shows currentguard55-57ms vsfreshcompiler24-26ms/all5cached; oneguard1411layout/23026definition/110class inspections, nativecost/fallback UNKNOWN. '
       'Root RELEASE exactbounded redundantlayout remedy: claim BEFORECODE SAME156 _definition onlyrepeatedlayout removal+newprivate metadata-intact gate beforeeveryfield inspection andagainbeforecachedreturn, all110declarations/factory/adapter/checks/30s held; one new late-layout-mutation control. No persistentmemo/register/valuecache. '
       'COST_DELTA_CLAIM/HOST_COST/RED9F_CORRECTION under remedy. Current9fsource review6674 CLOSED0_SOURCE; static159 sourceGREEN with Root903b exactHF-onlyauxinputqualification/originalFALSE retained; HOST10 only no nativepositive. '
       'NormalSync59111+status33313 TERMINALLOCK_HELD/nooverride. NEXT implementexactcostdelta+beforeaftermetadata count/parity/late-drift controls/inverse/statics/currentPG/ONEfixeddeltareview, then originalPRIMARY-B2none FIRST; physical2/metadata16/historicalpriorFULL/default/5+6 OPEN. No authornative.')
prefixes=['SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:','- **P5 E13/E17 native reconciliation runtime CURRENT:**','| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |']
lines=text.splitlines()
for prefix in prefixes:
    matches=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches)==1
    lines[matches[0]]=prefix+' '+state+(' |' if prefix.startswith('|') else '')
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Record first PRIMARY timeout and claim measured metadata cost delta'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
print('Claim pushed before product edit; original nativeRED correction preserved.')
