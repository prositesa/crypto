from pathlib import Path
p=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/apply_image_v3_source.py');s=p.read_text(encoding='utf-8')
s=s.replace("out=base/'p6-image-v3-source-application'", "out=base/'p6-image-v3-source-application-v2'")
s=s.replace("assert git(p6,'rev-parse','HEAD')=='cdf410144360ee3996ba3f17f11b999cc4dd108a' and not git(p6,'status','--porcelain')", "assert git(p6,'rev-parse','HEAD')=='cdf410144360ee3996ba3f17f11b999cc4dd108a'\nassert git(p6,'status','--porcelain')=='?? deploy/router/brain_spawn_helper.py' # first attempt copied only this exact new file before absent test parent INFRA")
s=s.replace("assert not (p6/name).exists();assert sha", "assert not (p6/name).exists() or sha(p6/name)==x['sha256'];assert sha")
s=s.replace(" assert not git(t,'status','--porcelain')", " assert t==p6 or not git(t,'status','--porcelain')")
s=s.replace("for name,x in r['files'].items():(p6/name).write_bytes(Path(x['path']).read_bytes())", "for name,x in r['files'].items():\n   target=p6/name; target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(Path(x['path']).read_bytes())")
v=p.with_name('apply_image_v3_source_v2.py');assert not v.exists();v.write_text(s,encoding='utf-8');exec(compile(s,str(v),'exec'))