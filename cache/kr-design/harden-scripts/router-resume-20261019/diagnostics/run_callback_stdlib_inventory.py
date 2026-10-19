"""Fixed two stdlib source inventories through SSH stdin, no benchmark."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import shlex
import subprocess
import time

HERE = Path(__file__).resolve().parent
REMOTE = r'''
import sys
sys.dont_write_bytecode=True
import ast, hashlib, json, sysconfig
from pathlib import Path
rows={}
for rel in ['asyncio/selector_events.py','asyncio/sslproto.py']:
    p=Path(sysconfig.get_path('stdlib'))/rel
    if not p.is_file() or p.stat().st_size>250000:raise ValueError('fixed stdlib input outside bound')
    raw=p.read_bytes();tree=ast.parse(raw)
    limits=[]
    functions=[]
    for n in ast.walk(tree):
        if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='max_size' for t in n.targets):
            try:value=ast.literal_eval(n.value)
            except ValueError:
                value=eval(compile(ast.Expression(n.value),'<stdlib max_size>','eval'),{'__builtins__':{}})
            limits.append({'line':n.lineno,'expression':ast.unparse(n.value),'value':value})
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name=='_do_read__copied':
            calls=[]
            parents={c:p for p in ast.walk(n) for c in ast.iter_child_nodes(p)}
            for c in ast.walk(n):
                if isinstance(c,ast.Call) and isinstance(c.func,ast.Attribute) and c.func.attr in {'read','data_received'}:
                    lineage=[];at=c
                    while at in parents:
                        at=parents[at];lineage.append(type(at).__name__)
                    calls.append({'line':c.lineno,'call':ast.unparse(c),'inside_while': 'While' in lineage})
            functions.append({'name':n.name,'first_line':n.lineno,'last_line':n.end_lineno,
                              'ast_sha256':hashlib.sha256(ast.dump(n,include_attributes=False).encode()).hexdigest(),
                              'read_and_dispatch_calls':calls})
    rows[rel]={'path':str(p),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
               'lf_sha256':hashlib.sha256(raw.replace(b'\r\n',b'\n')).hexdigest(),
               'CRLF':raw.count(b'\r\n'),'LF':raw.count(b'\n'),'max_size_assignments':limits,
               'selected_functions':functions}
print(json.dumps({'schema':'fixed-callback-stdlib-inventory-v1','python':sys.version,'files':rows,
                  'remote_writes':0,'network_calls':0,'benchmark':False}))
'''


def main():
    before = time.time_ns()
    argv = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"), "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "--", "trader@172.31.0.2",
            shlex.join(["/data/recorder/venv/bin/python", "-I", "-B", "-"])]
    proc = subprocess.run(argv, input=REMOTE.encode(), capture_output=True, timeout=30)
    result = {"schema": "callback-stdlib-native-receipt-v1", "argv": argv,
              "helper_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "stdin_sha256": hashlib.sha256(REMOTE.encode()).hexdigest(), "started_rt_ns": before,
              "finished_rt_ns": time.time_ns(), "ssh_exit_code": proc.returncode,
              "stdout": proc.stdout.decode("utf-8", errors="replace"), "stderr": proc.stderr.decode("utf-8", errors="replace")}
    if proc.returncode == 0:
        result["remote"] = json.loads(proc.stdout)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = HERE / f"callback-stdlib-native-{stamp}.json"
    with out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    print(json.dumps({"receipt": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                      "ssh_exit_code": proc.returncode, "remote": result.get("remote"), "stderr": result["stderr"]}))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
