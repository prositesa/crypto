"""Pure source preparation: preserve drafts and reject dangling worker links."""
import ast
import hashlib
import json
from pathlib import Path
import shutil

root=Path(__file__).resolve().parent
draft=root/"v6-read-helpers-draft-01a16039"
draft.mkdir()
names=("read_router_v6_startup_01a16039.py","read_v6_terminal_identity_01a16039.py")
for name in (*names,"v6-startup-read-helpers-preparation-01a16039.json"):
    shutil.copyfile(root/name,draft/name)
path=root/names[1]
source=path.read_text(encoding="utf-8")
node=next(n for n in ast.parse(source).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="REMOTE" for t in n.targets))
remote=ast.literal_eval(node.value)
old='if (d/"worker.json").exists():'
new='if (d/"worker.json").exists() or (d/"worker.json").is_symlink():'
assert remote.count(old)==1
remote=remote.replace(old,new)
ast.parse(remote)
lines=source.splitlines(keepends=True)
lines[node.lineno-1:node.end_lineno]=["REMOTE = "+repr(remote)+"\n"]
source="".join(lines)
ast.parse(source)
path.write_text(source,encoding="utf-8",newline="\n")
report={"status":"CACHE_READERS_READY_ROOT_EXECUTION_ONLY","helpers":[],"remote_status_seconds":5,"remote_identity_seconds":5,"local_transport_seconds":35,"combined_captured_output_bytes":32768,"overflow_sentinel_bytes":1,"source_sha256":"6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f","draft_preservation":"v6-read-helpers-draft-01a16039; only terminal helper changed to ensure a dangling worker symlink is opened with O_NOFOLLOW and refused rather than reported absent","execution_performed":False,"SSH_router_commands":0,"local_tests_or_candidate_checks_repeated":False,"scope":"Prepared source parsed only. Remote timeout wraps each known read-only interpreter. Source/known job records and old v1/v5 pins only; no start/vendor/account commands. Identity helper reports terminal common identity/closed summary/hash; full result-schema validation belongs to the separate pinned status reader. Old/native PID metadata is never inspected. Local SSH stderr text is never persisted."}
for name in names:
    data=(root/name).read_bytes()
    ast.parse(data)
    report["helpers"].append({"path":name,"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)})
out=root/"v6-startup-read-helpers-final-01a16039.json"
with out.open("x",encoding="utf-8",newline="\n") as stream:
    stream.write(json.dumps(report,indent=2,sort_keys=True)+"\n")
print(json.dumps({"final_receipt":out.name,"sha256":hashlib.sha256(out.read_bytes()).hexdigest(),**report},sort_keys=True))
