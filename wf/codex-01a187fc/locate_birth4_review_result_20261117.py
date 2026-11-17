from pathlib import Path
import json,hashlib
R=Path('C:/Users/NSDAA/CRYPTO');j=json.loads((R/'.cache/p5-candle-r8-failed2-type/JOB.json').read_bytes());p=Path(j['shadows']['src/trader/marketdata/candle_store.py']['original_delivery_path']);C=next(p for p in p.parents if p.name=='clock-publication-remedy-v1');O=C/'genuine-native-paper-default-factory-r17-v1/default-bootstrap-b3-v1';O=Path(str(O) if str(O).startswith('\\\\?\\') else '\\\\?\\'+str(O))
found=list(O.rglob('independent-integrated-birth4-review-r2/RESULT.json'));assert len(found)==1
p=found[0];b=p.read_bytes();assert hashlib.sha256(b).hexdigest()=='ab046284562b12bcdec8600c6b44a9ece23bb7123a0b34487a287105908f8cb4';print(str(p))
