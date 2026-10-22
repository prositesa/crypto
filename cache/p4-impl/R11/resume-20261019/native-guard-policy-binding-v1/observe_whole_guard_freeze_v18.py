"""Observe only the published whole source freeze; never read partial whole logs."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import stat
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
PRUNE = {'.git', '.venv', '.cache', '_wf', '.pytest_cache', '.hypothesis', '.import_linter_cache', '__pycache__', '.mypy_cache', '.ruff_cache'}


def inventory():
    paths = set()
    for directory, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in PRUNE]
        for name in names:
            p = Path(directory) / name
            assert stat.S_ISREG(p.lstat().st_mode)
            paths.add(p.relative_to(ROOT).as_posix())
    return paths


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--freeze-sha256', required=True)
    args = parser.parse_args()
    freeze_path = HERE / 'whole-before-01a16039.json'
    assert sha(freeze_path) == args.freeze_sha256
    freeze = json.loads(freeze_path.read_text())
    pins = freeze['pins']
    ignored = freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert sha(HERE / 'run_whole_gate_01a16039.py') == '4af9a329fc4d79aea7c24a72918dfc1831f2bf0982a58c017f8d266155e9289d'
    assert len(pins) == 969 and set(ignored) == {'.claude/settings.local.json'}
    assert inventory() == set(pins) | set(ignored)
    assert all(sha(ROOT / p) == value for p, value in pins.items())
    assert all(sha(ROOT / p) == value for p, value in ignored.items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head'] and git('status', '--porcelain') == ''
    result = {'schema': 'guard-binding-whole-independent-preterminal-source-observation-v1', 'freeze_sha256': sha(freeze_path), 'freeze_mtime_ns': freeze_path.stat().st_mtime_ns, 'head': freeze['head'], 'origin': freeze['head'], 'source969_same_existing_memory2_exact_now': True, 'snapshot_inventory970_exact_now': True, 'extra_file': 'Existing ignored project app setting; hash-only read, no content inspection/copy/display or source authority', 'host_driver_sha256': sha(HERE / 'run_whole_gate_01a16039.py'), 'root_reported_synchronous_normal_host_barrier': True, 'independent_process_or_Docker_daemon_telemetry_claimed': False, 'partial_raw_read_or_acceptance': False}
    out = HERE / 'whole-independent-preterminal-source-observation-v1.json'
    assert not out.exists()
    out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'source969_same2_and_inventory970_exact': True, 'partial_raw_read': False}))


if __name__ == '__main__':
    main()
