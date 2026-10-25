from pathlib import Path
import ast,hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
out=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-924-copy-note-v2";assert not out.exists();out.mkdir()
name="src/trader/admin/vault/commands.py";raw=(tree/name).read_bytes();assert hashlib.sha256(raw).hexdigest()=="5b54966d3cfe3a5961424e9d9b23fd0f232c8061e140d19b99d617da6afe5eb4"
text=raw.decode();assert text.count("unchanged, including BEGIN and END. A Linux redirect")==1
new=text.replace("unchanged, including BEGIN and END. A Linux redirect","unchanged, including -----BEGIN and -----END. A Linux redirect",1)
a=ast.parse(text);b=ast.parse(new)
def note(m):return next(n for n in m.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=="CLIPBOARD_NOTE")
note(b).value=note(a).value;assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
(out/"before.py").write_bytes(raw);p=out/"commands.py";p.write_bytes(new.encode())
checks=[]
for args in [["check","--no-cache","--stdin-filename",name,"-"],["format","--check","--stdin-filename",name,"-"]]:
    d=subprocess.run([str(root/".venv/Scripts/python.exe"),"-I","-m","ruff",*args],cwd=tree,input=p.read_bytes(),capture_output=True)
    checks.append({"args":args,"exit":d.returncode});assert d.returncode==0,(d.stdout,d.stderr)
record={"status":"FROZEN_COPY_NOTE_LITERAL_REPAIR_SOURCE_PEER_PENDING","path":name,"candidate":str(p),"before_sha256":hashlib.sha256(raw).hexdigest(),"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"whole_AST_except_NOTEvalue_exact":True,"delta":"Spell PEM delimiters -----BEGIN and -----END in existing Linux public-key copy instruction, no key body/PRIVATE KEY material onstderr.","original_native":"59e0STATIC8:7PASS1FAIL/raw39ee9698; originalpublicSAFE09 now onlyfails exact-----BEGIN prompt. Allother7passes retained.","checks":checks,"native":0,"next":"MVliteralpeer, ROOTcheckpoint, onlyoriginalfailedpublicSAFE09 case once; no7passreplay/type51semanticstrqualification"}
q=out/"source-ready.json";q.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"ready":str(q),"sha256":hashlib.sha256(q.read_bytes()).hexdigest(),**record}),flush=True)