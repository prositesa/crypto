"""Prepare reviewable actual7 helpers only; do not import or execute them."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
adopter = (HERE / 'adopt_actual7_v14.py').read_text()
adopter = adopter.replace('v14', 'v17').replace('ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300', 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8')
# The source/fixture full-module peer remains v14 because all six files are exact.
adopter = adopter.replace('guard-v17-independent-full-ast-peer-01a16039.json', 'guard-v14-independent-full-ast-peer-01a16039.json')
needle = "    assert sha(HERE / 'guard-v14-independent-full-ast-peer-01a16039.json') == '0409b1c5b90fbd92be31008e0be9d0f3ad63de6e02bd628688beb42c797551c9'\n"
assert adopter.count(needle) == 1
adopter = adopter.replace(needle, needle + "    assert sha(HERE / 'guard-v17-fixture-delta-peer-01a16039.json') == '766880728b3af76d4ec3a3e7e4fd310da0700de2a917ede8d5950adadc85f2ea'\n")
target = HERE / 'adopt_actual7_v17.py'
assert not target.exists()
target.write_text(adopter, encoding='utf-8')

inner = (HERE / 'run_focused211_linux_v14.py').read_text()
inner = inner.replace('prototype-before-d992815e-v1.json', 'actual211-before-v17-v1.json').replace('candidate-bundle-v14-pinned.json', 'candidate-bundle-v17-pinned.json').replace('ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300', 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8').replace('focused211', 'actual211').replace('FOCUSED211', 'ACTUAL211').replace('candidates-v14', 'candidates-v17')
inner = inner.replace("FREEZE_SHA = '00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'", "ADOPTION = HERE / 'actual7-adoption-v17-v1.json'\nFREEZE_SHA = json.loads(ADOPTION.read_text())['actual_freeze_sha256']")
inner = inner.replace("assert len(pins) == 968 and len(bundle['paths']) == 7", "assert len(pins) == 969 and len(bundle['paths']) == 7")
start = inner.index('    expected = dict(pins)')
end = inner.index('    probe_code =', start)
inner = inner[:start] + '''    expected = dict(pins)
    for name, row in bundle['paths'].items():
        assert sha(ROOT / name) == sha(SOURCE / name) == row['candidate_sha256'] == pins[name]
    assert len(expected) == 969
''' + inner[end:]
inner = inner.replace("'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_stage_a_wiring.py'", "'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_config_source.py', 'tests/unit/ctl/test_stage_a_wiring.py'")
inner = inner.replace('readonly_source968_exact_after', 'readonly_source969_exact_after').replace('actual_source_edits_or_adoption_or_gate_acceptance', 'whole_gate_acceptance')
target = HERE / 'run_actual211_linux_v17.py'
assert not target.exists()
target.write_text(inner, encoding='utf-8')

host = (HERE / 'run_focused211_host_v14.py').read_text()
host = host.replace('prototype-before-d992815e-v1.json', 'actual211-before-v17-v1.json').replace('candidate-bundle-v14-pinned.json', 'candidate-bundle-v17-pinned.json').replace('run_focused211_linux_v14.py', 'run_actual211_linux_v17.py').replace('focused211', 'actual211').replace('FOCUSED211', 'ACTUAL211')
host = host.replace("assert sha(FREEZE) == '00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'", "ADOPTION = HERE / 'actual7-adoption-v17-v1.json'\nassert sha(FREEZE) == json.loads(ADOPTION.read_text())['actual_freeze_sha256']")
host = host.replace("assert len(freeze['pins']) == 968", "assert len(freeze['pins']) == 969")
host = host.replace("    assert not meta['git']('status', '--porcelain')", "    assert meta['git']('status', '--porcelain') == freeze['git_status_before_actual_runtime']")
host = host.replace('actual968_same2_inventory969', 'actual969_same2_inventory970').replace('actual_source_edits_adoption_or_fullgate_acceptance', 'fullgate_acceptance')
target = HERE / 'run_actual211_host_v17.py'
assert not target.exists()
target.write_text(host, encoding='utf-8')
