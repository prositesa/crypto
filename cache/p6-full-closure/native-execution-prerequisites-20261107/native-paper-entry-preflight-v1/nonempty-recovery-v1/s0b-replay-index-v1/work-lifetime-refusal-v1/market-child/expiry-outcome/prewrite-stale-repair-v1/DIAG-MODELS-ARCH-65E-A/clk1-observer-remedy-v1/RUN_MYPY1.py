from pathlib import Path
import datetime, hashlib, json, subprocess, sys
E=Path(__file__).parent
W=Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1")
LOGICAL=("tests/unit/service/test_native_paper_initial_state.py", "tests/unit/service/test_native_paper_order_records.py")
EXPECTED=("a186d5ec34bf2955c606b2c961facc5dde3aa51e0723f02b0b77935206b28846", "c3b6b27250ceaac595ee20650c0871a48b337366f352990cbd5f928892b1f314")
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def context():
    result={}
    for root in ("src", "tests", "scripts", "tools"):
        for path in sorted((W/root).rglob("*.py")):
            if path.is_file(): result[path.relative_to(W).as_posix()]=sha(path)
    for name in ("pyproject.toml", "requirements.lock", "requirements-dev.lock"):
        result[name]=sha(W/name)
    return result
def dump(name, value): (E/name).write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8")
before={name:sha(E/"candidate"/name) for name in LOGICAL}
assert tuple(before.values())==EXPECTED
ctx_before=context()
argv=[sys.executable,"-I","-B","-m","mypy","--no-incremental","--cache-dir",str(E/"mypy-cache")]
for name in LOGICAL: argv.extend(("--shadow-file",str(W/name),str(E/"candidate"/name)))
argv.extend(str(W/name) for name in LOGICAL)
start={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"argv":argv,"cwd":str(W),"physical_source_commit_reported_byRoot":"ea1951a42fed2df1cc40ce67a6972b27ade60f86","physical_tree_reported_byRoot":"07c48026aad0b295b65f9855f643a1e03457820c","candidate_before":before,"context_before":ctx_before,"runtime":"UNRUN"}
dump("MYPY1_START.json",start)
print(json.dumps({"state":"STARTED","context_files":len(ctx_before),"candidates":before}),flush=True)
result=subprocess.run(argv,cwd=W,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
(E/"MYPY1.stdout.log").write_bytes(result.stdout); (E/"MYPY1.stderr.log").write_bytes(result.stderr)
after={name:sha(E/"candidate"/name) for name in LOGICAL}; ctx_after=context()
identity=before==after and ctx_before==ctx_after
receipt={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"exit":result.returncode,"identity_qualified":identity,"candidate_after":after,"context_after":ctx_after,"start_sha256":sha(E/"MYPY1_START.json"),"stdout_sha256":sha(E/"MYPY1.stdout.log"),"stderr_sha256":sha(E/"MYPY1.stderr.log"),"runtime":"UNRUN"}
dump("MYPY1_RESULT.json",receipt)
print(json.dumps({"state":"TERMINAL","exit":result.returncode,"identity_qualified":identity,"context_files":len(ctx_after),"result_sha256":sha(E/"MYPY1_RESULT.json"),"stdout":result.stdout.decode("utf-8"),"stderr":result.stderr.decode("utf-8")}),flush=True)
raise SystemExit(result.returncode if identity else 90)
