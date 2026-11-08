from pathlib import Path
import hashlib
import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')
root = Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261108/artifact')
destination = root / 'claude-linux-arm64'
expected_size = 250798072
expected_hash = '24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0'
url = 'https://downloads.claude.ai/claude-code-releases/2.1.292/linux-arm64/claude'
if not destination.exists():
    temporary = destination.with_suffix('.partial')
    digest = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(url, timeout=60) as source, temporary.open('xb') as output:
        while block := source.read(1024 * 1024):
            total += len(block)
            if total > expected_size:
                raise ValueError('ARTIFACT_SIZE')
            digest.update(block)
            output.write(block)
    if total != expected_size or digest.hexdigest() != expected_hash:
        raise ValueError('ARTIFACT_PIN')
    temporary.rename(destination)
with destination.open('rb') as source:
    digest = hashlib.file_digest(source, 'sha256').hexdigest()
if destination.stat().st_size != expected_size or digest != expected_hash:
    raise ValueError('ARTIFACT_PIN')
report = {
    'status': 'APPROVED_VENDOR_BYTES_DOWNLOADED_NO_EXECUTION',
    'source_url': url,
    'version': '2.1.292',
    'bytes': expected_size,
    'sha256': digest,
    'manifest_sha256': hashlib.sha256((root / 'manifest.json').read_bytes()).hexdigest(),
    'approval': 'existing readme-answers AI tool downloads approved / .cache/ai-tools/install-ai-tools.sh lines68-79',
    'executed': False,
    'installed': False,
    'production_or_credentials_read': False,
    'large_binary_sync_filter': 'retained canonical-local under existing25MiB limit; no override',
}
(root / 'download.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report))
