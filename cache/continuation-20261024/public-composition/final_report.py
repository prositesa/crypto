"""Collect completed evidence; never repeat a test or alter the ledger."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
r2=json.loads((OUT/'windows-focused-r2-evidence.json').read_text(encoding='utf-8'))
r3=json.loads((OUT/'windows-focused-r3-evidence.json').read_text(encoding='utf-8'))
formatting=json.loads((OUT/'test-format-equivalence.json').read_text(encoding='utf-8'))
current={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in r3['after']}
assert all(current[p]==h for p,h in r2['after'].items() if p.startswith('src/'))
assert current['scripts/linux_ledger.json']==r2['after']['scripts/linux_ledger.json']
for p,h in r3['after'].items():
    if p!='tests/unit/ctl/test_public_composition.py': assert current[p]==h,p
assert formatting['ast_equal'] is True
assert formatting['before_sha256']==r3['after']['tests/unit/ctl/test_public_composition.py']
assert formatting['after_sha256']==current['tests/unit/ctl/test_public_composition.py']
passed=set()
for name in ('windows-focused-r2.xml','windows-focused-r3.xml'):
    for case in ElementTree.parse(OUT/name).iter('testcase'):
        if all(case.find(tag) is None for tag in ('failure','error','skipped')):
            passed.add((case.get('classname'),case.get('name')))
assert len(passed)==70
report={
    'observed_utc':datetime.now(timezone.utc).isoformat(),
    'status':'FOCUSED_WINDOWS_GREEN_LINUX_PENDING_ROOT_COORDINATION',
    'canonical_root':str(ROOT),
    'scope_claims':['4c245aedc','0d3f753f'],
    'changes':[
        'Neutral ctl/public_settings.py owns the same three REST hosts, configuration protocol, registry defaults, read settings and public factory. Existing real/market roots reexport the same objects.',
        'Neutral ctl/output.py provides the former risk LineSink/StreamSink behavior; market users use structural LineSink. risk.py migration belongs exclusively to R12 owner.',
        'Exactly three existing SCOPE-URL grants move from real_wiring.py to public_settings.py; details and permission breadth unchanged; two exact-owner tests updated.',
        'Transport signing names remain in __all__ and are lazy. Signing module captures original exports in an immutable closure capsule at first import. Held typed resolver functions protect native class identity after public export swaps.',
        'ReadClient keeps exact signer-class and time-source checks, loading signing only for a non-None signer; optional signed factory anchors original constructor before credential/key callbacks.',
        'Native virtual account factory retains six required original inputs plus static_positions: tuple[VirtualStaticPosition,...]=(). Native VirtualAccountConfig validates/copies rows before bundle/probe/genesis. No donor account/config/root parameter added; copied positions are retained in native identity links.',
    ],
    'tests':{
        'windows_r1':'No tests ran: preexisting app/render -> store.writer_lock -> fcntl prevents collection of test_market_real_wiring.py and test_market_scope.py on Windows. Original log preserved.',
        'windows_r2':'69 passed /1 failed /4 deselected. Only failure was a new test using nonexistent require_native_bindings instead of existing require_clock_binding.',
        'windows_r3':'Only that failed test rerun after correction:1 passed. Product sources unchanged.',
        'distinct_cases_passed':len(passed),
        'fresh_public_modules':'public_settings, market_wiring, market_real_wiring, clock_service each load zero vault/signing/cryptography/safebox modules in separate interpreters.',
        'cold_adversarial_controls':'Foreign public signing class replaced before first native lookup is refused without callback; key callback replacing both module/package exports cannot replace signed-factory original constructor.',
        'regression_scope':'Existing clock hooks, actual distinct signed-client composition, signing tests, request-signer protocol tests and exact relocated URL owner pin.',
        'ruff':'Final18files clean;18already formatted. One test string wrapping correction is AST-identical and recorded separately.',
        'mypy':'Scoped18files pass with --follow-imports=silent; unchanged strict types and imported owner checks remain parent responsibility.',
        'linux':'Not run by this agent until root allocates a slot; required native static-book/legacy root settings cases remain explicit debt.'
    },
    'linux_requested_scope':[
        'tests/unit/ctl/test_public_composition.py (native-static3cases and legacy-root1case remain unrun)',
        'tests/unit/ctl/test_virtual_account_wiring.py (existing native custody and updated signature pin)',
        'tests/unit/ctl/test_market_real_wiring.py selected4settings/clock-policy cases listed in windows-focused-r1 evidence',
        'tests/unit/ctl/test_market_scope.py::test_the_composition_root_takes_only_hosts_and_helpers_from_public_settings',
    ],
    'final_hashes':current,
    'all14_product_source_hashes_match_69_pass_run':True,
    'ledger_unchanged':True,
    'test_formatting_ast_equivalent':formatting,
    'guardrails':'No app/entry/Vault source edit; no ledger change; no git, HANDOFF or sync mutation by this agent; no Linux stubs/skips and no native class split.',
    'remaining':'Coordinated Linux validation plus root/R12 owner full-check-route integration and architecture review. This does not claim R12 or full MV7 acceptance.'
}
(OUT/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({'distinct_passed':len(passed),'product_sources_unchanged':True,'ledger_unchanged':True,'result':str(OUT/'result.json')}))
