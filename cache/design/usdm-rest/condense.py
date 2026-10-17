import re,sys
src=open('schema/usdm.yaml',encoding='utf-8').read().split('\n')
out=[]
skip_next_url=False
i=0
lines=src[3394:7803]
n=len(lines)
while i<n:
    l=lines[i]
    s=l.strip()
    if re.match(r'x-(description|summary|parameters-notes)-cn',s):
        i+=1; continue
    if s.startswith('x-connectors-examples') :
        # skip until a line with indentation <= this one's
        ind=len(l)-len(l.lstrip())
        i+=1
        while i<n and (len(lines[i])-len(lines[i].lstrip()))>ind: i+=1
        continue
    if s.startswith('externalDocs'):
        ind=len(l)-len(l.lstrip()); i+=1
        while i<n and (len(lines[i])-len(lines[i].lstrip()))>ind: i+=1
        continue
    if s.startswith('tags:'):
        ind=len(l)-len(l.lstrip()); i+=1
        while i<n and (len(lines[i])-len(lines[i].lstrip()))>ind: i+=1
        continue
    out.append(l); i+=1
open('market-data-condensed.yaml','w',encoding='utf-8').write('\n'.join(out))
print(len(out))
