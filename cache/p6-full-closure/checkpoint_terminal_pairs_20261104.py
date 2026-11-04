from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
handoff = root / 'docs/HANDOFF.md'
before = handoff.read_bytes()
lines = before.decode('utf-8').splitlines()
replacements = {
    '- ROOT current2026-11-04:': '- ROOT current2026-11-04: PR81/77/82/84 VERIFIEDmain. Authority734each/originalfullRED3 preserved/failed3PASS/fullretry68327RUNNING; risk755each/full99873RUNNING. Codec767each; fallback9cb causal1+remaining32PASSeach; RAMend4b86PASSeach. NativeRiskbbe420PASSeach+retainedARMlock1PASS; ControlRuntime03bcARM409P1F/x86pending, fixture9adfailedONE1PASSeach. P6currentc3dfpaired2426P15F preserved; aff7paired10P5F/v2662paired3P2F/final2cfpaired2PASS (15distinct on10+3+2 separate runs). SAMEreview identifies TWO previous passing owner cases with changed helper inputs: current x866195/ARM37325 RUNNING. OwnedEmergencyJournal+ControlRuntime source helper ACTIVE. Full5/6/gates/mutations/releases/deploy/acceptanceOPEN; then7-through19 in order.',
}
for index, line in enumerate(lines):
    for prefix, replacement in replacements.items():
        if line.startswith(prefix):
            lines[index] = replacement
    if line.startswith('- **P6 current final2 fixture repair CURRENT'):
        lines[index] = '- **P6 current fixture repairs CURRENT (ROOT01a187fc / win-naji):** Current2cf/source2231ZIPd7b0; originalc3dfpaired2426P15F preserved. aff7paired10P5F (x86bf9557/ARMd5a06c), v2662paired3P2F (x867fc3ad/ARMcb4f619), final2cfpaired2PASS (x86bb90fe/ARM6f6c05); source/image/pack/job/removal proofs held. Mandatoryswitch_reason fixture fixed only/all original test assertions/params/deadlines retained/no productionguard/schema change. Fifteen distinct repaired cases qualified on separate10+3+2 runs, NOT fresh15 or wholeREDupgrade. SAMEreview found exactly2 old passing listener-owner parameter cases execute changed installed_snapshot DATA helper; current x866195/ARM37325 RUNNING. Other2424 retained only under precise helper-input proof. NEXT terminal2/SAMEreceipt/current full-gates/actualfactory/P0/SIZE/release; whole6OPEN.'
    elif line.startswith('- **P5 E17 actual native risk read source CURRENT'):
        lines[index] = line.replace('CurrentremainingARM420PASScb9e/2037packcleanupheld', 'Currentremaining420PASSeach (x86788559/ARMcb9e)/2037packcleanupheld').replace('ActualremainingARM420PASScb9e02/source2037packcleanupheld plusretainedlockARM1PASS7e5b; NEXTcurrentx86/', 'Actualremaining420PASSeach x86788559/ARMcb9e02/source2037packcleanupheld plusretainedlockARM1PASS7e5b; NEXT').replace('NEXTSAMEreview', 'NEXT SAMEreview')
    elif line.startswith('- **P5 E17 actual control owner composition CURRENT'):
        lines[index] = line.replace('ActualsamefailedcaseARM1PASS3f4ecc/2044fullpackcleanupheld', 'Actualsamefailedcase1PASSeach x86a4f6e2/ARM3f4ecc/2044fullpackcleanupheld').replace('NEXTx86/SAMEreview', 'NEXTold03bcx86terminal90735/SAMEreview')
    elif line.startswith('| P5 E17 actual control owner composition |'):
        lines[index] = '| P5 E17 actual control owner composition | ROOT01a187fc / win-naji; codex/p5-control-runtime9ad | First03bcARM409P1F17464b/x8690735RUNNING preserved. Fixtureonly real audit-INSERT failure/original AUDIT_FAILED then additional closed-history CONSENT_VOIDED; failedONE1PASSeach x86a4f6e2/ARM3f4ecc. Original409 input bridge/SAMEreview/finalSIZE/gates/actualappbindingOPEN. |'
    elif line.startswith('| P5 E17 actual native risk read source |'):
        lines[index] = '| P5 E17 actual native risk read source | ROOT01a187fc / win-naji; sourcebbe785 | Original432P2F6e32 retained; baselineARM1FAILb4cf→samecaseARM1PASS7e5b. Currentremaining420PASSeach x86788559/ARMcb9e/source2037packcleanupheld; SQL/wait/lock repairs and sameassertions retained. SAMEreview/finalSIZE/gates/servicebindingOPEN. |'
    elif line.startswith('| P6 current final2'):
        lines[index] = '| P6 current final2 fixture repair | ROOT01a187fc / win-naji; PR48 current2cf | Originalpaired2426P15F retained; paired10+3+2 repaired distinct15 on separate source-qualified runs. Exactlytwo changed-input old owner cases currentx86/ARM RUNNING. SAMEreview/fullgates/factory/P0/SIZE/releaseOPEN. |'
updated = ('\n'.join(lines) + '\n').encode('utf-8')
assert handoff.read_bytes() == before
handoff.write_bytes(updated)
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: record paired fixture repairs and precise changed caller scope'], cwd=root, check=True)
receipt = root / '.cache/p6-full-closure/TERMINAL-PAIRS-CHECKPOINT-20261104.json'
receipt.write_text(json.dumps({'handoff_sha256': hashlib.sha256(updated).hexdigest(), 'main_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(), 'p6_fresh15_or_whole_green': False, 'phases5_6_closed': False}, indent=2) + '\n', encoding='utf-8')
