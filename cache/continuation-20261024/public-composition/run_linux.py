"""One focused Linux run of the committed extraction; no mutable checkout or source-root log."""
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).resolve().parent
source = out / 'linux-source'
archive = out / 'linux-source.zip'
assert not source.exists()
source.mkdir()
files = {}
with zipfile.ZipFile(archive) as bundle:
    for info in bundle.infolist():
        name = info.filename
        assert not name.startswith('/') and '..' not in Path(name).parts and '.git' not in Path(name).parts
        if info.is_dir():
            (source / name).mkdir(parents=True, exist_ok=True)
            continue
        data = bundle.read(info)
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        files[name] = hashlib.sha256(data).hexdigest()
assert all(hashlib.sha256((source/name).read_bytes()).hexdigest() == sha for name,sha in files.items())
head = subprocess.check_output(['git','rev-parse','HEAD'], cwd=root, text=True).strip()
assert head.startswith('b043d54b6'), head
targets = [
    'tests/unit/ctl/test_public_composition.py::test_former_composition_roots_reexport_the_same_public_helpers',
    'tests/unit/ctl/test_public_composition.py::test_native_static_positions_are_seeded_by_the_same_native_owner_before_genesis',
    'tests/unit/ctl/test_public_composition.py::test_native_static_positions_reject_non_native_data_before_probe',
    'tests/unit/ctl/test_virtual_account_wiring.py',
    'tests/unit/ctl/test_market_real_wiring.py::test_the_production_hosts_are_the_two_futures_hosts_and_the_two_stream_hosts',
    'tests/unit/ctl/test_market_real_wiring.py::test_the_read_settings_carry_the_time_keys_of_the_registry',
    'tests/unit/ctl/test_market_real_wiring.py::test_every_number_of_the_hub_comes_from_the_registry_and_nowhere_else',
    'tests/unit/ctl/test_market_real_wiring.py::test_original_config_clock_policy_wins_valid_read_difference_without_other_rewrites',
    'tests/unit/ctl/test_market_scope.py::test_the_composition_root_takes_only_hosts_and_helpers_from_public_settings',
    'tests/unit/ctl/test_market_loopback_hub.py',
    'tests/unit/scaffold/test_layout.py::test_section_6_names_every_top_level_directory_and_file_of_the_tree',
]
command = [sys.executable, '-I', str(source/'scripts/linux_gate.py'), 'pytest', '--leg','B',
           '--label','P4-CONT-PUBLIC', '--', *targets]
manifest = {'committed_source':head, 'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
            'files':files, 'command':command}
(out/'linux-source-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
log_path = out/'linux-focused.log'
assert not log_path.exists()
print('Pinned',len(files),'files from',head,'; starting focused Linux B.',flush=True)
with log_path.open('w',encoding='utf-8') as log:
    done = subprocess.run(command, cwd=source, stdout=log, stderr=subprocess.STDOUT)
unchanged = all(hashlib.sha256((source/name).read_bytes()).hexdigest() == sha for name,sha in files.items())
result = {'exit':done.returncode,'source_unchanged':unchanged,'source_commit':head,
          'log_sha256':hashlib.sha256(log_path.read_bytes()).hexdigest()}
(out/'linux-focused-result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result),flush=True)
print(log_path.read_text(encoding='utf-8')[-10000:])
raise SystemExit(done.returncode)
