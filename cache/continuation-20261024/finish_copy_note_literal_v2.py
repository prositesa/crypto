from pathlib import Path
import ast,hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
out=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-924-copy-note-v2";p=out/"commands.py"
raw=(out/"before.py").read_bytes();draft=p.read_bytes();assert not (out/"source-ready.json").exists()
assert hashlib.sha256((tree/"src/trader/admin/vault/commands.py").read_bytes()).hexdigest()==hashlib.sha256(raw).hexdigest()=="5b54966d3cfe3a5961424e9d9b23fd0f232c8061e140d19b99d617da6afe5eb4"
(out/"commands-before-style.py").write_bytes(draft)
text=draft.decode();old='"unchanged, including -----BEGIN and -----END. A Linux redirect must use plain UTF-8/ASCII without",\n    "a byte-order mark (BOM);'
new='"unchanged, including -----BEGIN and -----END. A Linux redirect must use plain UTF-8/ASCII",\n    "without a byte-order mark (BOM);'
assert text.count(old)==1;text=text.replace(old,new,1);p.write_bytes(text.encode())
def note(m):return next(n for n in m.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=="CLIPBOARD_NOTE")
a=ast.parse(draft.decode());b=ast.parse(text)
assert " ".join(ast.literal_eval(note(a).value))==" ".join(ast.literal_eval(note(b).value))
a=ast.parse(raw.decode());b=ast.parse(text);note(b).value=note(a).value;assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
checks=[]
for args in [["check","--no-cache","--stdin-filename","src/trader/admin/vault/commands.py","-"],["format","--check","--stdin-filename","src/trader/admin/vault/commands.py","-"]]:
    done=subprocess.run([str(root/".venv/Scripts/python.exe"),"-I","-m","ruff",*args],cwd=tree,input=p.read_bytes(),capture_output=True)
    checks.append({"args":args,"exit":done.returncode});assert done.returncode==0,(done.stdout,done.stderr)
record={"status":"FROZEN_COPY_NOTE_LITERAL_REPAIR_SOURCE_PEER_PENDING","path":"src/trader/admin/vault/commands.py","candidate":str(p),"before_sha256":hashlib.sha256(raw).hexdigest(),"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"whole_AST_except_NOTEvalue_exact":True,"delta":"SpellPEMdelimiters-----BEGINand-----END inexistingLinuxcopytip; no completepublic/privatekey onstderr.","initial_style_RED":"104charliteral retainedcommands-before-style.py, wrappedexistingtupleparagraph withsamejoinedtext, no functional run","original_native":"59e0STATIC8:7PASS1FAIL/raw39ee9698; onlypublicSAFE09exact-----BEGIN failure. Allother7retained.","checks":checks,"native":0,"next":"MVliteralpeer ROOTcheckpoint andoriginalfailedpublicSAFE09 once; no7pass/type51replay"}
q=out/"source-ready.json";q.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"ready":str(q),"ready_sha256":hashlib.sha256(q.read_bytes()).hexdigest(),"file_sha256":record["sha256"]}),flush=True)