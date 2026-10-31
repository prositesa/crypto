from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
STATUS = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
RELAY = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'


def patch(work, substitutions, message):
    assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=work, encoding='utf-8').strip()
    assert not subprocess.check_output(['git', 'status', '--porcelain', 'docs/HANDOFF.md'], cwd=work, encoding='utf-8').strip()
    path = work / 'docs/HANDOFF.md'
    original = path.read_bytes()
    text = original.decode('utf-8').replace('\r\n', '\n')
    for old, new in substitutions:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    assert path.read_bytes() == original
    path.write_text(text, encoding='utf-8', newline='\n')
    branch = subprocess.check_output(['git', 'branch', '--show-current'], cwd=work, encoding='utf-8').strip()
    for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', message], ['push', 'origin', branch]):
        subprocess.run(['git', *args], cwd=work, check=True)


patch(STATUS, [
    ('BEFOREdispatch/19defs readonly; actualcollectioncount/strictnative result required. This is existingPhase6Core changed-input regression scope, no Phase9 feature expansion or test/prod edits before actualcausalRED.',
     'BEFOREdispatch/19defs readonly; FIRSTactual d037/2029/ZIPfdbffbdf collected63 =10PASS53FAIL result2027345a/raw1f12326b/noother/skip/deselect/sourceZIPimageheld. Failures arewaitForFrameTimeout acrossCycle/repair/pool; exactsharedcause under samehelper read-onlydiagnosis before anysourcewriteclaim, no counter/timeout/receipt/production relaxation. Preserve10passingcases, no priorcompletedpacket replay. This is existingPhase6Core changed-input regression scope, no Phase9 feature expansion.'),
    ('transitive3 current-input FIRSTnative claimed9be063eb3e86/19defs readonly pending actualresult, fullphaseOPEN.',
     'Transitive3 current-input FIRSTnative63 RED10P53F202734/raw1f123/noother; samehelper read-onlycausaldiagnosis beforewriteclaim, 10priorpasses preserved/fullphaseOPEN.')
], 'docs(p6): preserve actual transitive input failures for causal repair')
patch(RELAY, [
    ('Cause unknown (rawreasonstripped/finallymaymask); no confirmedproductionIR.',
     'Independentactualfailure review13af5b11/report00d39668 OPEN causeunknown confirmsrootresources/owned64ID9fae removal/FDprocesscleanup butnoclockproof. Rawreasonstripped/finallymaymask; no confirmedproductionIR.'),
    ('NEXT immutableReady/peerreview/Rootonce diagnostic; actualcause thenfreshrepairclaim, no dependentfallthrough.',
     'Diagnostic nowimmutableREADYd9378953/PREPAREDe689ee63 atnewshort-d/source18c/bdaheld, finiteSourcecode/context<=4+fourexactmetadata paths/UNKNOWNotherdata; DATA1+20/typedjudge/AST/Ruff/pure2031 passed butnativeUNRUN. Samepeerreviewpending beforeRootonce; actualcause thenfreshrepairclaim/no dependentfallthrough.'),
    ('PR70 dedicated current Now/row is authoritative: source43ae, fresh repair10 PASS1e342+prior26 bridge8a4f/reviewae48; effective18 old-input first26 RED13P13F91fb/layoutfinding16b76 beforeRuntime, narrowpath-only27a841/READYfd3928 adoptedd435; ROOTfirstfailed13native pending/other13needsactualinputbridge. No operational STATUS acceptance.',
     'PR70 dedicated current Now/row is authoritative; repaired13 actualPASS471a+prior13 inputbridgeb056/review0abb CLOSED bounded, original26RED91fb preserved. Firstpreviouslyunqualifiedtransitive3 native63 RED10P53F202734/raw1f123, samehelperread-onlydiagnosis beforefileclaim. No operational STATUS orwhole6 acceptance.'),
    ('NEXT immutable two-control packages -> Root review/actual positive and causal controls.',
     'FIRSTpositiveRED7cfb actualfailure reviewed13af causeunknown; diagnosticREADYd937/PREPAREDe689 sourceonlyreviewpending thenRootonce, negativeUNRUN.')
], 'docs(p6): track diagnostic readiness and bounded review findings')
