from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent;FROZEN=ROOT/'.cache/si5-echo-remedy1';manifest=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8'));ready=json.loads((HERE/'READY.json').read_text(encoding='utf-8'))
assert manifest['head']=='3fb2456a12eaddf0752cb6fdabe02fb7a9d26f07'
for n,pin in ready['source_pins'].items():assert hashlib.sha256((FROZEN/'source'/n).read_bytes()).hexdigest()==pin,n
selectors=[x['selector'] for x in json.loads((HERE/'selectors.json').read_text(encoding='utf-8'))['selectors']]+json.loads((HERE/'affected-old-selectors.json').read_text(encoding='utf-8'))['selectors']
selectors+=['tests/architecture/test_import_contracts.py','tests/architecture/test_import_contracts_sb.py','tests/architecture/test_ctl_risk_scope.py','tests/unit/ctl/test_market_scope.py']
(HERE/'parent-remedy-native-selection.json').write_text(json.dumps(dict(source=manifest['head'],selectors=selectors,scope='Failed40+new5 and concrete changed auth/inbound normal/refusal/TLS/closedgrammar and import/scope boundaries; no whole phase/gate upgrade'),indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B',str(ROOT/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(FROZEN),'SI5-ECHO-REMEDY45-AFFECTED','B',*selectors],check=True)
