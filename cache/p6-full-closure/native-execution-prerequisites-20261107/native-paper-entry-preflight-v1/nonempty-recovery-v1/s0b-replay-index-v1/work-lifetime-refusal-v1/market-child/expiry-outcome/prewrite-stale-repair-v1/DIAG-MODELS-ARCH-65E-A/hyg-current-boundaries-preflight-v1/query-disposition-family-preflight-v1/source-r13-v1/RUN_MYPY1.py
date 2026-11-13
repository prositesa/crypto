from pathlib import Path
import datetime,hashlib,json,subprocess,sys
E=Path(__file__).parent;W=Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1")
EXPECTED={"src/trader/risk/native_paper.py":"e1d4b83880246cdc164a7367dcf23a3260edca0ea5ef32ea50969dcfd2aaa8a4","src/trader/store/repos/paper.py":"f054275fe6af34852ca4567e5ca053bb5ce58dddefe475a9306de0117f577c9c"}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def context():
    result={}
    for root in("src","tests","scripts","tools"):
        for p in sorted((W/root).rglob("*.py")):
            if p.is_file():result[p.relative_to(W).as_posix()]=sha(p)
    for n in("pyproject.toml","requirements.lock","requirements-dev.lock"):result[n]=sha(W/n)
    return result
def dump(n,x):(E/n).write_text(json.dumps(x,indent=2)+"\n",encoding="utf-8")
before={n:sha(E/"candidate"/n)for n in EXPECTED};assert before==EXPECTED
ctx=context();argv=[sys.executable,"-I","-B","-m","mypy","--no-incremental","--cache-dir",str(E/"mypy-cache")]
for n in EXPECTED:argv.extend(("--shadow-file",str(W/n),str(E/"candidate"/n)))
argv.extend(str(W/n)for n in EXPECTED)
start={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"argv":argv,"cwd":str(W),"Root_frozen_product_head":"Root R13 8e043873b2 / product395082f6","Root_frozen_product_tree":"product4234d7","candidate_before":before,"context_before":ctx,"canonical_Mypy_slot":"maintenance and recovery_source independently confirmed slot free for R13; no overlap; Ruff RED1 remains unqualified and preserved","runtime":"UNRUN"}
dump("MYPY1_START.json",start);print(json.dumps({"state":"STARTED","context_files":len(ctx),"candidate":before}),flush=True)
done=subprocess.run(argv,cwd=W,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
(E/"MYPY1.stdout.log").write_bytes(done.stdout);(E/"MYPY1.stderr.log").write_bytes(done.stderr)
after={n:sha(E/"candidate"/n)for n in EXPECTED};ctx_after=context();identity=before==after and ctx==ctx_after
result={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"exit":done.returncode,"identity_qualified":identity,"candidate_after":after,"context_after":ctx_after,"start_sha256":sha(E/"MYPY1_START.json"),"stdout_sha256":sha(E/"MYPY1.stdout.log"),"stderr_sha256":sha(E/"MYPY1.stderr.log"),"runtime":"UNRUN"}
dump("MYPY1_RESULT.json",result);print(json.dumps({"state":"TERMINAL","exit":done.returncode,"identity_qualified":identity,"context_files":len(ctx_after),"receipt_sha256":sha(E/"MYPY1_RESULT.json"),"stdout":done.stdout.decode("utf-8"),"stderr":done.stderr.decode("utf-8")}),flush=True)
raise SystemExit(done.returncode if identity else 90)
