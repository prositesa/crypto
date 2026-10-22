"""Assemble the immutable cache review packet; no product import or test run."""
from pathlib import Path
import hashlib
import json
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
bundle_path=HERE/'candidate-bundle-source20-test24-pinned.json'
assert sha(bundle_path)=='f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e'
bundle=json.loads(bundle_path.read_bytes())
freeze_path=HERE/'quality-runtime76-fresh-root-v21.json'
freeze=json.loads(freeze_path.read_bytes())
assert sha(freeze_path)=='eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
critical={
    'native-quality-source20-test21-independent-peer-r11-v1.json':'ac0e5f020776287489d811d416f226ab1d2caad61c7e1802ca1cd67e56710556',
    'native-quality-test24-phase-delta-independent-peer-r11-v1.json':'160431e01acf164625be8f4eab717b4289822c65621127fc701bf943f78bc86a',
    'source20-test24-final20-union76-completed-audit.json':'747364ced12ca9027645690dee557d3fb0c55bd8cf62d7ce99b83d8f7dd527f3',
    'final20-union76-independent-terminal-peer-r11-v2.json':'8fe9821c9958e80b59495e7505863c5e1a159db9352aec4754a5bfa0ecad7d6f',
    'final20-union76-root-review.json':'e22e8a53a0c844c01a223e5a98b1519af889ac8ceebb91565672a8b9ffb8f14b',
    'source20-test24-affected202-completed-audit.json':'92f75d9201183bfe938de3e35057155faf6f9d2e835443c4873b53bea888343e',
    'affected202-independent-terminal-peer-r11-v1.json':'6a81dad1a60cd29d38815c3a9d2cc425b8d6dd946fa9c42177e5e38060eb2408',
}
assert all(sha(HERE/name)==h for name,h in critical.items())
allfiles=set()
def add(path):
    path=Path(path)
    assert path.is_file(),path
    assert path.resolve().is_relative_to(ROOT)
    allfiles.add(path)

for name in critical:
    add(HERE/name)
top=[
    'baseline-pins.json','candidate-bundle-v20-pinned.json','candidate-bundle-source20-test21-pinned.json',
    'candidate-bundle-source20-test22-pinned.json','candidate-bundle-source20-test24-pinned.json',
    'candidate-v20-original-AST-and-oldtests-proof.json','candidate-v21-test-only-data-descriptor-proof.json',
    'candidate-v22-single-phaseguard-AST-proof.json','candidate-v23-after-original-copy-once-AST-proof.json',
    'candidate-v24-fixture-typing-original-copy-AST-proof.json','native-quality-test22-fixture-delta-independent-peer-r11-v1.json',
    'matrix76-source20-test21-completed-RED-audit.json','matrix76-independent-terminal-RED-peer-r11-v1.json',
    'repair20-source20-test22-completed-RED-audit.json','repair20-independent-terminal-RED-peer-r11-v2.json',
    'root-released-after-guard-whole2.json','quality-runtime76-fresh-root-v21.json',
    'actual7-impact-affected202-independent-read-review-r11-v1.json','runtime-plan-source20-test21-pending-release.json',
    'matrix76-builder-peer-path-correction.json','prepare_matrix76_harness_v21.before-peer-path-fix.py',
    'prepare_matrix76_harness_v21.py','matrix76-harness-preparation-source20-test21.json',
    'repair20-source20-test22-harness-preparation.json','final20-source20-test24-harness-preparation.json',
    'affected202-four-modules-harness-preparation.json','red20-auditor-metadata-stop-image-correction.json',
    'final20-union-auditor-metadata-path-stop-correction.json',
    'audit_repair20_red_source20_test22.py','audit_repair20_red_source20_test22_v2.py',
    'audit_final20_union76_source20_test24.py','audit_final20_union76_source20_test24_v2.py',
    'audit_affected202_source20_test24.py','repair_fixture_phase_v22.py','arm_after_copy_fixture_v23.py',
    'type_fixture_phase_v24.py','build_final_source20_test24_packet.py',
]
for name in top:
    add(HERE/name)
for name,row in bundle['paths'].items():
    add(HERE/'candidates-v24'/name)
    assert sha(HERE/'candidates-v24'/name)==row['candidate_sha256']
    if name.startswith('src/'):
        add(HERE/'baseline'/name)
        assert sha(ROOT/name)==row['actual_preimage_sha256']
for directory in ('static-v20-final','static-v21-changed-test','static-v22-changed-test','static-v23-changed-test','static-v24-changed-test'):
    # The raw top-level check/format outputs and receipt only; derived tool caches
    # are not a second source/evidence inventory or a product authority claim.
    files=sorted((HERE/directory).iterdir())
    assert files and all(p.is_file() for p in files)
    for p in files:
        add(p)
for directory in ('mypy-v20-final','mypy-v21-changed-test','mypy-v22-changed-test','mypy-v23-changed-test','mypy-v24-changed-test'):
    for name in ('receipt.json','stdout.txt','stderr.txt'):
        add(HERE/directory/name)
for stem,suffix in (('matrix76','source20-test21'),('repair20','source20-test22'),('final20','source20-test24'),('affected202','source20-test24')):
    for phase in ('start','result'):
        add(HERE/f'{stem}-host-{phase}-{suffix}.json')
    for surface in ('host','linux'):
        add(HERE/f'run_{stem}_{surface}_{suffix.replace("-","_")}.py')
for label in ('R11-NATIVE-QUALITY-PROBE2','R11-NATIVE-QUALITY-MATRIX45','R11-NATIVE-QUALITY-LATE-CAUSAL2',
              'R11-NATIVE-QUALITY-MATRIX76','R11-NATIVE-QUALITY-REPAIR20','R11-NATIVE-QUALITY-FINAL20','R11-NATIVE-QUALITY-AFFECTED202'):
    for name in ('run.log','summary.json'):
        add(ROOT/'.cache/linux-gate'/label/'run-0001'/name)
add(HERE.parent/'native-quality-root-cache-scope-01a16039.json')
meta=runpy.run_path(str(HERE.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='source_metadata_only')
assert len(freeze['pins'])==969 and all(sha(ROOT/p)==h for p,h in freeze['pins'].items())
assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
extras=freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert meta['inventory']()==set(freeze['pins'])|set(extras)
assert all(sha(ROOT/p)==h for p,h in extras.items())
assert meta['git']('rev-parse','HEAD')==meta['git']('rev-parse','origin/main')==freeze['head']
assert meta['git']('status','--porcelain')==''
pins={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(allfiles)}
packet={
    'status':'CACHE_NATIVE_QUALITY_SOURCE20_TEST24_COMPLETE_FOR_ROOT_ACTUAL7_REVIEW',
    'scope':'Exactly five existing source candidates and two new test modules; root alone owns any actual7 claim/adoption/static/focused/whole gate.',
    'candidate_bundle_sha256':sha(bundle_path),'candidate_directory':'candidates-v24',
    'current_actual_clean_published_head':freeze['head'],'runtime_freeze_sha256':sha(freeze_path),
    'source_paths':{n:r for n,r in bundle['paths'].items() if n.startswith('src/')},
    'test_paths':{n:r for n,r in bundle['paths'].items() if n.startswith('tests/')},
    'behavior':[
        'Genuine no-argument native bridge/publisher producer freezes finite original raw operands and immutable accepted history before the held original M0/U/M1 bracket.',
        'Native structural time uses SELECTED_BRANCH_AND_USABLE_SET and M1 evaluation. T=U+offset observation is not trusted UTC(M1) or a judgment UTC; currently unsupported UTC-dependent predicates return unavailable.',
        'Publication and accepted native history occupy one preallocated native child of the existing owned market, published by the same full expected-root CAS. No live source getter, copy or clock runs under the publication lock.',
        'Separate NATIVE_PASS repair never opens legacy PASS or wildcard. Legacy reset/forget invalidate native continuation while preserving the last historical winner; no None reseed.',
        'Finite original invocation/slot/completion/update/source/controller/repository storage guards use held C field access and original predicates; no dynamic operation current/valid or descriptor dispatch under the CAS lock.',
        'Failure before CAS never advances accepted history; cleanup exceptions after CAS preserve the actual positive winner/history. Existing SourceOperations lifecycle class remains whole-AST exact.',
    ],
    'source_preservation':'Whole original SourceOperations class exact; legacy controller publish exact after removing only declared native dispatch/native-child-carry; original publisher init exact after one transient annotation; other original functions confined to declared owner/bind/control deltas. No actual old tests changed.',
    'statics':{
        'source20_test20':'Ruff check/formatter seven and strict mypy seven executed on their pinned raw epoch.',
        'source20_test24':'All five production sources and the other new test are raw-byte exact source20. Changed test24 has fresh Ruff check+format-check and strict mypy one with exact source shadows. Earlier test-only deltas/proofs and the test23 strict RED are preserved.',
        'not_claimed':'No claim a fresh single static batch executed every final test24 raw file; actual7 statics belong to root after any adoption.',
    },
    'runtime':{
        'new76':'56 unique PASS IDs from full source20/test21 RED76 plus disjoint final after-copy source20/test24 PASS20; all56 unchanged function AST and source5 raw exact. Complete union76 reviewed by worker, independent peer and root. No whole76-on-final24-bytes claim.',
        'affected202':'Four original modules actually collected and passed202 (76 quality publication,70 publisher,42 risk market,14 bridge). Independent worker and peer raw/source audits closed.',
        'coverage_unique_union':278,
        'normal_environment':'Immutable b04 Python3.14.8/x86_64 normal4GiB networknone readonly source; standard snapshot/editable install; overlays before product imports; normal /work/src namespace; snapshot970 then five replacements/two additions gives code971/snapshot972.',
        'source_freeze':'Every actual969 path, SAME2, original hash-only extra/inventory970, HEAD/origin and clean status rechecked exact by each completed host/auditor.',
    },
    'preserved_RED_and_provenance':[
        'v3 genuine probe2 PASS belongs only exact v3, not source20.',
        'v5 RED44PASS/1FAIL wildcard and v8 unfixed functional late-dispatch RED2 remain RED. Same causal test AST passes on source20; underlying actual src pins equal across these bounded runs.',
        'Full test21 RED56PASS20FAIL was an early pending-before-stage fixture. Test22 added one pending-phase guard; its subsequent RED10PASS10FAIL revealed the separate wildcard compaction before final copies.',
        'Test24 arms only after the original controller history copier returns and injects once before header access; all previous rejection assertions retained with extra copied/original-copy positive oracles. Wrong-phase10 PASS was not transferred.',
        'Builder peer path and pure-auditor image/filename metadata stops/preimages are preserved. They required no product change or repeated successful runtime.',
    ],
    'remaining_limits':[
        'Producer-only component: production session routing, native start/reset/forget repair API and UTC-dependent consumer wiring remain unfinished.',
        'No proof scheduling, ENTRY permission, native69/effective18P credit, whole quality/R11/runtime completion, durable store or economic behavior acceptance.',
        'Finite completion metadata cutset only; no arbitrary Python global/closure/interpreter or financial Root/dataclass rewriting isolation.',
        'No actual source/docs/memory/Git/router/grants/MANIFEST edits by this worker; actual adoption and its checks still require root.',
    ],
    'selected_evidence_pins_not_a_full_cache_inventory':pins,
    'selected_evidence_pin_count':len(pins),
    'critical_completed_review_pins':critical,
    'all_actual_source_freeze_still_exact_at_packet_build':True,
}
out=HERE/'final-source20-test24-cache-packet.json'
assert not out.exists()
out.write_bytes((json.dumps(packet,indent=2)+'\n').encode())
print(json.dumps({'packet':str(out),'sha256':sha(out),'evidence_pins':len(pins),'unique_coverage':278,'actual_edits':False}))
