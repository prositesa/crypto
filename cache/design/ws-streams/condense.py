import re,sys
lines=open('schema_um.yaml.txt',encoding='utf-8').read().split('\n')
out=[]
i=0
path=None
mode=None
skip_conn=False
for ln in lines:
    if re.match(r'^  /',ln):
        path=ln.strip()
        out.append('\n##### '+path)
        mode='head'
        continue
    if path is None: continue
    if re.match(r'^components:|^  schemas:',ln) or ln.startswith('components'):
        break
    if 'x-description-cn' in ln or 'x-summary-cn' in ln or 'x-response-notes-cn' in ln: continue
    s=ln.strip()
    ind=len(ln)-len(ln.lstrip())
    if ind==8 and s=='Combined Stream:':
        mode='skip'
        continue
    if ind==8 and s=='Raw Stream:':
        mode='raw'
        out.append('  [Raw Stream]')
        continue
    if ind==6 and s.startswith('responses:'):
        mode='resp'
        continue
    if ind==6 and s.startswith('requestBody:'):
        mode='skip'
        continue
    if mode=='skip':
        if ind==6 and s.startswith(('x-response-notes','x-update-speed')):
            out.append(ln)
        continue
    if mode=='head':
        if ind==6 and s.startswith(('x-connectors-examples','externalDocs','parameters')):
            mode='skip'; continue
        if ind>=6 or s.startswith(('post','summary','description','x-')):
            out.append(ln)
        continue
    if mode in('raw','resp'):
        if s.startswith(('format:','example:')) and False: continue
        out.append(ln)
open('condensed.txt','w',encoding='utf-8').write('\n'.join(out))
print(len(out))
