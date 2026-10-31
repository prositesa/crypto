from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=ROOT/'.cache/p6-full-closure/p0-native-router-kit-20261031/receipt-parent-repair-v2';FROZEN=ROOT/'.cache/p6-p0-receipt2'
ready=json.loads((HERE/'READY.json').read_text(encoding='utf-8'));manifest=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8'))
assert manifest['head']=='f30da7b874f8ac7187d85ee82073ffc043d40da9'
for n,pin in ready['source_pins'].items():assert hashlib.sha256((FROZEN/'source'/n).read_bytes()).hexdigest()==pin,n
selection=json.loads((HERE/'selectors.json').read_text(encoding='utf-8'));selectors=[x['selector'] for x in selection['selectors']]+selection['additional_concretely_affected_old']
(HERE/'parent-native-selection.json').write_text(json.dumps(dict(source=manifest['head'],selectors=selectors,scope='actual failed1+new5+concretely affected3, no full55 replay',phase_closed=False),indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B',str(ROOT/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(FROZEN),'P6-P0-PARENT-FAILED-NEW-AFFECTED9','B',*selectors],check=True)
