"""First checks of the finite native-operation draft; not a frozen candidate."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
text = (HERE / 'static_cache_v6.py').read_text(encoding='utf-8').replace('candidates-v6', 'candidates-v10')
target = HERE / 'static_cache_v10.py'
assert not target.exists()
target.write_bytes(text.encode())
