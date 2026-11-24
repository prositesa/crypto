"""Record the measured proposal-only Unicode correction and retained source boundary."""
from pathlib import Path
import hashlib
import json
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
A=C/'.cache/integration/p6-exit-registration-01a20b61'
assert subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()=='a4478ea74aed86a670e6a0a8323ba3edac053c55'
assert not subprocess.check_output(['git','-C',str(R),'status','--porcelain'])
for path,sha in ((A/'v1/CACHE-PROPOSAL-REVIEW.json','d978dc66766927d2f449af2ff34212403ea4ba38aeb579ec02da97d6c9bb0c15'),
                 (A/'v2-unicode-labels/DELIVERY.json','af4fc8119e3cb15bfb15e35e99e066af17ff14064f87c83fd9fa26ef4fb9e0d2')):
    assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
proof=json.loads((A/'v2-unicode-labels/PROOF.json').read_bytes())
assert proof['product_and_test_patch_chunks_byte_identical'] and len(proof['report_labels'])==11
row=('- **P6-EXIT-REGISTRATION-PROPOSAL-UNICODE-CORRECTED-20261125:** SAME CACHE review d978dc66 confirms registration source-sound11+common3/no financial/default/LIVE19 or evaluator change, but found actual146 mojibake markers in proposal labels. '
     'Immutable v2-unicode-labels/DELIVERY.json af4fc8119e3cb15bfb15e35e99e066af17ff14064f87c83fd9fa26ef4fb9e0d2/patch7cb1cbbc corrects ONLY eleven requirement cells from current Unicode report; product/test patch hunks held, isolated-index apply0, ZIP3abc8f75/4CRC. '
     'Old4c75 remains preserved; use v2 for contextual adoption after bounded keys constant/map6 release. No tracked keys/test adoption, Linux result, exit record or phase grant.\n\n')
hf=R/'docs/HANDOFF.md'
assert b'P6-EXIT-REGISTRATION-PROPOSAL-UNICODE-CORRECTED-20261125' not in hf.read_bytes()
hf.write_bytes(row.encode()+hf.read_bytes())
report=R/'docs/evidence/phase-6/report.md'
t=report.read_text(encoding='utf-8')
old='The Phase6 exit-name registration proposal is11 existing effective rows plus unchanged common3, CACHE4c75 pending protected-key owner release; no result/approval/default or LIVE19 change.'
new=('The Phase6 exit-name registration proposal is11 existing effective rows plus unchanged common3, pending protected-key owner release. '
     'SAME CACHE reviewd978 confirms source semantics; it found a real documentation-only Unicode defect in the requirement cells. '
     'Immutable successor v2-unicode-labels/DELIVERY.json af4fc811 corrects exactly those eleven cells from this report; all source/test patch hunks remain v1 bytes. '
     'No result/approval/default or LIVE19 change, tracked keys adoption or Linux result is claimed.')
assert t.count(old)==1
report.write_text(t.replace(old,new),encoding='utf-8',newline='\n')
lesson=('\n- Unicode evidence tables (2026-11-25): copy canonical labels directly as Unicode and read back the saved UTF-8 bytes. '
        'Matching a manifest hash does not prove text is readable: the reviewed proposal contained146 literal mojibake markers. '
        'The immutable correction checks all eleven cells against the report and retains every source/test patch byte; no product test is needed for that text-only repair.\n')
ledger=('\n### 2026-11-25: preserve Unicode when preparing exit evidence\n\n'
        'SAME review d978dc66 found146 literal mojibake markers in the eleven Arabic requirement cells of CACHE exit proposal4c75. '
        'The saved bytes were wrong despite matching their manifest hash. Preserve v1; successor af4fc811 copies exactly the eleven current report labels directly as Unicode, '
        'with read-back equality for every cell and exact preservation of all other columns/body and source/test patch chunks. '
        'Workflow fix_exit_proposal_unicode.py automates those boundary checks and the isolated-index apply check. '
        'The correction is documentation-only; protected source release/adoption and actual Linux/whole-phase acceptance remain pending.\n')
for path,addition in ((R/'docs/spec/lessons.md',lesson),(R/'docs/spec/mistakes-ledger.md',ledger)):
    before=path.read_bytes()
    assert addition.strip().encode() not in before
    path.write_bytes(before+addition.encode())
(C/'.cache/integration/p6-phase-join-01a20b61/exit-unicode-repair-row.txt').write_text(row,encoding='utf-8')
print(json.dumps({'status':'DOC_ONLY_REPAIR_RECORDED','product_test_source_untouched':True}))
