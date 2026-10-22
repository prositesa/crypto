"""Prepare canonical statics and rerun only the2 observed child-import failures."""
from pathlib import Path

here = Path(__file__).resolve().parent
old = here/'check_import_runtime_v20_statics.py'
text = old.read_text(encoding='utf-8')
assert text.count("/'import-runtime-v20'") == 1
target = here/'check_import_runtime_v21_statics.py'
assert not target.exists()
target.write_text(text.replace("/'import-runtime-v20'", "/'import-runtime-v21'"),encoding='utf-8')
for name in ('run_cache9_linux.py','run_cache9_host.py'):
    text = (here/'import-runtime-v20'/name).read_text(encoding='utf-8')
    text = text.replace('import-runtime-v20','import-runtime-v21').replace('cache9','repair2').replace('CACHE9','REPAIR2')
    text = text.replace('e8ab981479cc744225e8eafdda09fbee41b47ece603ccc1f9b501f1c3bff2b22','da46278d4aff1aeeb3c5255ecf9838afcdac753c281dab37bf990b1b4c7a6591')
    if name.endswith('linux.py'):
        start = text.index('tests = [\n')
        stop = text.index('\ncommand = ',start)
        text = text[:start]+'''tests = [
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_early_metadata_preseed_stops_real_owner_before_donor_call',
    'tests/unit/ctl/test_native_guard_policy_binding.py::test_first_concurrent_paper_and_simulation_owners_share_original_metadata',
]
'''+text[stop:]
        assert text.count("'expected_cases':9") == 1
        text = text.replace("'expected_cases':9", "'expected_cases':2")
    target = here/'import-runtime-v21'/name.replace('cache9','repair2')
    assert not target.exists()
    target.write_text(text,encoding='utf-8')
    compile(text,str(target),'exec')
print('Prepared only canonical statics and repaired2 checks; no runtime or actual edits.')
