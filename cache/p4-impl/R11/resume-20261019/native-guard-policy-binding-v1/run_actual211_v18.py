"""Prepared normal actual7 focus; execute only after closed root-approved adoption."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import time

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
HEAD = 'd992815e0e42584877b8340641d2de131c0c9d38'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()


def main():
    adoption_path = HERE/'actual-adoption-seven-v18.json'
    adoption = json.loads(adoption_path.read_text())
    bundle_path = HERE/'candidate-bundle-v18-pinned.json'
    assert sha(bundle_path) == adoption['bundle_sha256'] == '4542605c6c5399f638c8f5d4dc8f15a47f9344a6dd24f45c8da039cee2299328'
    bundle = json.loads(bundle_path.read_text())
    assert len(adoption['adopted_paths']) == len(bundle['paths']) == 7
    assert git('rev-parse','HEAD') == git('rev-parse','origin/main') == HEAD == adoption['published_claim_head']
    pins = adoption['actual_expected969_pins']
    assert len(pins) == 969 and all(sha(ROOT/name) == digest for name,digest in pins.items())
    assert all(sha(Path(name)) == digest for name,digest in adoption['shared_memory_pins'].items())
    extras = adoption['ignored_extra_file_pins_hash_only_no_config_content']
    inventory = runpy.run_path(str(HERE.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
    assert inventory() == set(pins)|set(extras) and len(inventory()) == 970
    assert all(sha(ROOT/name) == digest for name,digest in extras.items())
    existing = {name for name,row in bundle['paths'].items() if row['actual_preimage_sha256'] is not None}
    added = set(bundle['paths'])-existing
    assert len(existing) == 6 and len(added) == 1
    assert set(git('diff','--name-only').splitlines()) == existing
    assert git('diff','--cached','--name-only') == ''
    assert set(git('ls-files','--others','--exclude-standard').splitlines()) == added
    tracked = set(filter(None,subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')))
    assert len(tracked) == 968 and tracked|added == set(pins)
    assert json.loads(subprocess.check_output(['docker','image','inspect','--format','{{json .Id}}',IMAGE],cwd=ROOT)) == IMAGE
    status = git('status','--porcelain')
    before_path = HERE/'actual211-before-v18.json'
    assert not before_path.exists()
    before = {'head':HEAD,'origin':HEAD,'status':status,'pins':pins,
        'shared_memory_pins':adoption['shared_memory_pins'],
        'ignored_extra_file_pins_hash_only_no_config_content':extras,'expected_snapshot_inventory':970,
        'bundle_sha256':sha(bundle_path),'adoption_sha256':sha(adoption_path),
        'expected_passes':211,'label':'R11-GUARD-BINDING-ACTUAL211',
        'scope':'Actual seven adopted paths focus, no component/whole/R11 acceptance yet'}
    before_path.write_text(json.dumps(before,indent=2)+'\n')
    tests = [
        'tests/unit/ctl/test_native_guard_policy_binding.py',
        'tests/unit/ctl/test_native_risk_policy_binding.py',
        'tests/unit/ctl/test_paper_fee_wiring.py',
        'tests/unit/ctl/test_native_risk_config_source.py',
        'tests/unit/ctl/test_stage_a_wiring.py',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_publication_after_guard_prepare_preserves_the_winner_and_refuses_rebase',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_before_guard_cas_preserves_the_winner',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_after_activation_keeps_guard_current',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_current_financial_and_config_changes_fail_closed_without_erasing_history',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_historical_duplicate_and_sticky_close_use_no_current_source_or_factory',
    ]
    command = ['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest',
        '--label',before['label'],'--leg','B','--','--tb=line',*tests]
    started = time.monotonic()
    with (HERE/'actual211-host-v18.stdout.txt').open('x') as output, (HERE/'actual211-host-v18.stderr.txt').open('x') as errors:
        done = subprocess.run(command,cwd=ROOT,stdout=output,stderr=errors)
    result = {'exit':done.returncode,'seconds':round(time.monotonic()-started,3),
        'command':command,'freeze_sha256':sha(before_path),
        'actual969_exact_before_after':all(sha(ROOT/name) == digest for name,digest in pins.items()),
        'same_existing_memory2_exact_before_after':all(sha(Path(name)) == digest for name,digest in before['shared_memory_pins'].items()),
        'snapshot_inventory970_exact_after':inventory() == set(pins)|set(extras) and len(inventory()) == 970,
        'hash_only_ignored_extra_exact_after':all(sha(ROOT/name) == digest for name,digest in extras.items()),
        'head_origin_status_unchanged':git('rev-parse','HEAD') == git('rev-parse','origin/main') == HEAD and git('status','--porcelain') == status,
        'tb_line_rationale':'Existing configured-source repr OOM evidence; presentation only, no assertion/filter/resource/ledger relaxation. No maxfail/deselection. Whole gate still uses its original defaults.',
        'raw_audit_required_before_acceptance':True,'whole_gate_or_full_R11_acceptance':False}
    out = HERE/'actual211-host-v18-result.json'
    assert not out.exists()
    out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'receipt':str(out),'sha256':sha(out),**result}))
    print((HERE/'actual211-host-v18.stdout.txt').read_text()[-4000:])
    print((HERE/'actual211-host-v18.stderr.txt').read_text()[-1500:])
    raise SystemExit(done.returncode)


if __name__ == '__main__':
    main()
