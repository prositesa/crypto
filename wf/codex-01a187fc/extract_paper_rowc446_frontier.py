"""Read only the already terminal public diagnostic; no product import or new run."""
from pathlib import Path
import ast
import hashlib
import json
import re

R=Path('C:/Users/NSDAA/CRYPTO')
N=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/DIAG-PAPER-ROWC446-ARM-A'
assert N.is_relative_to(R)
N=Path('//?/' + N.as_posix())
result=N/'ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(result.read_bytes()).hexdigest()=='78617903f8e2645a36a5302687e19cab01e0f3dcfcba1be686f391e9a0463c4e'
raw=(N/'actual-results/router-pytest-A.log').read_bytes()
lines=raw.decode('utf-8').splitlines()
fail=[line for line in lines if 'E ' in line and 'Failed: actual native history/quality unavailable;' in line]
assert len(fail)==1,len(fail)
line=fail[0]
matches=list(re.finditer(r'; ([A-Za-z][A-Za-z0-9_]*)=',line))
fields={}
for i,match in enumerate(matches):
    value=line[match.end():matches[i+1].start() if i+1<len(matches) else len(line)]
    try:
        value=ast.literal_eval(value)
    except (ValueError,SyntaxError):
        pass
    fields[match.group(1)]=value
p=N/'ROOT_ACTUAL_FRONTIER.json'
assert not p.exists()
d={'result_sha256':hashlib.sha256(result.read_bytes()).hexdigest(),
   'raw_log_sha256':hashlib.sha256(raw).hexdigest(),'failure_line_sha256':hashlib.sha256(line.encode('utf-8')).hexdigest(),
   'fields':fields,'limits':'Exact parsed DATA only; no inferred sole cause, performance improvement, primary/fill/default/phase acceptance'}
p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print('FRONTIER_SHA256',hashlib.sha256(p.read_bytes()).hexdigest())
for name,value in fields.items():
    encoded=json.dumps(value,ensure_ascii=False)
    print(name,encoded[:450], 'DISPLAY_TRUNCATED' if len(encoded)>450 else '')
print('EXCEPTION_GROUPS', [line.strip()[:250] for line in lines if 'Error:' in line and ('RuntimeError:' in line or 'ExceptionGroup:' in line)][:12])
