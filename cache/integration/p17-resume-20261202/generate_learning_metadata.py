import sys,json,inspect,hashlib
from pathlib import Path
from typing import get_args
sys.path.insert(0,'src')
from pydantic import TypeAdapter
from trader_domain.portal_learning_wire import LearningReadReplyV2,LearningAdaptEventV2,LearningAdaptEventBodyV2,LearningHumanRequestV2
base=TypeAdapter(LearningReadReplyV2).json_schema(mode='serialization'); defs=base.pop('$defs'); events={}
for cls in [LearningAdaptEventV2,LearningAdaptEventBodyV2,LearningHumanRequestV2]:
 s=TypeAdapter(cls).json_schema(mode='validation')
 for k,v in s.pop('$defs',{}).items():defs.setdefault(k,v)
 if cls is not LearningHumanRequestV2:events[cls.__name__]=s
 else:defs[cls.__name__]=s
classes={}
for mod in list(sys.modules.values()):
 if not getattr(mod,'__name__','').startswith('trader_domain'):continue
 for v in vars(mod).values():
  if inspect.isclass(v) and v.__name__ in defs:classes[v.__name__]=v
for name,cls in classes.items():
 if name in events:continue
 s=TypeAdapter(cls).json_schema(mode='serialization')
 for k,v in s.pop('$defs',{}).items():defs.setdefault(k,v)
 defs[name]=s
defs.update(events)
def kind(a,seen=None):
 seen=set() if seen is None else seen
 if id(a) in seen:return None
 seen.add(id(a))
 for m in getattr(a,'__metadata__',()):
  n=getattr(getattr(m,'func',None),'__name__','')
  if n=='to_decimal':return 'raw'
  if n=='_record_decimal':return 'record'
 return next((x for x in [kind(x,seen) for x in get_args(a)] if x),None)
def tags(a,seen=None):
 seen=set() if seen is None else seen
 if id(a) in seen:return set()
 seen.add(id(a)); out={getattr(getattr(m,'func',None),'__name__','') for m in getattr(a,'__metadata__',())}
 for x in get_args(a):out.update(tags(x,seen))
 return out
def decorate(r,ts):
 if r.get('type')=='string':
  if '_hash_text' in ts:r['pattern']='^[0-9a-f]{64}$'
  if '_valid_symbol' in ts:r['symbol']=True
 for x in r.get('any',[]):decorate(x,ts)
 if 'items' in r:decorate(r['items'],ts)
def rule(n,dk=None,path=''):
 if '$ref' in n:return {'ref':n['$ref'].rsplit('/',1)[1]}
 if 'const' in n:return {'values':[n['const']]}
 if 'enum' in n:return {'values':n['enum']}
 if 'anyOf' in n or 'oneOf' in n:
  vs=n.get('anyOf',n.get('oneOf')); dec=next((x for x in vs if x.get('type')=='string' and '\\d*' in x.get('pattern','')),None)
  if dec is not None and any(x.get('type')=='number' for x in vs):return rule(dec,dk,path)
  return {'any':[rule(x,dk,path) for x in vs]}
 t=n.get('type');r={'type':t}
 if t=='object':
  if not n.get('properties') and n.get('additionalProperties') is not False:raise ValueError('opaque '+path)
  cls=classes.get(n.get('title')); fields={}
  for k,v in n.get('properties',{}).items():
   f=getattr(cls,'model_fields',{}).get(k); fields[k]=rule(v,kind(f.rebuild_annotation()) if f else None,path+'.'+k)
   if f:decorate(fields[k],tags(f.rebuild_annotation()))
  r.update(fields=fields,required=list(fields))
  if n.get('title') in events:r['required']=['event_id','sequence','kind','control']
 elif t=='array':
  if 'prefixItems' in n:r['tuple']=[rule(x,dk,path) for x in n['prefixItems']]
  else:r['items']=rule(n['items'],dk,path)
  for a,b in [('minItems','min'),('maxItems','max')]:
   if a in n:r[b]=n[a]
 elif t=='string':
  p=n.get('pattern','')
  if '\\d*' in p and '[-+.' in p:r['decimal']=dk or 'plain'
  elif p:r['pattern']=p
  for a,b in [('minLength','min'),('maxLength','max')]:
   if a in n:r[b]=n[a]
  for a in ['ge','gt','le','lt']:
   if a in n:r[a]=str(n[a])
 elif t=='integer':
  for a,b in [('minimum','ge'),('exclusiveMinimum','gt'),('maximum','le'),('exclusiveMaximum','lt')]:
   if a in n:r[b]=str(n[a])
 elif t not in ('boolean','null'):raise ValueError('unsupported '+path+' '+str(t)+' '+','.join(n))
 return r
rules={}
for name,n in defs.items():
 try:rules[name]=rule(n,path=name)
 except Exception as e:print(str(e)[:300]);raise SystemExit(1)
rules['LearningReadReplyV2']=rule(base,path='reply')
preamble='''/** Closed field/enum metadata generated from the original native learning models.\n * Gate decisions stay with the original producer. No financial values are recomputed. */\nimport { PayloadRefused, integer, object } from "./json";\nimport type { Json, ObjectValue } from "./json";\n\ninterface Rule { ref?: string; values?: readonly Json[]; any?: readonly Rule[]; type?: string; fields?: Readonly<Record<string, Rule>>; required?: readonly string[]; items?: Rule; tuple?: readonly Rule[]; min?: number; max?: number; pattern?: string; decimal?: string; symbol?: boolean; ge?: string; gt?: string; le?: string; lt?: string }\n'''
lines=[preamble,'// Native wire SHA256: '+hashlib.sha256(Path('src/trader_domain/portal_learning_wire.py').read_bytes()).hexdigest(),'const RULES: Readonly<Record<string, Rule>> = {']
lines.extend('  '+json.dumps(k)+': '+json.dumps(v,separators=(',',':'))+',' for k,v in rules.items())
lines+=['};','\n// RUNTIME_DECODER\n']
p=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p17-resume-20261202/learning.metadata.ts');p.write_text('\n'.join(lines),encoding='utf-8',newline='\n');print('GENERATED',len(rules),p.stat().st_size)
