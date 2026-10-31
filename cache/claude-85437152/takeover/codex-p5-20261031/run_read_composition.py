from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO'); PACK=Path(__file__).resolve().parent/'e17-read-service-composition-20261031'; FROZEN=ROOT/'.cache/p5-read-compose1'; SOURCE=FROZEN/'source'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8')); assert manifest['head']=='4188c051404ea3316737cf05861467261d3f65cf' and manifest['file_count']==2029
ready=json.loads((PACK/'READY.json').read_text(encoding='utf-8'));inputs=json.loads((PACK/'inputs.json').read_text(encoding='utf-8'))
for name,pin in ready['source_pins'].items():assert sha(SOURCE/name)==pin,name
for name,pin in inputs['readonly_dependency_pins'].items():assert sha(SOURCE/name)==pin,name
old=json.loads((PACK/'affected-old-selectors.json').read_text(encoding='utf-8'))['selectors']
architecture=sorted(p.relative_to(SOURCE).as_posix() for p in (SOURCE/'tests/architecture').glob('test_*.py'))
assert len(architecture)==11
selectors=['tests/unit/service/test_admin_composition.py',*[item['selector'] for item in old],*architecture]
(PACK/'parent-native-selectors.json').write_text(json.dumps(dict(source=manifest['head'],source5_and_readonly16_held=True,selectors=selectors,scope='FIRST new22 + seven actually affected old functions + eleven architecture modules; original Reads37 and repaired order1 not replayed.'),indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B',str(ROOT/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(FROZEN),'P5-READ-COMPOSITION-FIRST22-AFFECTED','B',*selectors],check=True)
