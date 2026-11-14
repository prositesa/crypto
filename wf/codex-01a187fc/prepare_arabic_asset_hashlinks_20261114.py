from pathlib import Path
import hashlib,json,tomllib
r=Path("C:/Users/NSDAA/CRYPTO")
w=r/".claude/worktrees/p6-portal-arabic-assets"
e=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/packaged-assets-author-v1"
static=w/"src/trader_dash/static"
sha=lambda b:hashlib.sha256(b).hexdigest()
font=sha((static/"fonts/ArabicSans.woff2").read_bytes())
js=sha((static/"app.js").read_bytes())
css=(static/"app.css").read_bytes()
old=b'./fonts/ArabicSans.woff2'
assert css.count(old)==1
new=f"./fonts/ArabicSans.{font}.woff2".encode("ascii")
css=css.replace(old,new)
(static/"app.css").write_bytes(css)
html=(static/"index.html").read_bytes()
for old,new in [(b"/static/app.css",f"/static/app.{sha(css)}.css".encode("ascii")),(b"/static/app.js",f"/static/app.{js}.js".encode("ascii"))]:
    assert html.count(old)==1
    html=html.replace(old,new)
(static/"index.html").write_bytes(html)
prov=json.loads((static/"PROVENANCE.json").read_bytes())
for name in ("index.html","app.css"):
    data=(static/name).read_bytes()
    prov["assets"][name]["sha256"]=sha(data)
    prov["assets"][name]["bytes"]=len(data)
(static/"PROVENANCE.json").write_bytes((json.dumps(prov,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
p=w/"pyproject.toml"
raw=p.read_bytes()
find=b'include = ["trader", "trader.*", "trader_*"]\n'
assert raw.count(find)==1
raw=raw.replace(find,find+b'exclude = ["trader_dash.static", "trader_dash.static.*"]\n')
marker=b'"trader.store" = ["migrations/*.sql"]\n'
assert raw.count(marker)==1
raw=raw.replace(marker,marker+b'"trader_dash" = [\n  "static/index.html",\n  "static/app.css",\n  "static/app.js",\n  "static/PROVENANCE.json",\n  "static/fonts/ArabicSans.woff2",\n  "static/fonts/OFL.txt",\n]\n')
tomllib.loads(raw.decode("utf-8"))
p.write_bytes(raw)
specs=[]
for name,media,kind in [
    ("index.html","text/html; charset=utf-8","SHELL"),
    ("app.css","text/css; charset=utf-8","HASHED_STATIC"),
    ("app.js","text/javascript; charset=utf-8","HASHED_STATIC"),
    ("fonts/ArabicSans.woff2","font/woff2","HASHED_STATIC"),
    ("fonts/OFL.txt","text/plain; charset=utf-8","HASHED_STATIC"),
    ("PROVENANCE.json","application/json","HASHED_STATIC"),
]:
    b=(static/name).read_bytes(); digest=sha(b)
    leaf=Path(name)
    route="/" if name=="index.html" else "/static/"+str(leaf.with_name(leaf.stem+"."+digest+leaf.suffix)).replace("\\","/")
    specs.append({"relative":list(leaf.parts),"route":route,"sha256":digest,"size":len(b),"media_type":media,"kind":kind})
(e/"CANDIDATE_ASSET6.json").write_bytes((json.dumps(specs,indent=2)+"\n").encode("utf-8"))
print(json.dumps(specs,indent=2))

