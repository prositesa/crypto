from pathlib import Path
import json
R=Path('C:/Users/NSDAA/CRYPTO')
P=R/'.claude/worktrees/p5-native-async-publication/tests/hardening/h5/rows/exec.json'
old=P.read_bytes(); rows=json.loads(old)
row=next(x for x in rows if x['id']=='E14R-R12')
needle='return self._released(run, reservation, key, Decimal(0))'
assert row['anchor'].count(needle)==1 and row['replacement']==''
row['anchor']=row['anchor'].replace(needle,'return await self._released(run, reservation, key, Decimal(0))')
assert P.read_bytes()==old
P.write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
