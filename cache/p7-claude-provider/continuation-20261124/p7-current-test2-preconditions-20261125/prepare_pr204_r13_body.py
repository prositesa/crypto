import json
import subprocess
from pathlib import Path

area = Path(__file__).resolve().parent
before = area / 'PR204_BEFORE_R13.json'
body_path = area / 'PR204_BODY_R13.md'
assert not before.exists() and not body_path.exists()
raw = subprocess.check_output(['gh', 'pr', 'view', '204', '--repo', 'prositesa/crypto', '--json', 'body,headRefOid,title'])
record = json.loads(raw)
assert record['headRefOid'] == 'a1cb79436fd769dce6903fb4f8740fa0e729901f'
body = record['body']
needle = '- Genuine approved gzip materialized'
assert body.count(needle) == 1
addition = '- Reviewed journal simplification exact bb06/basee6da: one private assignment reuses the already validated record. Original bounded PG0 selects B31/A1; x86 AFTER2PASS and same-image old-line mutant1PASS/1 intended final parse-count3vs1 failure preserve actual durable/recovery/corruption checks. The original required file-I/O A1 separately passes2 with clean source/index and owned cleanup. SAME source2 reviewd128 closes0. Clean return c3c43eee returns journal and the new exactc37 test to Phase6 for contextual adoption. Manifest0e4efda3/ZIP8a11d17c (66 byte-verified CRC members), Root final parent4651a2d4. B31 still intersects the eight prepared but unadopted HYG paths; it remains required, with no manual narrowing, whole B+A, native, timing-gain or phase acceptance claim. R6b uses the original scoped review contract; actual current binding and qualifying delivery remain open.\n'
before.write_bytes(raw)
body_path.write_text(body.replace(needle, addition + needle), encoding='utf-8', newline='\n')
print(body_path)
