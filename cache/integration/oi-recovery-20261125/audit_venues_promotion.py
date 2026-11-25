"""Metadata-only executable AST comparison; never import or run the payload."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

AREA=Path(__file__).parent
OLD=Path('C:/Users/NSDAA/CRYPTO/.cache/venues/venues.py')
NEW=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/inputs/okx-funding-batch-20261125/deploy/router/venues.py')
oldraw,newraw=OLD.read_bytes(),NEW.read_bytes()
old,new=ast.parse(oldraw),ast.parse(newraw)
constants={n.targets[0].id:n.value for n in new.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Constant) and n.targets[0].id not in {x.targets[0].id for x in old.body if isinstance(x,ast.Assign) and len(x.targets)==1 and isinstance(x.targets[0],ast.Name)}}
params={n.name:[a.arg for a in n.args.args if a.arg not in {'self','cls'}] for n in ast.walk(old) if isinstance(n,ast.FunctionDef)}
params['RestDs']=['venue','name','tag','header','daily_units','fetch','api','reach_days']

class Normalize(ast.NodeTransformer):
    def visit_FunctionDef(self,node):
        node=self.generic_visit(node)
        node.returns=None
        for arg in node.args.posonlyargs+node.args.args+node.args.kwonlyargs:
            arg.annotation=None
        for arg in (node.args.vararg,node.args.kwarg):
            if arg:arg.annotation=None
        if node.body and isinstance(node.body[0],ast.Expr) and isinstance(node.body[0].value,ast.Constant) and isinstance(node.body[0].value.value,str):node.body.pop(0)
        return node
    def visit_ClassDef(self,node):
        node=self.generic_visit(node)
        if node.body and isinstance(node.body[0],ast.Expr) and isinstance(node.body[0].value,ast.Constant) and isinstance(node.body[0].value.value,str):node.body.pop(0)
        return node
    def visit_AnnAssign(self,node):
        node=self.generic_visit(node)
        if node.value is not None:return ast.Assign(targets=[node.target],value=node.value)
        node.annotation=ast.Name(id='__TYPE_ONLY__',ctx=ast.Load())
        return node
    def visit_Import(self,node):
        if len(node.names)==1 and node.names[0].name=='tempfile':return None
        return node
    def visit_Name(self,node):
        if node.id in constants:return copy.deepcopy(constants[node.id])
        if node.id=='old_entry':node.id='prev'
        if node.id=='raw_sec':node.id='sec'
        return node
    def visit_Delete(self,node):
        if len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='kwargs':return None
        return node
    def visit_Call(self,node):
        node=self.generic_visit(node)
        if isinstance(node.func,ast.Name) and node.func.id=='cast':return node.args[1]
        if isinstance(node.func,ast.Name) and node.func.id=='zip':node.keywords=[k for k in node.keywords if not(k.arg=='strict' and isinstance(k.value,ast.Constant) and k.value.value is False)]
        if isinstance(node.func,ast.Attribute) and node.func.attr=='md5':node.keywords=[k for k in node.keywords if k.arg!='usedforsecurity']
        if isinstance(node.func,ast.Attribute) and node.func.attr=='open':node=ast.Call(func=ast.Name(id='open',ctx=ast.Load()),args=[node.func.value,*node.args],keywords=node.keywords)
        if isinstance(node.func,ast.Name) and node.func.id=='open':node.keywords=[k for k in node.keywords if k.arg!='encoding']
        if isinstance(node.func,ast.Attribute) and node.func.attr=='replace' and len(node.args)==1 and not node.keywords:
            if isinstance(node.func.value,ast.Name) and node.func.value.id in {'tmp','part'}:node=ast.Call(func=ast.Attribute(value=ast.Name(id='os',ctx=ast.Load()),attr='replace',ctx=ast.Load()),args=[node.func.value,*node.args],keywords=[])
        if isinstance(node.func,ast.Name) and node.func.id in params:
            names=params[node.func.id]
            while len(node.args)<len(names):
                match=next((k for k in node.keywords if k.arg==names[len(node.args)]),None)
                if match is None:break
                node.args.append(match.value);node.keywords.remove(match)
        return node
    def visit_Assign(self,node):
        node=self.generic_visit(node)
        for index,target in enumerate(node.targets):
            if isinstance(target,ast.Subscript) and isinstance(target.value,ast.Call) and isinstance(target.value.func,ast.Name) and target.value.func.id=='vars' and len(target.value.args)==1 and isinstance(target.slice,ast.Constant) and target.slice.value=='HTTPSConnection':
                node.targets[index]=ast.Attribute(value=target.value.args[0],attr='HTTPSConnection',ctx=ast.Store())
        return node
    def visit_Compare(self,node):
        node=self.generic_visit(node)
        if isinstance(node.left,ast.Name) and node.left.id=='cap' and len(node.ops)==1 and isinstance(node.ops[0],ast.Lt) and isinstance(node.comparators[0],ast.Name) and node.comparators[0].id=='KRAKEN_RPS':
            node.left,node.comparators[0]=node.comparators[0],node.left;node.ops=[ast.Gt()]
        return node

def definitions(tree):
    result={}
    def walk(node,path):
        if isinstance(node,(ast.FunctionDef,ast.ClassDef)):
            path=path+(node.name,)
            result['.'.join(path)]=node
        for child in ast.iter_child_nodes(node):walk(child,path)
    walk(tree,())
    return result

a,b=definitions(old),definitions(new)
diffs={}
for name,node in a.items():
    if name not in b:diffs[name]={'missing':True};continue
    left=ast.dump(Normalize().visit(copy.deepcopy(node)),include_attributes=False,indent=2)
    right=ast.dump(Normalize().visit(copy.deepcopy(b[name])),include_attributes=False,indent=2)
    if left!=right:diffs[name]={'diff':'\n'.join(difflib.unified_diff(left.splitlines(),right.splitlines(),fromfile='legacy',tofile='promoted'))}
def module_body(tree):
    normalized=Normalize().visit(copy.deepcopy(tree))
    keep=[]
    for node in normalized.body:
        if isinstance(node,(ast.Import,ast.ImportFrom)):continue
        if isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant) and isinstance(node.value.value,str):continue
        if isinstance(node,ast.If) and isinstance(node.test,ast.Name) and node.test.id=='TYPE_CHECKING':continue
        if isinstance(node,ast.ClassDef) and node.name=='StatVFS':continue
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Constant):continue
        keep.append(node)
    return ast.dump(ast.Module(body=keep,type_ignores=[]),include_attributes=False,indent=2)
left_module,right_module=module_body(old),module_body(new)
module_diff='\n'.join(difflib.unified_diff(left_module.splitlines(),right_module.splitlines(),fromfile='legacy-module',tofile='promoted-module'))
suppressions=[]
for lineno,line in enumerate(newraw.decode().splitlines(),1):
    if 'noqa:' in line:
        before,_,after=line.partition('noqa:')
        suppression,_,reason=after.partition('--')
        if not reason:
            suppression,_,reason=after.partition(' - ')
        owners=[(len(name.split('.')),name) for name,node in b.items() if node.lineno<=lineno<=node.end_lineno]
        suppressions.append({'line':lineno,'codes':suppression.strip(),'reason':reason.strip(),'definition':max(owners)[1] if owners else '<module>','source':line.strip()})
report={'scope':'metadata-only source AST audit, not runtime acceptance','baseline_sha256':hashlib.sha256(oldraw).hexdigest(),'promoted_sha256':hashlib.sha256(newraw).hexdigest(),'compared_original_definitions':len(a),'new_definitions':sorted(b.keys()-a.keys()),'constant_extractions':{k:ast.literal_eval(v) for k,v in constants.items()},'normalizations':['type annotations/casts and documentation; future annotations change introspection representation only, not used by this downloader','same-value named numeric constants','named arguments preserving existing positional ABI','Path.open/replace aliases with explicitUTF8 for ASCII PID locks','original zip truncation explicitstrictFalse','MD5 provider checksum usedforsecurityFalse; digest unchanged','private nonescaping loop-variable names','self-check HTTPSConnection module-namespace assignment','unused self-check **kwargs deletion','equivalent numeric cap comparison','tempfile standard-library import moved from selftest to module for lint'],'remaining_definition_differences':diffs,'remaining_module_diff':module_diff,'precise_suppressions':suppressions,'runtime_qualification':'pending official Linux, unchanged functional oracles'}
out=AREA/'venues-promotion-ast-audit.json';out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'report':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'remaining':list(diffs),'added':report['new_definitions'],'suppression_lines':len(suppressions),'module_diff':module_diff}))
for name,diff in diffs.items():
    if name not in {'ReserveGuard','Ledger','Ctx','_SelftestNet'}:print(name,diff.get('diff','')[:6500])
