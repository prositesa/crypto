from pathlib import Path
import sys,json,hashlib,re,xml.etree.ElementTree as ET
root=Path(__file__).resolve().parents[4];here=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from scripts.sync_state import SECRET_PATTERNS,ASSIGNED_SECRET_PATTERNS,_scan_forms,content_reason
p=here/'sync-boundary-windows.xml';raw=p.read_bytes();rows=[]
for fi,form in enumerate(_scan_forms(raw)):
 for label,pattern in (*SECRET_PATTERNS,*ASSIGNED_SECRET_PATTERNS):
  for m in pattern.finditer(form):
   match=m.group();quoted=re.search(rb'''["']([A-Za-z0-9+/=-]{20,})["']$''',match)
   value=quoted.group(1) if quoted else b''
   category='XML testcase attribute' if b'token=' in match.lower() else 'unclassified'
   rows.append({'form':fi,'label':label,'offset':m.start(),'length':len(match),'sha256':hashlib.sha256(match).hexdigest(),'assignedName':match.split(b'=')[0].split(b':')[0].decode('ascii','replace') if label=='secret assignment' else None,'valueBytes':len(value),'lowerHexOnly':bool(value and re.fullmatch(rb'[0-9a-f]+',value)),'category':category})
receipt={'schema':'sync-windows-xml-block-diagnosis-v1','source_sha256':hashlib.sha256(raw).hexdigest(),'reason':content_reason(raw,assignments=True),'matches':rows,'note':'Only pattern metadata and assigned name, no matched value is emitted. Scanner policy unchanged.'}
(here/'sync-boundary-windows-xml-block-diagnosis-safe.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8')
print(json.dumps(receipt))
