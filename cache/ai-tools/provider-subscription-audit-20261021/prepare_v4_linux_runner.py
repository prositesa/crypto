"""Reuse the proven Linux harness, with only candidate/result names changed."""
from pathlib import Path
root=Path(__file__).resolve().parent
source=(root/'run_linux_installer_v3_tests.py').read_text()
source=source.replace('v3','v4')
target=root/'run_linux_installer_v4_tests.py'
assert not target.exists()
target.write_text(source)
print('Prepared frozen-v4 Linux runner; immutable image/isolation unchanged.')
