import ast
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent

def load_guard(name):
    path=HERE/name
    ns={"__name__":"static_guard_only","__file__":str(path)}
    exec(compile(path.read_bytes(),str(path),"exec"),ns)
    return ns

def controller_rows(path, modules, fixtures):
    tree=ast.parse(path.read_text(encoding="utf-8"))
    parameters={}
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            parameters[node.name]=list(node.decorator_list)
            node.decorator_list=[]
    tree.body=[node for node in tree.body if not isinstance(node,ast.Import) or not any(item.name=="pytest" for item in node.names)]
    ns={"__name__":"static_public_control_driver","__file__":str(path)}
    exec(compile(tree,str(path),"exec"),ns)
    ns["_source_read_module"]=ns["read_module"]
    ns["read_module"]=modules.get
    ns["FIXTURES"]=fixtures
    rows=[]
    for name, decorators in parameters.items():
        if not name.startswith("test_"):
            continue
        params=[dec for dec in decorators if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize"]
        assert len(params)<=1
        if not params:
            rows.append((name,None,{}))
            continue
        dec=params[0]
        names=eval(compile(ast.Expression(dec.args[0]),str(path),"eval"),ns)
        values=eval(compile(ast.Expression(dec.args[1]),str(path),"eval"),ns)
        for index,value in enumerate(values):
            keys=(names,) if isinstance(names,str) else names
            row=(value,) if isinstance(names,str) else value
            rows.append((name,index,dict(zip(keys,row,strict=True))))
    return ns,rows

def main():
    reports={}
    for label, controller, sources in [("historical_fe18","p12-historical-controller.py.txt","p12-historical-sources.json"),("final_d6dd","p12-final-controller.py.txt","p12-final-sources.json")]:
        ns,rows=controller_rows(HERE/controller,json.loads((HERE/sources).read_text()),HERE)
        captured = {}
        if label == "final_d6dd":
            captured=json.loads((HERE/"p12-final-modules.json").read_text())
            ns["read_module"]=captured.get
        reports[label]={"inventory":[[name,index] for name,index,_ in rows],"results":{}}
        for guard_name in ("combined-parent.py","candidate.py","combined-candidate.py"):
            if label=="final_d6dd" and guard_name=="candidate.py":
                continue
            guard=load_guard(guard_name)
            passed=[]
            failed=[]
            for name,index,kwargs in rows:
                try:
                    ns[name](oracle=guard,**kwargs)
                    passed.append([name,index])
                except AssertionError as error:
                    failed.append([name,index,repr(error)])
            reports[label]["results"][guard_name]={"passed":len(passed),"total":len(rows),"failed":failed}
        if label == "final_d6dd":
            (HERE/"p12-final-modules.json").write_text(json.dumps(captured,indent=2)+"\n",encoding="utf-8",newline="\n")
            reports[label]["module_context"]={name:None if text is None else __import__("hashlib").sha256(text.encode()).hexdigest() for name,text in captured.items()}
        print(label,reports[label]["results"])
    (HERE/"p12-static-results.json").write_text(json.dumps(reports,indent=2)+"\n",encoding="utf-8",newline="\n")
    (HERE/"p12-final-cases.json").write_text(json.dumps(reports["final_d6dd"]["inventory"],indent=2)+"\n",encoding="utf-8",newline="\n")

if __name__=="__main__":
    main()
