"""Review selected publication debt and preserve exact HF newline reconstruction metadata."""
import collections
import hashlib
import json
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
hashraw = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda p: json.loads(p.read_bytes())
pp = H / 'selected-facts-held-duration-publication-worker-v1.json'
rp = H / 'selected-facts-held-duration-missing18-reconstruction-v1.json'
assert sha(pp) == 'ebf18dfd0ac9eefe13df7bb8c7b2f46eb2537430fc7f7f6afc6a02535a34b9f9'
assert sha(rp) == '6e3f7d5361a1d4459b3cb89038d41a481c0a7487f32035e750347cb3c8ee6167'
p, recovery = read(pp), read(rp)
assert sha(ROOT / p['manifest_path']) == p['manifest_sha256'] == 'c6c914dc7b60f88089bd7b72aaa2e2cb9624a47b94eb2ddc843b636b9f232ea0'
assert len(p['rows']) == p['selected_unique_count'] == 1913
assert dict(collections.Counter(row['status'] for row in p['rows'])) == p['counts'] == {'RAW_DIFFERENT': 1, 'RAW_EXACT': 1894, 'REMOTE_MISSING_AT_PINNED_REF': 18}
for row in p['rows']:
    path = Path(row['local_path'])
    if not path.is_absolute(): path = ROOT / path
    assert sha(path) == row['expected_sha256'] == row['local_sha256']
missing = {row['local_path']: row['expected_sha256'] for row in p['rows'] if row['status'] == 'REMOTE_MISSING_AT_PINNED_REF'}
assert len(recovery['rows']) == 18
assert {r['cache_duplicate_path']: r['cache_duplicate_sha256'] for r in recovery['rows']} == missing
assert all(r['raw_exact'] and r['git_blob_sha256'] == r['cache_duplicate_sha256'] and r['reconstruction_commit'] == 'ab15454a1b8ee8cf7cf2718aa0108f1792333c20' for r in recovery['rows'])
subprocess.run(['git', 'merge-base', '--is-ancestor', recovery['root_selected_original_commit'], p['pinned_origin_main']], cwd=ROOT, check=True, capture_output=True)
diff = [row for row in p['rows'] if row['status'] == 'RAW_DIFFERENT']
assert len(diff) == 1 and diff[0]['local_path'] == 'docs/HANDOFF.md'
raw = (ROOT / 'docs/HANDOFF.md').read_bytes()
canonical = subprocess.check_output(['git', 'cat-file', 'blob', p['pinned_main'] + ':docs/HANDOFF.md'], cwd=ROOT)
assert hashraw(raw) == diff[0]['expected_sha256'] and hashraw(canonical) == diff[0]['remote_sha256']
offsets = []; clean = bytearray(); i = 0
while i < len(raw):
    if raw[i:i+2] == b'\r\n': offsets.append(len(clean)); clean.append(10); i += 2
    else: clean.append(raw[i]); i += 1
assert bytes(clean) == canonical and len(offsets) == 29
reconstructed = bytearray(); positions = set(offsets)
for index, value in enumerate(canonical):
    if index in positions: assert value == 10; reconstructed.append(13)
    reconstructed.append(value)
assert bytes(reconstructed) == raw
newline = H / 'selected-HANDOFF-exact-newline-reconstruction-root-v1.json'; assert not newline.exists()
newline.write_bytes((json.dumps({'status': 'EXACT_RAW_HF_RECONSTRUCTION_METADATA_ONLY_NO_ACTIVE_COPY', 'git_commit': p['pinned_main'], 'git_path': 'docs/HANDOFF.md', 'canonical_blob_sha256': hashraw(canonical), 'original_raw_sha256': hashraw(raw), 'insert_CR_before_these_zero_based_canonical_LF_byte_offsets': offsets, 'in_memory_reconstruction_raw_exact': True, 'actual_HF_or_Git_or_filter_mutation': False, 'meaning': 'Raw HF is not byte-equal to canonical Git LF. This small offset recipe recovers original mixed newlines exactly from the already committed blob, without a replacement handoff file or body copy.'}, indent=2) + '\n').encode())
out = H / 'selected-publication-and-recovery-completed-root-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'ROOT_SELECTED_PUBLICATION_REVIEW_CLOSED_WITH_EXPLICIT_RECOVERY_LOCATORS', 'publication_worker_sha256': sha(pp), 'recovery18_worker_sha256': sha(rp), 'newline_reconstruction_sha256': sha(newline), 'selected1913_local_pins_stable': True, 'selected_raw_published': 1894, 'cache18_not_mirrored_exact_original_bytes_in_existing_Git_main': True, 'HF_raw_diff_canonical_LF_plus29_offsets_exact_reconstruction': True, 'selected1913_original_bytes_recoverable_from_identified_Git_sources_and_metadata': True, 'full_cache_or_all1913_raw_mirrored_claimed': False, 'prior681_997_517_audits_rerun': False, 'config_contents_or_blob_bodies_emitted': False, 'scope': 'Only this selected1913 closure at pinned mainA81/sync25bed. Current whole, unfinished ARM9, new B8/KCF designs and all other cache paths are excluded. No source/HF/SAME2/ref/filter/sync mutation.'}, indent=2) + '\n').encode())
print(json.dumps({'review_sha256': sha(out), 'newline_recipe_sha256': sha(newline), 'selected': 1913, 'raw_published': 1894, 'recovery18': 18, 'HF_raw_difference': 1}))
