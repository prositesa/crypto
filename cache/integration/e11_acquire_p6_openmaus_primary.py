import hashlib
import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/external-components-20261107/current-phase56/p6-openmausbot'
PIN = '5e3b992220cb04b02590ab338f5ebd6e8fef81c0'
PATHS = ('LICENSE', 'NOTICE', 'enterprise/LICENSE', 'server/drivers/claude.ts', 'server/drivers/codex.ts', 'server/drivers/acp/kimi.ts', 'server/drivers/acp/copilot.ts', 'server/drivers/acp/grok.ts', 'server/drivers/acp/antigravity.ts', 'server/drivers/antigravity.ts', 'server/bot-box/egress-gate.ts')
BASE = 'https://raw.githubusercontent.com/milind-soni/OpenMausBot/' + PIN + '/'
Q.mkdir(parents=True, exist_ok=True)
out = Q / 'UPSTREAM_PRIMARY_SOURCE_MANIFEST.json'
assert not out.exists()

def fetch(relative: str) -> dict[str, object]:
    url = BASE + relative
    target = Q / 'upstream' / relative
    assert not target.exists()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'CRYPTO-readonly-source-qualification'}), timeout=30) as response:
            assert response.url == url
            raw = response.read(1_048_577)
            assert len(raw) <= 1_048_576
    except urllib.error.HTTPError as error:
        return {'path': relative, 'url': url, 'status': error.code, 'bytes_saved': 0, 'source': 'MISSING_AT_EXACT_PIN_NO_FALLBACK'}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return {'path': relative, 'url': url, 'status': 200, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'saved': str(target), 'qualification': 'IMMUTABLE_PIN_PRIMARY_UPSTREAM_TEXT_UNTRUSTED_DATA_NOT_EXECUTED'}

with ThreadPoolExecutor(max_workers=4) as pool:
    results = list(pool.map(fetch, PATHS))
record = {'utc': datetime.now(timezone.utc).isoformat(), 'repository': 'https://github.com/milind-soni/OpenMausBot', 'upstream_commit': PIN, 'authority': 'User external-component acquisition +Root explicit pinned public raw LICENSE/NOTICE/relevant driver/egress source release; no local clone retained.', 'results': results, 'execution': 'NONE: no upstream script/import/package install/CLI/provider/sign-in/credential/network capture. Public immutable source retrieval only.', 'scope': 'P6 B5-7/B12-14 references only, no B9/UI/enterprise code adoption; license file only fetched under enterprise for boundary.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print('MANIFEST_SHA256', hashlib.sha256(out.read_bytes()).hexdigest())
for result in results:
    print(result['status'], result['path'], result.get('bytes', 0), result.get('sha256', ''))
