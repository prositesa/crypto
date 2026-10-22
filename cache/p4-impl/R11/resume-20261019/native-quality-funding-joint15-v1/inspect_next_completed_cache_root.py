import json
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/si-design/linux-vault-key-20261021/atomic-writer-v1'
p=json.loads((base/'causal10-completed-packet-01a16039.json').read_bytes())
print('PACKET_KEYS',list(p))
for k,v in p.items():
    if isinstance(v,list):print(k,'list',len(v), 'firstkeys',list(v[0]) if v and isinstance(v[0],dict) else '')
    elif isinstance(v,dict): print(k,'dict',len(v),'keys',list(v)[:12])
    else: print(k,str(v)[:180])
print('EVIDENCE',p['evidence'])
for row in p.get('results',[]): print('VARIANT',row['id'],row.get('actual_first_failure'),row.get('receipt_sha256'))
for filename,needle,width in [('src/trader_domain/venues.py','def require_binance_segment',22),('tests/unit/domain/test_funding_history.py','def test',20),('tests/architecture/test_venue_static.py','def scan_branches',36)]:
    lines=(root/filename).read_text(encoding='utf-8').splitlines()
    i=next(i for i,line in enumerate(lines) if needle in line)
    print('SOURCE',filename,'\n'+'\n'.join(f'{n+1}: {lines[n]}' for n in range(i,min(i+width,len(lines)))))
