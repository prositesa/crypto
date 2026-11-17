from pathlib import Path
import json,hashlib
R=Path('C:/Users/NSDAA/CRYPTO')
j=json.loads((R/'.cache/p5-candle-r8-failed2-type/JOB.json').read_bytes())
p=Path(j['shadows']['src/trader/marketdata/candle_store.py']['original_delivery_path'])
C=next(p for p in p.parents if p.name=='clock-publication-remedy-v1')
G=C/'genuine-quote-statistics-producer-r14-v1/default-native-primary-market-execution-a-v1'
xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p))
refs=[('final-r6/TYPING_R6.patch','d0d5c7cc9e0090774e650068325aff303b8a365a660d5b0b592e87e30d28eb76'),('final-r6/SOURCE_PROJECTION.json','1f888da65bb4fdf602c9e74a72b63a9508168fc8232002e3381a694a39685f02'),('restart-gap-readonly-proposal-r6/PROPOSAL.json','62a67b896168b4dff3710b4cba1a1631d4bc9decdfabcf3e5b6fa3f8e6fc4c28')]
for n,h in refs:
    b=xp(G/n).read_bytes();assert hashlib.sha256(b).hexdigest()==h
    print(n,flush=True)
    print(b.decode('utf-8'),flush=True)
