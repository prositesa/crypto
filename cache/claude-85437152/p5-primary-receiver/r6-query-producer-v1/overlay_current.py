"""Apply only exact unique QUERY edits to frozen current Source, cache-only.

No Git operation, fuzzy merge, product import or physical source mutation.
"""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import sys

E=Path(__file__).parent
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
out=E/(sys.argv[1] if len(sys.argv)>1 else 'current-integration')
out.mkdir(exist_ok=False)
expected = {
    'src/trader/risk/native_paper.py':'c3280f8cd6734b7be7cb06a9c55f17fcc258d45c1dfa14f947557c9f0ad8d983',
    'src/trader/store/repos/paper.py':'1b203c2f7d3c0dafd93e8a3696968e401d8d6c129593d28c1d04606bb795e698',
    'src/trader/sys/service/paper_runtime.py':'4d31286e5667a1153a0865d9b177cc2279e41854e9e2e8de85af8245728f5446',
}
for name,pin in expected.items():
    if hashlib.sha256((W/name).read_bytes()).hexdigest()!=pin:
        raise SystemExit('REFUSE current Root source changed: '+name)
proposed={p.relative_to(E/'candidate').as_posix():p for p in (E/'candidate').rglob('*.py')}
proposed['src/trader/sys/service/paper_protection_source.py']=E/'pps-receiver-candidate/src/trader/sys/service/paper_protection_source.py'
manifest=[]
refusals=[]

def digest(data): return hashlib.sha256(data).hexdigest()

def positions(text,part):
    found=[]
    offset=0
    while part and (at:=text.find(part,offset))>=0:
        found.append(at)
        offset=at+1
    return found

for name,candidate in proposed.items():
    base_blob=(E/'original'/name).read_bytes()
    current_blob=(W/name).read_bytes()
    p=out/'original'/name
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(current_blob)
    base=base_blob.decode('utf-8').replace('\r\n','\n')
    target=current_blob.decode('utf-8').replace('\r\n','\n')
    proposal=candidate.read_text(encoding='utf-8').replace('\r\n','\n')
    lines=base.splitlines(keepends=True)
    new=proposal.splitlines(keepends=True)
    hunks=[]
    for tag,i,j,x,y in reversed(difflib.SequenceMatcher(a=lines,b=new,autojunk=False).get_opcodes()):
        if tag=='equal': continue
        old=''.join(lines[i:j]); replacement=''.join(new[x:y])
        if old:
            matches=positions(target,old)
            if len(matches)>1:
                for width in range(128,0,-1):
                    before=''.join(lines[max(0,i-width):i])
                    after=''.join(lines[j:j+width])
                    qualified=[at for at in matches if (not before or target[:at].endswith(before)) and (not after or target[at+len(old):].startswith(after))]
                    if len(qualified)==1:
                        matches=qualified
                        break
            if len(matches)!=1:
                refusals.append({'path':name,'tag':tag,'base_lines':[i+1,j],'old_sha256':digest(old.encode('utf-8')),'matches':len(matches)})
                break
            at=matches[0]
        else:
            anchors=[]
            for width in range(128,0,-1):
                before=''.join(lines[max(0,i-width):i])
                matches=positions(target,before)
                if len(matches)==1:
                    anchors=[matches[0]+len(before),'left',width]
                    break
                after=''.join(lines[i:i+width])
                matches=positions(target,after)
                if len(matches)==1:
                    anchors=[matches[0],'right',width]
                    break
            if not anchors:
                refusals.append({'path':name,'tag':tag,'base_lines':[i+1,j],'matches':0,'reason':'no unique exact context'})
                break
            at=anchors[0]
        target=target[:at]+replacement+target[at+len(old):]
        hunks.append({'base_lines':[i+1,j],'tag':tag,'old_sha256':digest(old.encode('utf-8')),'new_sha256':digest(replacement.encode('utf-8')),'exact_current_offset':at})
    else:
        ast.parse(target)
        output=out/'candidate'/name
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(target,encoding='utf-8',newline='\n')
        changed_current=[]
        current=current_blob.decode('utf-8').replace('\r\n','\n').splitlines(keepends=True)
        for tag,_i,_j,x,y in difflib.SequenceMatcher(a=lines,b=current,autojunk=False).get_opcodes():
            piece=''.join(current[x:y])
            if tag!='equal' and piece:
                changed_current.append({'sha256':digest(piece.encode('utf-8')),'bytes':len(piece.encode('utf-8')),'exact_preserved':piece in target})
        manifest.append({'path':name,'base_sha256':digest(base_blob),'current_sha256':digest(current_blob),'proposal_sha256':digest(candidate.read_bytes()),'overlay_sha256':digest(output.read_bytes()),'hunks':hunks,'current_change_blocks':changed_current})

(out/'OVERLAY.json').write_text(json.dumps({'status':'REFUSED' if refusals else 'CACHE_STATIC_PENDING','source_head':'6c8f72aba09a31599db24141aa701f6645e18515','source_tree':'8a2834b617d63ce92b0aa96733579ea2d14c76fd','required_current_pins':expected,'paths':manifest,'refusals':refusals,'no_physical_source_mutation':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'paths':len(manifest),'refusals':refusals,'unpreserved_current_blocks':[(r['path'],b) for r in manifest for b in r['current_change_blocks'] if not b['exact_preserved']]}))
raise SystemExit(int(bool(refusals)))
