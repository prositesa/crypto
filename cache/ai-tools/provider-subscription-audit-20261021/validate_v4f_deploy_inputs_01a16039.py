"""Exact reviewed public inputs and focused pre-copy tests; never touch accounts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

root = Path(__file__).resolve().parent
expected = {
    'install_verified_dsh.py': 'fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf',
    'test_install_verified_dsh.py': 'e5fbb9733fade0e44c0be576da3ee17af70beed2f91907dd90f4eaf7b3a22eda',
}
for name, digest in expected.items():
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
for mode in ('tests', 'missing-v2', 'full'):
    receipt = json.loads((root / ('installer-v4f-' + mode + '-receipt.json')).read_text())
    assert receipt['exit'] == 0 and receipt['source_test_pins'] == expected
    for name, digest in receipt['raw_sha256'].items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
wheel = root.parent / 'dsh-account-router-20261021/deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl'
assert not wheel.is_symlink() and wheel.is_file() and wheel.stat().st_size == 96833408
digest = hashlib.sha256()
with wheel.open('rb') as stream:
    while block := stream.read(1048576):
        digest.update(block)
assert digest.hexdigest() == '71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78'
result = subprocess.run([sys.executable, '-I', '-S', '-B', str(root / 'test_install_verified_dsh.py')],
                        cwd=root, capture_output=True, timeout=120)
stem = 'v4f-precopy-' + str(time.time_ns())
for suffix, data in (('.stdout', result.stdout), ('.stderr', result.stderr)):
    (root / (stem + suffix)).write_bytes(data)
(root / (stem + '.json')).write_text(json.dumps({
    'exit': result.returncode, 'public_wheel_sha256': digest.hexdigest(),
    'source_test_pins': expected, 'host': sys.platform,
    'stdout': stem + '.stdout', 'stderr': stem + '.stderr',
    'prior_full_Linux_58_and_real_CLI_receipts_exact': True,
}, indent=2) + '\n')
print('Pinned official wheel/source/tests and saved actual Linux receipts verified.')
print(result.stderr.decode(errors='replace')[-450:])
raise SystemExit(result.returncode)
