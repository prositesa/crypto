"""Train simulation 2: like train_sim.py, but conflicts confined to coordination documents are resolved
mechanically (docs/HANDOFF.md -> the carrier's version, the current board; AGENTS.md, docs/spec/mistakes-ledger.md,
docs/spec/readme-answers.md and docs/evidence/* -> git merge-file --union of base/carrier/leaf). A leaf with any other
conflicted path is skipped and recorded. Objects only; no checkout. Writes JSON to argv[2].
"""
import json
import os
import subprocess
import sys
import tempfile

order = sys.argv[1].split(",")
heads = {}
for line in open(sys.argv[3], encoding="utf-8"):
    n, branch, head = line.split()
    heads[n] = (branch, head)
UNION = ("AGENTS.md", "docs/spec/mistakes-ledger.md", "docs/spec/readme-answers.md")
OURS = ("docs/HANDOFF.md",)


def git(*a, inp=None):
    return subprocess.run(["git", *a], capture_output=True, input=inp)


def blob(rev, path):
    r = git("cat-file", "blob", f"{rev}:{path}")
    return r.stdout if r.returncode == 0 else b""


ident = ["-c", "user.name=albalawin-stack", "-c", "user.email=albalawin-stack@users.noreply.github.com"]
carrier = git("rev-parse", "origin/main").stdout.decode().strip()
result = {"base": carrier, "merged": [], "skipped": [], "already": []}
for n in order:
    branch, head = heads[n]
    if git("merge-base", "--is-ancestor", head, carrier).returncode == 0:
        result["already"].append(n)
        continue
    r = git("merge-tree", "--write-tree", "--name-only", carrier, head)
    out = r.stdout.decode("utf-8", "replace").splitlines()
    tree = out[0].strip()
    files = []
    for l in out[1:]:
        if not l.strip():
            break
        files.append(l.strip())
    resolved = []
    if r.returncode == 1:
        code = [f for f in files if not (f in UNION or f in OURS or f.startswith("docs/evidence/"))]
        if code:
            result["skipped"].append({"pr": n, "branch": branch, "code_conflicts": code, "doc_conflicts": len(files) - len(code)})
            continue
        base = git("merge-base", carrier, head).stdout.decode().strip()
        idx = tempfile.mktemp(prefix="sim2idx")
        env = {**os.environ, "GIT_INDEX_FILE": idx}
        subprocess.run(["git", "read-tree", tree], env=env, check=True)
        for f in files:
            if f in OURS:
                data = blob(carrier, f)
            else:
                with tempfile.TemporaryDirectory() as d:
                    paths = []
                    for tag, rev in (("o", carrier), ("b", base), ("t", head)):
                        p = os.path.join(d, tag)
                        open(p, "wb").write(blob(rev, f))
                        paths.append(p)
                    subprocess.run(["git", "merge-file", "--union", *paths])
                    data = open(paths[0], "rb").read()
            oid = git("hash-object", "-w", "--stdin", inp=data).stdout.decode().strip()
            subprocess.run(["git", "update-index", "--cacheinfo", f"100644,{oid},{f}"], env=env, check=True)
            resolved.append(f)
        tree = subprocess.run(["git", "write-tree"], env=env, capture_output=True).stdout.decode().strip()
        os.remove(idx)
    msg = f"train56-sim2: merge PR{n} {branch} {head[:10]}" + (f" (docs resolved: {', '.join(resolved)})" if resolved else "")
    carrier = subprocess.run(["git", *ident, "commit-tree", tree, "-p", carrier, "-p", head, "-m", msg],
                             capture_output=True).stdout.decode().strip()
    result["merged"].append({"pr": n, "commit": carrier, "docs_resolved": resolved})
result["carrier"] = carrier
git("update-ref", "refs/heads/claude/train56-sim2", carrier)
json.dump(result, open(sys.argv[2], "w", encoding="utf-8"), indent=1)
prot = git("ls-tree", "-r", carrier).stdout.decode().count("007735c8c2f6")
print("merged", len(result["merged"]), "skipped", len(result["skipped"]), "already", len(result["already"]), "protected_blob_in_carrier", prot)
print("merged:", " ".join(m["pr"] for m in result["merged"]))
for s in result["skipped"]:
    print(f"#{s['pr']} code conflicts {len(s['code_conflicts'])}:", " ".join(s["code_conflicts"])[:260])
