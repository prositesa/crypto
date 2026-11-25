import hashlib,json,subprocess,zipfile
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
area=Path(__file__).resolve().parent/'merge-main-f8c6db5d25'
area.mkdir(exist_ok=False)
rows=[]
for name in ('docs/HANDOFF.md','docs/spec/readme-answers.md'):
    for stage in (1,2,3):
        raw=subprocess.check_output(['git','show',f':{stage}:{name}'],cwd=root)
        target=area/f'stage-{stage}'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(raw)
        rows.append({'path':str(target.relative_to(area)).replace('\\','/'),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)})
    partial=(root/name).read_bytes()
    target=area/'partial'/name
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(partial)
    rows.append({'path':str(target.relative_to(area)).replace('\\','/'),'sha256':hashlib.sha256(partial).hexdigest(),'bytes':len(partial)})
manifest=area/'CONFLICT_STAGES.json'
manifest.write_bytes((json.dumps({'local':'99c6039af8','incoming':'f8c6db5d25','files':rows,'no_reset_rebase_force_or_stage_loss':True},indent=2)+'\n').encode())
with zipfile.ZipFile(area/'CONFLICT_STAGES.zip','x',zipfile.ZIP_DEFLATED) as z:
    for row in rows:z.write(area/row['path'],row['path'])
    z.write(manifest,manifest.name)
for name in ('docs/HANDOFF.md','docs/spec/readme-answers.md'):
    lines=(root/name).read_text(encoding='utf-8').splitlines()
    blocks=[]
    inside=False
    for line in lines:
        if line.startswith('<<<<<<<'):inside=True
        if inside:blocks.append(line)
        if line.startswith('>>>>>>>'):inside=False
    print(json.dumps({'file':name,'conflicts':'\n'.join(blocks)},ensure_ascii=True))
print(str(area))
