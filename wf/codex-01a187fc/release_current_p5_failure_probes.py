from pathlib import Path
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
cost = json.loads((Q / 'call-only-cost-probe-v1/r3/current-pregate/RESULT.json').read_bytes())
http = json.loads((Q / 'http-cleanup-676-v1/current-pregate/RESULT.json').read_bytes())
assert all(p['exit'] == 0 and p['included_RAW_and_all_metadata_before_after_exact'] and p['physical_included_count'] == 2563 and len(p['actual_affected_paths']) == 207 for p in (cost, http))
for name, value in [('ROOT_CALL_COST_SELECTORS.json', ['tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_call_cost_diagnostic']), ('ROOT_HTTP_BASELINE_SELECTORS.json', ['tests/contract/transport/test_lifecycle.py::test_httpx2_real_connection_is_retired_before_request_completion'])]:
    p = Q / name
    assert not p.exists()
    p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'RootNOWcurrentDEFAULTPG ownrun-paper-cost-a80-pg/public2563+metadata2564/protectedUNQUALIFIED; ONLYnewdiagnostic native afterqualification/nooriginalcase/22replay.'
assert text.count(old) == 1
text = text.replace(old, 'Currenta80DEFAULTPG TERMINAL0/CLEAN/public2563RAW+2564metadataheld/protectedUNQUALIFIED/207actualToolpaths. RootRELEASES ONLYnewcall-costdiagnostic FIRSTnative DIAG-PAPER-CALLCOST-A80-ARM-A OWNrun-paper-callcost-a80-arm/canonical845diagnostic/officialrouter-pytest; PAGE7compileguardbeforecourier, all14actualmasks/COST3=5/global0/enabledTrue/prefixoverheadUNQUALIFIED mustbeobserved, no original676case/22replay or causalgrant.', 1)
old = 'RootNOWcurrentDEFAULTPG ownrun-http-cleanup-d10-pg thenBASELINEonly3literalcases, no productrepairbeforeactualRED/measurement.'
assert text.count(old) == 1
text = text.replace(old, 'Currentd10DEFAULTPG TERMINAL0/CLEAN/public2563RAW+2564metadataheld/protectedUNQUALIFIED/207actualToolpaths. RootRELEASES BASELINEonly3literalcases DIAG-HTTP-HANDOFF-D10-X86-A OWNrun-http-handoff-d10-x86 viaofficial845diagnostic/localA whileindependentnativecall-cost runs. Productstill676EXACT; preserveactualRED/control/outcome andno productrepair/PAPERcausalitybeforeactualmeasurement.', 1)
lines = text.splitlines(keepends=True)
states = {
 'P5 PRICE native target integration': 'a80 defaultPG0/CLEAN/public2563RAW+metadata2564held/protectedUNQUALIFIED. ONLYnewcall-costdiagnostic native released ownrun-paper-callcost-a80-arm/existingobserver3Code5/global0/prefixUNQUALIFIED; no oldcase/22replay. Actual6761F1E/e477/3x499PUBLISHED/readinessloopfail retained, sourceunchanged/full5OPEN.',
 'P5 native HTTP cancellation cleanup': 'd10defaultPG0/CLEAN/public2563RAW+metadata2564held/protectedUNQUALIFIED. CausalBASELINEONLY3localA cases released ownrun-http-handoff-d10-x86/product676EXACT; actualcallerCancel/deadline/healthy outcomes pending. No dependency/productfix/PAPER676causalclaim before realresult; UIDsourceheld.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / win-naji | {state} |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run failure-specific paper cost and genuine HTTP cleanup baseline probes'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
