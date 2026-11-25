import json
import subprocess
from pathlib import Path

area = Path(__file__).resolve().parent
result = subprocess.run(['gh', 'pr', 'view', '204', '--repo', 'prositesa/crypto', '--json', 'body'], check=True, capture_output=True, text=True, encoding='utf-8')
body = json.loads(result.stdout)['body']
old = 'Cleanup is UNCONFIRMED, so test2 namespace/staging/frozen remain held. Source3 bounded diagnostic repair and case-specific public-metadata preparation are authorized; no retry, next composed case or manual cleanup.'
new = 'That old737/280 custody was subsequently retired through the reviewed official disposition: fresh own-case witness, original 2s budget, 1663 confirmed non-marker removals/79 directory syncs, namespace absent; archive60fd8d33/parentc3010bd9. Its official owned frozen cleanup is proven36194b18. The original failure remains INFRA and its internal cause remains UNKNOWN.'
assert old in body
body = body.replace(old, new, 1)
anchor = '- Genuine approved gzip materialized'
assert anchor in body
paragraph = '- The next original real-TTL case on exact e919/test2 is TERMINAL INFRA/UNQUALIFIED: receipt3/source clean unchanged at12:50:08Z, original archive396faf62 with15 verified members/parent7d4a940e. Actual bounded child diagnostics identify attestd PermissionError13 at CredentialAudit.__enter__:260 opening inherited cwd after UID drop. Real900s never started. New run773 custody is cleanupUNCONFIRMED and held; no old280 facts or decisions transfer despite inode reuse. Explicit P6 RELEASE3 authorizes only worker cwd slash, dependent fixture source pin, and a real Linux causal regression; the same sole writer claims b3aeebbf8c before source and the same integrated review remains required. Current-case metadata preparation proceeds separately before reviewed disposition. No next native case or phase acceptance is claimed.\n'
assert paragraph not in body
body = body.replace(anchor, paragraph + anchor, 1)
body = body.replace('test2 is held after the native startup failure, with no retry until verified disposition.', 'test2 is held on new e919/run773 after its actual cwd startup failure, with no retry until verified disposition.')
path = area / 'PR204_TERMINAL_E919_BODY.md'
assert not path.exists()
path.write_text(body, encoding='utf-8', newline='\n')
subprocess.run(['gh', 'pr', 'edit', '204', '--repo', 'prositesa/crypto', '--body-file', str(path)], check=True)
