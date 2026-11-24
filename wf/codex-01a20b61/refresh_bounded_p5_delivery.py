"""Refresh the existing immutable bounded input delivery without replaying gates."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-phase-join-01a20b61'
H = '59016bd750c82c31467cf7a4bf73207fda908a67'
O = C / '.cache/integration/p6-phase-join-01a20b61/p5-current-boundaries-v2'
old = C / '.cache/integration/p6-phase-join-01a20b61/p5-integration-delivery-59016-v1/MANIFEST.json'
raw = old.read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'c8d1d52af6467e5e37dc6c9d28a2d512e2bf45710c631dee4599b0e30ef05926'
d = json.loads(raw)
assert not O.exists()
def git(*args):
    return subprocess.check_output(['git', '-C', str(R), *args])
assert git('rev-parse', 'HEAD').decode().strip() == H and not git('status', '--porcelain')
assert git('rev-parse', 'refs/remotes/origin/codex/p6-phase-join-01a20b61').decode().strip() == H
paths = sorted(set(d['groups']['released_bounded_metadata'] + d['groups']['released_public_r3']))
pins = {}
for path in paths:
    assert path.startswith(('src/', 'tests/'))
    b = git('show', H + ':' + path)
    pin = {'git_blob': git('rev-parse', H + ':' + path).decode().strip(), 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest()}
    assert pin == d['current_git_object_file_pins'][path]
    pins[path] = pin
preview = C / '.cache/integration/p6-phase-join-01a20b61/p5-ee057-union-preview-v1/RESULT.json'
preview_raw = preview.read_bytes()
assert hashlib.sha256(preview_raw).hexdigest() == 'd03cad563b8b1961bc3531fee5fcf8303571aabd7a30102442fc47b5a9d87153'
result = {
    'format': 'p6.p5.current-bounded-source-readiness.v2',
    'status': 'CLEAN_PUSHED_BOUNDED_METADATA_PUBLIC_INPUTS_RELEASED_NOT_FINAL_PREREQUISITE_COHORT',
    'source_head': H, 'source_branch': 'codex/p6-phase-join-01a20b61',
    'previous_manifest_sha256': hashlib.sha256(raw).hexdigest(),
    'bounded_ready_source_paths': pins,
    'adoption': 'P5 may contextually adopt these exact released metadata/public deltas now, preserving current financial/privateBrain and ONE display_rest=bundle.market. Separate market0005 registration, core0005 unchanged. No stale whole bootstrap/schema copy. Final joined source needs actual integrated review/tool-selected gates/native.',
    'object_only_current_P5_preview': json.loads(preview_raw),
    'native55_and_startup': {
        'source8_original_closed_case_inputs': 'Existing590 source8 hashes/review750b retained as inputs, not current final runtime acceptance.',
        'current_incident_source': 'e36773bbba3a79642f21e4544bee3b059f586bd0; same sourcef1/toola91 C0, full affectedB1525GREEN/A[] b425; custodyP7 until guarded actual retirement terminal. Root actualACK74009175 published; not yet retired.',
        'current_Gate_readonly_Clock_profile': 'cc65 Gate-only change source696970d8; e367 Gate2bf exact. Must contextually join with current Root Source8/Graph Gate; helper4d current finite consumer required. Old590/helper72f no longer qualifies current finite exception.',
        'Kernel_cleanup': '5297 exact source08bdd C0/frozen4PASS archive7a6a; entireKernel custody returned Source16 author. Old590 Kernelda03 is superseded for current final acceptance; do not adopt stale Kernel over active owner.',
        'Source16_default_TLS': 'Active Source17 final watch knownOPEN3 causal batch5RED/20PASS d827; author repairing real cleanup primary, fresh deadline/stop and durable pending intent. No current final source release or native/default credit.',
        'Graph8': 'Clean35f2/sourceae09 same boundedreviewbe0 C0; focused Linux13+6+6 and semantic mutant killed. Source16 dependency and final closure/pins/default/native remain open. CustodyRoot, not yet in590.',
    },
    'known_qualification_results': {
        'old_static49_and_diagnostic64': 'Retained unchanged source evidence under original tool; not promoted to new whole qualification.',
        'fixture3': 'Clean425/sourcef3b; full actualB467PASS/1H3nonconstructor-referenceFAIL archiveb873. All original five targets and9 controls pass.',
        'collection4': 'Actual9bd90a747b3a09745f41a62145ea55c25d9edcfa current contextual releasedP5test exact9744; official71PASS2.20s/A[] archiveeeb17ff718716e1df1a7207a3307e941a127f88c24602553511e08408234a263. Custody/delivery finishing.',
        'remaining_H3_owner_cause': 'paper_service.py lines17/95 Httpx2Transport import/type reference is not constructor; both constructor-call checks pass. P5 ownership resolution/release required; no guard change by P6.',
        'P5_current': 'ee05750 clean coherent read; financial9615/c5af/71guard/b20 retained. Five-path transient-NONE protection repair active P5-only. PublicPR215 allfourlegs/deploy0 complete. No P5 native/phase credit inferred.',
    },
    'whole_final_review_B_A_native_PAPER_restart_phase_exits_release_deploy': 'OPEN; unchanged GREEN evidence reused, changed inputs and whole final train still required',
    'runtime_or_product_source_mutation_by_this_delivery': False,
}
O.mkdir(parents=True)
p = O / 'SOURCE-BOUNDARIES.json'
p.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'ready_paths': len(paths), 'head': H, 'runtime': False}))
