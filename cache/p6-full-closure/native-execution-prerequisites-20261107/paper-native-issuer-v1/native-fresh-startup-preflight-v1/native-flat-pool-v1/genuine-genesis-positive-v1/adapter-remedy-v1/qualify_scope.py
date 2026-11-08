"""AST/import/source input qualification only: never import a product/test module."""
import ast
import hashlib
import json
import subprocess
from collections import deque
from pathlib import Path

W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201")
Q=Path(__file__).parent
CHANGE="src/trader_domain/paper_financial.py"
tracked=subprocess.check_output(["git","ls-files"],cwd=W).decode("utf-8").splitlines()
files={path for path in tracked if path.endswith(".py")}
modules={}
for path in files:
    dotted=(path[4:] if path.startswith("src/") else path)[:-3].replace("/",".")
    if dotted.endswith(".__init__"):dotted=dotted[:-9]
    modules[dotted]=path
reverse={path:mod for mod,path in modules.items()}
trees={}
def tree(path):
    if path not in trees:trees[path]=ast.parse((W/path).read_text(encoding="utf-8"))
    return trees[path]
def resolve(name):
    parts=name.split(".");result=[]
    for n in range(1,len(parts)+1):
        path=modules.get(".".join(parts[:n]))
        if path and (n==len(parts) or path.endswith("/__init__.py")):result.append(path)
    return result
def edges(path):
    result=set();mod=reverse[path];package=mod if path.endswith("/__init__.py") else mod.rpartition(".")[0]
    for node in ast.walk(tree(path)):
        if isinstance(node,ast.Import):
            for item in node.names:result.update(resolve(item.name))
        elif isinstance(node,ast.ImportFrom):
            if node.level:
                parent=package.split(".")[:len(package.split("."))-node.level+1]
                prefix=".".join(parent+([node.module] if node.module else []))
            else:prefix=node.module or ""
            result.update(resolve(prefix))
            for item in node.names:result.update(resolve(prefix+"."+item.name))
        elif isinstance(node,ast.Call) and node.args and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str):
            name=node.func.id if isinstance(node.func,ast.Name) else node.func.attr if isinstance(node.func,ast.Attribute) else ""
            if name in ("import_module","__import__"):result.update(resolve(node.args[0].value))
    return result
graph={}
def closure(root):
    previous={root:None};pending=deque([root])
    while pending:
        path=pending.popleft()
        if path not in graph:graph[path]=edges(path)
        for target in sorted(graph[path]):
            if target not in previous:previous[target]=path;pending.append(target)
    chain=[];current=CHANGE
    while current in previous and current is not None:
        chain.append(current);current=previous[current]
    return previous,list(reversed(chain)) if CHANGE in previous else []

roots=sorted(path for path in files if path.startswith("tests/hardening/") and Path(path).name.startswith("test_"))
roots += [path for path in ("tests/conftest.py","tests/__init__.py","tests/hardening/__init__.py") if path in files]
rows=[];all_reached=set()
for root in roots:
    reached,chain=closure(root);all_reached.update(reached)
    rows.append({"root":root,"imports_changed_module":bool(chain),"original_import_chain":chain,"closure_count":len(reached)})
catalogues=[]
for fragment in sorted((W/"tests/hardening/h5").glob("**/*.json")):
    data=json.loads(fragment.read_text(encoding="utf-8"))
    if not isinstance(data,list):continue
    for row in data:
        if not isinstance(row,dict):continue
        mod=row.get("module");killers=row.get("killing",[])
        target=modules.get(mod) if isinstance(mod,str) else None
        native=[]
        for selector in killers:
            path=selector.split("::")[0]
            if path in files:
                _,chain=closure(path)
                if chain:native.append({"selector":selector,"import_chain":chain})
        if target==CHANGE or native:catalogues.append({"id":row.get("id"),"kind":row.get("kind"),"fragment":fragment.relative_to(W).as_posix(),"target":target,"affected_killing":native})
out={
 "grade":"STATIC_CALLER_AND_INPUT_QUALIFICATION_ONLY_NOT_NATIVE_PASS",
 "head":subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip(),
 "changed_source":CHANGE,"changed_sha256":hashlib.sha256((W/CHANGE).read_bytes()).hexdigest(),
 "method":"Resolve literal AST Import/ImportFrom at every scope plus parent package initializers and literal import_module/__import__; no product/test imports. H5 JSON module/killing selectors qualified separately. Reachability means added module-completion schema compilation is a genuinely affected input, not proof a particular function executes.",
 "roots":rows,"root_count":len(roots),"union_import_closure":len(all_reached),
 "affected_root_count":sum(bool(row["imports_changed_module"]) for row in rows),
 "h5_dynamic_affected_rows":catalogues,
 "all_reached_bytes":{path:hashlib.sha256((W/path).read_bytes()).hexdigest() for path in sorted(all_reached)},
 "limits":"Dynamic nonliteral imports/subprocess selectors and global architecture scanners require their original catalogue/source input qualification. No whole H1-H5 waiver; any module-completion dependent native control remains affected until run or separately qualified existing evidence. No unchanged-test-AST inference.",
}
(Q/"HARDENING_IMPORT_INPUTS.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"roots":len(roots),"closure":len(all_reached),"affected":out["affected_root_count"],"h5_rows":len(catalogues),"affected_roots":[row["root"] for row in rows if row["imports_changed_module"]]},indent=2))
