import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent
P = Q.parent
plans = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in ['.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md']}
assert plans['.cache/p5-design/PLAN.md'] == 'd89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
assert plans['.cache/brain-design/PLAN.md'] == '0b990ed7e9893675b4855a37992e328b795a8c2efad1e03d796a7762717dd216'
claim = {'grade': 'ROOT_RELEASED_READONLY_ACTUAL_SOURCE_ABSENCE_PRODUCER_PREFLIGHT_BEFORE_PRODUCT', 'owner': 'recon_takeover / Root01a187fc / win-naji SAME Source PR156', 'source_head': 'ab48f9d3d', 'effective_scope': plans, 'amendments': 'P5 AMENDMENT5 original Source/SafeBox/OMS authority, H1 closed-obligation conservative FILL/TERMINAL retention, external-components+agent-engine references as scoped references only; mandatory component phase exit unchanged.', 'read_scope': ['original native-position-absence-preflight-v1 append-only proposal/proof/census', 'existing Source captured read/clock/projection/physical pass/FULL and replay', 'existing Domain closed-world read/verdict/obligation policies unchanged', 'existing NativeReportedPositions/row absence primitive/ownership replay and full marker'], 'before_code_required': 'Precise smallest real Source→position_absence_pending SAME FULL capturedcut proposal+closed-obligation/complete-read/owner/census proof and exact nodes to Root. No product edit yet; DATA count/missingarray/marker/hash never grants absence.', 'excluded_ownership': ['Root runtime_inputs two nodes', 'UID PAPER producer/config', 'System157 source'], 'completed_reused': 'Bounded storage6 qualified across actualf33positive2 and84Count4; 3fc92a qualification. No6/5/20/28/8 replay.', 'acceptance': 'Whole Source absence/default/PAPER/full159/H1-H5/full/ARM/merge/deploy/phase5+6 OPEN.'}
path = P / 'SOURCE_ABSENCE_PRODUCER_CLAIM.json'
path.write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8', newline='\n')
p = WT / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
updates = {
    'SOURCE156 CURRENT /': 'SOURCE156 CURRENT / ACTUAL_SOURCE_ABSENCE_PRODUCER_READONLY_PREFLIGHT_CLAIM. recon_takeover / Root01a187fc / win-naji SAME156 Rootnextrealclosureprerequisite. Existing Source.publish_pass refusesmissingreportedpositions/noactualrowprimitivecaller: inspectoriginalappend-onlyproof/census/currentcapturedread+closedobligation/physicalFULL/replay, identifySMALLEST actualSource→position_absence_pending sameownedcut publication path. BEFOREANYproduct exactsourceproposal/nodes/authorityproof toRoot; missingarray/Count/hash/marker neverabsence/readinessgrant. P5d89bdc/brain0b990e/precedence2f387/readme77e338 unchangedwithAMENDMENT5/closed-obligationconservativepolicy/externalrefs/mandatorycomponentexit; sourceclaimJSONinexistingphysical-pass-publisher-v1. No runtime_inputs/UIDPAPER/SYSTEMedits. Priorboundednative6qualified3fc92a: f33correctedoffset2PASS retainedfromhistoricalRED2/1 +84Count/MAX4PASS3.69s clean/currentPGGREEN159STATIC; ALLproduct/healthyAST/inputs exact, notinventedGREEN6gate; original915setup/965consumer/6CoracleREDs retained. Resultab48pushed/PR156updated/slotreleased/no6/5/20/28/8replay. All159affected/H1-H5/full/ARM/default/PAPER/fullSource/realabsenceproducer/STREAMboot/SYSTEMstartup/FOLLOWeffects/finalreview/verifiedmerge/deploy/phase5+6 OPEN. Normal97215terminal1LOCK_HELD/nooverride/cachemirrorunconfirmed. NEXTreadonlyactualsourcecausalgraph+smallestcompleteproducerproposal; RootSYSTEMPG/new2thenpotentialnative slotlater.',
    'E13/E17 remains SOURCE_WIP on PR156.': 'E13/E17 remains SOURCE_WIP on PR156. Currentclaim actualSourceabsenceproducerREADONLYpreflight; productionmissingrowsstillrefused/no primitivecaller; preciseauthority/closedobligation/sourceproposalBEFORECODE. Reuseactualstorage2+4 qualified3fc92a/ab48result; no6/5/20/28/8replay. Rootruntime_inputs/UIDPAPER disjoint; fullSource/default/phaseOPEN.',
    '| E13/E17 native reconciliation runtime |': '| E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji; Root supplier owner/reviewer | CurrentREADONLYactualSourceabsenceproducerpreflight underRootnextassignment; exactcapturedread/cut/closedobligation/oneFULL/replay proposalBEFORECODE, noDATA/missingarrayauthority. Boundedstorage6 qualified2+4/3fc92a+resultab48/PRupdated/slotreleased; no6oroldGREENreplay. Rootruntime_inputs/UIDPAPER disjoint/fullSource/default/159/H1-H5/ARM/phase5+6 OPEN. |',
}
for prefix, value in updates.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    lines[found[0]] = value
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print(hashlib.sha256(path.read_bytes()).hexdigest())
