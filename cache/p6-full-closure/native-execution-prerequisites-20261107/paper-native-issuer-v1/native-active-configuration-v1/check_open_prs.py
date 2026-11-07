import concurrent.futures,hashlib,json,pathlib,subprocess
gh=r"C:/Program Files/GitHub CLI/gh.exe"
q=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1")
q.mkdir(parents=True,exist_ok=True)
def run(*args): return json.loads(subprocess.check_output([gh,*args],encoding="utf-8"))
prs=run("pr","list","--repo","prositesa/crypto","--state","open","--limit","100","--json","number,headRefName,headRefOid,title")
proposal=json.loads((q.parent/"NATIVE_ACTIVE_CONFIGURATION_FEE_PREFLIGHT_UID.json").read_text(encoding="utf-8"))
leased=[s.split(" (")[0].removeprefix("NEW ") for s in proposal["proposed_source_lease"]+proposal["proposed_tests"]]
def check(pr):
 files=run("api",f"repos/prositesa/crypto/pulls/{pr['number']}/files","--paginate")
 return {**pr,"files":[f["filename"] for f in files],"leased_intersection":sorted(set(leased)&{f["filename"] for f in files})}
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool: rows=list(pool.map(check,prs))
out={"format":"open-pr-file-ownership-preflight.v1","base":"f1d34c0b6e1a7f74a5f9023a36fa4939ed4d618e","all_open_count":len(prs),"exact_leased_paths":leased,"prs":rows,"note":"PR file intersections are historical/ownership candidates, not proof of current active writer. Explicit current node releases still required."}
p=q/"ALL_OPEN_PR_WRITER_CHECK.json";p.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"intersections":[{"pr":r["number"],"paths":r["leased_intersection"]} for r in rows if r["leased_intersection"]]},indent=2))

