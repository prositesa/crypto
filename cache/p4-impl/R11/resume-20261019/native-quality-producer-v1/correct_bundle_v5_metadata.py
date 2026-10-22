"""Correct only the manually transcribed historical head; preserve first bundle."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
old = HERE / 'candidate-bundle-v5-pinned.json'
base = HERE.parent / 'native-guard-policy-binding-v1/whole-before-01a16039.json'
raw = json.loads(old.read_bytes())
raw['quality_baseline'] = json.loads(base.read_bytes())['head']
raw['supersedes_metadata_only_bundle_sha256'] = hashlib.sha256(old.read_bytes()).hexdigest()
raw['metadata_correction'] = 'Historical baseline head literal only; candidate seven files, AST, statics and current actual freeze unchanged. First bundle remains preserved.'
target = HERE / 'candidate-bundle-v5-pinned2.json'
assert not target.exists()
target.write_bytes((json.dumps(raw, indent=2) + '\n').encode())
print(hashlib.sha256(target.read_bytes()).hexdigest())
