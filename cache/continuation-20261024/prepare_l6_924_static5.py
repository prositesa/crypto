from pathlib import Path
import ast,hashlib,json,subprocess,difflib
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");base=root/".cache/continuation-20261024/linux-runtime-reconciliation"
out=base/"l6-924-static-candidate";assert not out.exists();out.mkdir()
def sha_bytes(x):return hashlib.sha256(x).hexdigest()
claim=json.loads((base/"l6-924-followup-claim/claim.json").read_text());extension=json.loads((base/"l6-924-followup-claim/scope-extension.json").read_text());release=json.loads((base/"l6-924-followup-claim/source-release.json").read_text());assert release["status"]=="EXACT6_SOURCE_RELEASED_AFTER_VERIFIED_SYNC"
pins=dict(claim["preimages"]);pins[extension["new_path"]]=extension["preimage_sha256"]
names=["tests/architecture/test_import_contracts_sb.py","tests/unit/vault/test_linux_vault_vectors.py","docs/GLOSSARY.md","docs/SECURITY.md","src/trader/admin/vault/commands.py"]
sources={};before={}
for name in names:
    raw=(tree/name).read_bytes();assert sha_bytes(raw)==pins[name],name
    before[name]=raw;sources[name]=raw.decode("utf-8")
n=names[0];old='''        "the risk engine seals",
        {"trader/risk/leak.py": "from cryptography.hazmat.primitives.ciphers import aead\\n"},
        {SB03},'''
new=old.replace("{SB03}","{SB03, \"AR-B-01-VAULT-PRIMITIVES\"}")
assert sources[n].count(old)==1;sources[n]=sources[n].replace(old,new,1)
n=names[1];assert sources[n].count('read_text(encoding="ascii")')==1;sources[n]=sources[n].replace('read_text(encoding="ascii")','read_text(encoding="utf-8")',1)
marker="**Historical platform record (Windows-specific mechanism/evidence only; non-platform requirements remain subject to RULES-PRECEDENCE and later amendments)** "
removed=[]
for name,linenos in extension["target_marker_lines"].items():
    lines=sources[name].splitlines(keepends=True)
    for number in linenos:
        line=lines[number-1];assert line.count(marker)==1,(name,number)
        lines[number-1]=line.replace(marker,"",1);removed.append({"path":name,"line":number,"old_line_sha256":sha_bytes(line.encode()),"new_line_sha256":sha_bytes(lines[number-1].encode())})
    sources[name]="".join(lines)
n=names[-1];a=ast.parse(sources[n]);node=next(x for x in a.body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=="CLIPBOARD_NOTE")
newnote='''CLIPBOARD_NOTE: Final = (
    "Copy this PUBLIC key from the container terminal to the exchange. Keep its PEM lines",
    "unchanged, including BEGIN and END. A Linux redirect must use plain UTF-8/ASCII without",
    "a byte-order mark (BOM); never copy or export the private half (SAFE-09).",
    "On a Windows client, pipe it with '| clip'. Do not save it with '>' in Windows PowerShell:",
    "that client may write a byte-order mark or UTF-16.",
)
'''
lines=sources[n].splitlines(keepends=True);sources[n]="".join(lines[:node.lineno-1])+newnote+"".join(lines[node.end_lineno:])
# Declared AST boundaries only.
a=ast.parse(before[n].decode());b=ast.parse(sources[n]);oldnode=next(x for x in a.body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=="CLIPBOARD_NOTE")
newnode=next(x for x in b.body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=="CLIPBOARD_NOTE");newnode.value=oldnode.value
assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
checks=[];files=[];patches=[]
for name in names:
    p=out/"source"/name;q=out/"before"/name;p.parent.mkdir(parents=True,exist_ok=True);q.parent.mkdir(parents=True,exist_ok=True)
    q.write_bytes(before[name]);p.write_bytes(sources[name].encode("utf-8"))
    if name.endswith(".py"):
        ast.parse(sources[name])
        for args in [["check","--no-cache","--stdin-filename",name,"-"],["format","--check","--stdin-filename",name,"-"]]:
            done=subprocess.run([str(root/".venv/Scripts/python.exe"),"-I","-m","ruff",*args],cwd=tree,input=p.read_bytes(),capture_output=True)
            checks.append({"path":name,"args":args,"exit":done.returncode,"stdout":done.stdout.decode(),"stderr":done.stderr.decode()})
            assert done.returncode==0,(name,args,done.stdout,done.stderr)
    patches.extend(difflib.unified_diff(before[name].decode().splitlines(True),sources[name].splitlines(True),fromfile="before/"+name,tofile="source/"+name))
    files.append({"path":name,"before_sha256":pins[name],"sha256":sha_bytes(p.read_bytes()),"candidate":str(p)})
(out/"checks.json").write_text(json.dumps(checks,indent=2)+"\n",encoding="utf-8")
(out/"repair.patch").write_text("".join(patches),encoding="utf-8",newline="\n")
ready={"status":"FROZEN_ROOT5_SOURCE_STATIC_GREEN_INDEPENDENT_PEER_NATIVE_PENDING","source_root":str(out/"source"),"files":files,"scope":{"SB":"oneexpectedco-violation only, originalSB03remains/exactsetcomparisonunchanged","UTF8":"oneKATreaderencodingliteralonly, bytesunchanged","docs":"only5erroneoushistoricalplatformmarkersremoved, allfollowingtext/numbers/independentauthorityunchanged","clipboard":"onlyCLIPBOARD_NOTEvalue, Linuxcontainerinstructions preserved plus explicitWindowsCLIENTpubliccopy/BOM/UTF16safeguards; alloldtests unchanged"},"marker_removals":removed,"checks_sha256":sha_bytes((out/"checks.json").read_bytes()),"patch_sha256":sha_bytes((out/"repair.patch").read_bytes()),"native_or_mypy":0,"next":"MVindependentpeer, ROOTcoherentcheckpoint withpaperdiagnosticonlyifready, then only6failed+directlyaffectednotecontrol native; no productrisk/limitfix assumed"}
p=out/"source-ready.json";p.write_text(json.dumps(ready,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"ready":str(p),"sha256":sha_bytes(p.read_bytes()),"files":files}),flush=True)