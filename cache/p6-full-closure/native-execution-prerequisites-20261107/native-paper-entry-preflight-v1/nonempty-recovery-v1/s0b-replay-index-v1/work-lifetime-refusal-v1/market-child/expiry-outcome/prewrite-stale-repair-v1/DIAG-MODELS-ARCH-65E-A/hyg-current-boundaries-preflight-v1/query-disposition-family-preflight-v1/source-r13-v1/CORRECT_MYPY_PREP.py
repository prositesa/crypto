from pathlib import Path
import json
E=Path(__file__).parent;p=E/'PREPARE_MYPY1.py'
(E/'PREPARE_MYPY1_FIRST.py').write_bytes(p.read_bytes())
(E/'MYPY_PREPARATION_FAILURE1.json').write_text(json.dumps({'status':'PREPARATION_ONLY_PATH_FAILURE_NO_MYPY_LAUNCHED','cause':'Sibling template is under E.parents[1], not E.parents[2]. First named script aborted before RUN_MYPY1/source/result writes. No fallback or source change.'},indent=2)+'\n',encoding='utf-8')
t=p.read_text(encoding='utf-8').replace("old=E.parents[2]/'source-remedy-clock-r12-v1'/'RUN_MYPY1.py'","old=E.parents[1]/'source-remedy-clock-r12-v1'/'RUN_MYPY1.py'");p.write_text(t,encoding='utf-8')
