import re,sys
src=open(sys.argv[1],encoding='utf-8').read().split('\n')
start=int(sys.argv[2]); end=int(sys.argv[3])
lines=src[start-1:end]
out=[];i=0;n=len(lines)
def ind(l): return len(l)-len(l.lstrip())
while i<n:
    l=lines[i]; s=l.strip()
    if re.match(r'x-[a-z-]*-cn',s) and not s.startswith('x-weight'):
        # multi-line block? skip following more-indented lines
        i0=ind(l); i+=1
        while i<n and (lines[i].strip()=='' or ind(lines[i])>i0): i+=1
        continue
    if s.startswith(('x-connectors-examples','externalDocs','tags:','example:','x-prefixItems')):
        i0=ind(l); i+=1
        while i<n and (ind(lines[i])>i0): i+=1
        continue
    if s.startswith('example:'): i+=1; continue
    out.append(l); i+=1
print('\n'.join(out))
