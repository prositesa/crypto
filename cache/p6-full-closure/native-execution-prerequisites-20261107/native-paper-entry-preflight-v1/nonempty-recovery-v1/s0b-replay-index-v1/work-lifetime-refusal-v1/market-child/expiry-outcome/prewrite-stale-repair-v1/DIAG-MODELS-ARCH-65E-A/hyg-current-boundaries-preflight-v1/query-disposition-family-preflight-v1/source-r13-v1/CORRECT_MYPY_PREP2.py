from pathlib import Path
import hashlib,json
E=Path(__file__).parent;p=E/'PREPARE_MYPY1.py'
(E/'PREPARE_MYPY1_SECOND.py').write_bytes(p.read_bytes())
(E/'MYPY_PREPARATION_FAILURE2.json').write_text(json.dumps({'status':'PREPARATION_ONLY_TEMPLATE_BOUNDARY_FAILURE_NO_MYPY_LAUNCHED','cause':'Expected two blank newlines before def sha, actual reused script has one. Script aborted before source/result writes; use actual function boundary.'},indent=2)+'\n',encoding='utf-8')
t=p.read_text(encoding='utf-8').replace("b=t.index('\\n\\ndef sha',a)","b=t.index('def sha',a)").replace("'+t[b:]","'+'\\n\\n'+t[b:]")
p.write_text(t,encoding='utf-8')
