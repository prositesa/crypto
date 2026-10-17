import re
lines=open('condensed.txt',encoding='utf-8').read().split('\n')
out=[]
cur=None  # current property
def flush():
    global cur
    if cur:
        indent,name,typ,ex,desc=cur
        out.append('  '*(indent)+f"{name}: {typ or ''}  | {desc or ''}  | ex={ex}")
        cur=None
inraw=False
instr_example=False
for ln in lines:
    s=ln.strip()
    ind=len(ln)-len(ln.lstrip())
    if ln.startswith('#####'):
        flush(); out.append(ln); inraw=False; continue
    if s=='[Raw Stream]':
        inraw=True; out.append('  [Raw]'); instr_example=False; continue
    if not inraw:
        if s.startswith(('summary:','x-update-speed','x-response-notes')) or (ind>=8 and not s.startswith(('tags','- market','- public','operationId'))) :
            out.append('   '+s)
        continue
    # raw
    if ind==14 and s=='example:':
        flush(); instr_example=True; continue
    if instr_example:
        out.append('     EX '+ln[14:]) ; continue
    m=re.match(r'^(\s*)("?[\w!@]+"?):\s*$',ln)
    if m and ind>=18:
        # property name or keyword
        name=m.group(2)
        if name in('properties','items','schema','content','application/json'): 
            continue
        flush()
        cur=[(ind-18)//2 if ind>=18 else 0,name,None,None,None]
        continue
    if cur:
        if s.startswith('type:'): 
            t=s[5:].strip()
            # array/object: keep first
            if cur[2] is None: cur[2]=t
            else: cur[2]+= '/'+t
        elif s.startswith('example:'): cur[3]=s[8:].strip()
        elif s.startswith('description:'): cur[4]=s[12:].strip()
        elif s.startswith('format:'): pass
    else:
        if s.startswith('type: array') or s.startswith('description:'):
            out.append('   '+s)
flush()
open('compact.txt','w',encoding='utf-8').write('\n'.join(out))
print(len(out))
