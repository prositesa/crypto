"""Read only this released gate's saved logs; partial output has zero acceptance credit."""
from pathlib import Path
import json
ROOT=Path(r"C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/KR6-FOUNDATION-INTEGRATED")
RUN=ROOT/"source/.cache/linux-gate/KR6-FOUNDATION-FINAL/run-0001"
result={"partial_only":True,"terminal_result_exists":(ROOT/"gate-KR6-FOUNDATION-FINAL-result.json").is_file(),"logs":{}}
for name in ("tools.log","pytest-A.log","pytest-B.log"):
    path=RUN/name
    if path.is_file():
        raw=path.read_bytes()
        lines=raw.decode("utf-8",errors="replace").splitlines()
        result["logs"][name]={"bytes":len(raw),"tail":lines[-12:]}
print(json.dumps(result,indent=2,ensure_ascii=True))
