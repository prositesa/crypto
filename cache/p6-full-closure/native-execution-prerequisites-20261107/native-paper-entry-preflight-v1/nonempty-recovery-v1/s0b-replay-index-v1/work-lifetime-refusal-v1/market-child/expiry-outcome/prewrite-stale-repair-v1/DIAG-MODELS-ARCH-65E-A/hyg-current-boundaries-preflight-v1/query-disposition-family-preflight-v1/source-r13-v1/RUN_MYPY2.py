from pathlib import Path
import datetime,hashlib,json,subprocess,sys
E=Path(__file__).parent;W=Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1")
EXPECTED={'src/trader/risk/native_paper.py': '94e4df722c1dcf74ce29a0d05968fe2361db98647a125fff0f1705689ce6ccd8', 'src/trader/store/repos/paper.py': 'fcdbb8533cdb408872112a66ef54cc598acf14d2e8259157e8d21a17be1f5cef', 'tests/unit/service/test_native_paper_query_lifecycle.py': 'a93b3de9a748cb2b090510aa19817a45def2ccb432264e9f9055d8c5acba8453'}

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
start={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"argv":argv,"cwd":str(W),"Root_frozen_product_head":"Root R13 8e043873b2 / product395082f6","Root_frozen_product_tree":"product4234d7","candidate_before":before,"context_before":ctx,"canonical_Mypy_slot":"maintenance and recovery_source independently confirmed slot free for R13; no overlap; three-builder amendment31750353; source2 STATIC2 and test STATIC1 PASS with exact body/raw inverse R2 before typing","runtime":"UNRUN"}
dump("MYPY2_START.json",start);print(json.dumps({"state":"STARTED","context_files":len(ctx),"candidate":before}),flush=True)
done=subprocess.run(argv,cwd=W,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
(E/"MYPY2.stdout.log").write_bytes(done.stdout);(E/"MYPY2.stderr.log").write_bytes(done.stderr)
after={n:sha(E/"candidate"/n)for n in EXPECTED};ctx_after=context();identity=before==after and ctx==ctx_after
result={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"exit":done.returncode,"identity_qualified":identity,"candidate_after":after,"context_after":ctx_after,"start_sha256":sha(E/"MYPY2_START.json"),"stdout_sha256":sha(E/"MYPY2.stdout.log"),"stderr_sha256":sha(E/"MYPY2.stderr.log"),"runtime":"UNRUN"}
dump("MYPY2_RESULT.json",result);print(json.dumps({"state":"TERMINAL","exit":done.returncode,"identity_qualified":identity,"context_files":len(ctx_after),"receipt_sha256":sha(E/"MYPY2_RESULT.json"),"stdout":done.stdout.decode("utf-8"),"stderr":done.stderr.decode("utf-8")}),flush=True)
raise SystemExit(done.returncode if identity else 90)
