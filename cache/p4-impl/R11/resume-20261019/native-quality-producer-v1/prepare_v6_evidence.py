"""Disjoint check/freeze scripts for the new source epoch."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
text = (HERE / 'static_cache_v5.py').read_text(encoding='utf-8').replace('candidates-v5', 'candidates-v6')
target = HERE / 'static_cache_v6.py'
assert not target.exists()
target.write_bytes(text.encode())
text = (HERE / 'freeze_v5_bundle.py').read_text(encoding='utf-8')
text = text.replace('candidates-v5', 'candidates-v6').replace('quality-before-root-guard21-v5.json', 'quality-before-root-guard21-v6.json')
text = text.replace('candidate-v5-original-AST-proof.json', 'candidate-v6-original-AST-proof.json')
text = text.replace('candidate-bundle-v5-pinned.json', 'candidate-bundle-v6-pinned.json')
text = text.replace('static-v5-final', 'static-v6-final').replace('mypy-v5-final', 'mypy-v6-final')
text = text.replace('2c60f302057233557032ed53651d1e42e0efdddd94', '2c60f302057233557032ed53651d1e42e0efdd94')
text = text.replace("'probe2_runtime_belongs_to_v3_only': True,", "'probe2_runtime_belongs_to_v3_only': True, 'v5_matrix45_remains_RED44_and_1': True,")
target = HERE / 'freeze_v6_bundle.py'
assert not target.exists()
target.write_bytes(text.encode())
