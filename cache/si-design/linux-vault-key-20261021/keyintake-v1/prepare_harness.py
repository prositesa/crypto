"""Reuse the proven cache-only harness; add exact intake-module import provenance."""
from pathlib import Path
import shutil

here=Path(__file__).resolve().parent
for name in ['run_inner.py','run_linux.py','pytest.ini']:
    shutil.copyfile(here.parent/'secret-masker-v1'/name,here/name)
path=here/'run_inner.py'
text=path.read_text()
before="['errors','secret_scan','secret','scrub']"
after="['errors','secret_scan','secret','scrub','vaultkey']"
assert text.count(before)==1
path.write_text(text.replace(before,after))
