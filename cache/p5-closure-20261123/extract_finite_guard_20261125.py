from pathlib import Path
import json
C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124/guard-finite-current-20261125'
text=(C/'.cache/integration/receipts/DIAG-P5-GUARD-FINITE-9d2d2c-NB.stdout.txt').read_text(encoding='utf-8',errors='replace')
decoder=json.JSONDecoder();marker='CURRENT-GUARD-FINITE ';rows=[];start=0
while (pos:=text.find(marker,start))>=0:
 try: value,end=decoder.raw_decode(text[pos+len(marker):]);rows.append(value);start=pos+len(marker)+end
 except json.JSONDecodeError:start=pos+len(marker)
assert len(rows)==1,len(rows)
p=A/'native-finite-observation.json';assert not p.exists();p.write_text(json.dumps(rows[0],indent=2)+'\n')
print(json.dumps({'path':str(p),'keys':list(rows[0]),'scalar_metadata':{k:v for k,v in rows[0].items() if type(v) in (str,int,float,bool,type(None))}}))
