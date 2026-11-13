from pathlib import Path
import datetime, hashlib, json, subprocess, sys
E=Path(__file__).parent
W=Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1")
EXPECTED={"src/trader/execution/engine.py":"c1f8646832ec8f2a7e745bcb1274dfc4f2725072a577be0a2f2275f1769e8c27","src/trader/execution/protection.py":"adba0821d16e073ad18a1496ea164fe1bf2961c0b9b98960d369ba2ca7c2c9b1","tests/unit/execution/test_async_slice_lifecycle.py":"4003682df557fb8a972e70c54119c2fdd70d7b308e8d94942bc581e49b3f517f","tests/unit/execution/test_protection.py":"c6f6f44949ca7d80d4885af3c921117b6ab27895b0d4685f498c0668333a8985"}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def context():
    result={}
    for root in ("src", "tests", "scripts", "tools"):
        for path in sorted((W/root).rglob("*.py")):
            if path.is_file(): result[path.relative_to(W).as_posix()]=sha(path)
    for name in ("pyproject.toml", "requirements.lock", "requirements-dev.lock"): result[name]=sha(W/name)
    return result
def dump(name, value): (E/name).write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8")
before={name:sha(E/"candidate"/name) for name in EXPECTED}; assert before==EXPECTED
ctx_before=context()
argv=[sys.executable,"-I","-B","-m","mypy","--no-incremental","--cache-dir",str(E/"mypy-cache")]
for name in EXPECTED: argv.extend(("--shadow-file",str(W/name),str(E/"candidate"/name)))
argv.extend(str(W/name) for name in EXPECTED)
start={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"argv":argv,"cwd":str(W),"physical_source_commit_reported_byRoot":"dff9d4d91b5f645d6afb0d32e1090b27a0a7ef28","physical_tree_reported_byRoot":"720f923d38295d7bab5143f732625481a9cc0bf6","candidate_before":before,"context_before":ctx_before,"runtime":"UNRUN"}
dump("MYPY1_START.json",start); print(json.dumps({"state":"STARTED","context_files":len(ctx_before),"candidates":before}),flush=True)
result=subprocess.run(argv,cwd=W,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
(E/"MYPY1.stdout.log").write_bytes(result.stdout); (E/"MYPY1.stderr.log").write_bytes(result.stderr)
after={name:sha(E/"candidate"/name) for name in EXPECTED}; ctx_after=context(); identity=before==after and ctx_before==ctx_after
receipt={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"exit":result.returncode,"identity_qualified":identity,"candidate_after":after,"context_after":ctx_after,"start_sha256":sha(E/"MYPY1_START.json"),"stdout_sha256":sha(E/"MYPY1.stdout.log"),"stderr_sha256":sha(E/"MYPY1.stderr.log"),"runtime":"UNRUN"}
dump("MYPY1_RESULT.json",receipt)
print(json.dumps({"state":"TERMINAL","exit":result.returncode,"identity_qualified":identity,"context_files":len(ctx_after),"result_sha256":sha(E/"MYPY1_RESULT.json"),"stdout":result.stdout.decode("utf-8"),"stderr":result.stderr.decode("utf-8")}),flush=True)
raise SystemExit(result.returncode if identity else 90)
