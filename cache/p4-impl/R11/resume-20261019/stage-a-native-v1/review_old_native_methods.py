import ast, hashlib, json, subprocess
from pathlib import Path

name='src/trader/admin/ctl/market_source.py'
old=subprocess.check_output(['git','-c','core.fsmonitor=false','show','75d065e4:'+name]).decode('utf-8')
new=Path(name).read_bytes().decode('utf-8')
def functions(text):
    result={}
    tree=ast.parse(text)
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            result[node.name]=ast.get_source_segment(text,node)
        if isinstance(node,ast.ClassDef):
            for method in node.body:
                if isinstance(method,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    result[node.name+'.'+method.name]=ast.get_source_segment(text,method)
    return result
before,after=functions(old),functions(new)
changed=[key for key,value in before.items() if after.get(key)!=value]
assert changed==[],changed
out=Path('.cache/p4-impl/R11/resume-20261019/stage-a-native-v1/old-native-methods-exact-v1.json')
out.write_text(json.dumps({'allOriginalMethodsSourceExact':True,'originalMethods':len(before),'newMethods':sorted(set(after)-set(before)),'actualSha256':hashlib.sha256(new.encode()).hexdigest()},indent=2)+'\n',encoding='utf-8')
print(out.read_text())
