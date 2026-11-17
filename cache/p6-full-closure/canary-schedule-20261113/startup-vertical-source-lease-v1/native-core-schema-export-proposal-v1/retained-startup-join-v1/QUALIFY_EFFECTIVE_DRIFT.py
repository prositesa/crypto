from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,difflib
R=Path('C:/Users/NSDAA/CRYPTO');J=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/retained-startup-join-v1';O=J/'author-v1/effective-current';O.mkdir()
old=(J/'metadata-before/effective/docs/spec/readme-answers.md').read_bytes();new=(R/'docs/spec/readme-answers.md').read_bytes();(O/'readme-answers.md').write_bytes(new)
diff=''.join(difflib.unified_diff(old.decode('utf-8').splitlines(keepends=True),new.decode('utf-8').splitlines(keepends=True),fromfile='preflight',tofile='current'));(O/'readme.diff').write_text(diff,encoding='utf-8')
out={'at':datetime.now(timezone.utc).isoformat(),'before_sha256':hashlib.sha256(old).hexdigest(),'after_sha256':hashlib.sha256(new).hexdigest(),'diff_sha256':hashlib.sha256(diff.encode('utf-8')).hexdigest()};(O/'PINS.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2));print(diff)
