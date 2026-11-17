from pathlib import Path
import hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO')
j=json.loads((R/'.cache/p5-candle-r8-failed2-type/JOB.json').read_bytes());p=Path(j['shadows']['src/trader/marketdata/candle_store.py']['original_delivery_path']);C=next(p for p in p.parents if p.name=='clock-publication-remedy-v1')
p=C/'genuine-native-paper-default-factory-r17-v1/default-bootstrap-b3-v1/genuine-service-birth-producer-proposal-v3/PROPOSAL.json'
p=Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p))
b=p.read_bytes();assert hashlib.sha256(b).hexdigest()=='6d53f9699c15848d3ffb6273380678393e8c232f45e6a360ef010202d4115705';print(b.decode('utf-8'))
