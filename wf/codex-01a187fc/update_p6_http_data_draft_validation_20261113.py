"""Update draft validation to the measured complete affected results."""
from pathlib import Path
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/current-component-drafts-20261113"
V = E / "terminal-validation-v2"
assert not V.exists()
V.mkdir()
gh = "C:/Program Files/GitHub CLI/gh.exe"
specs = [
    (190, "p6-portal-request-admission",
     "The original formal complete affected8 leg is running as PRE-P6-HTTP-ADMISSION-A; no terminal result yet.",
     "The original formal complete affected8 Linux x86_64/Python3.14.8 leg passed3253 with CLEAN source receipt, zero other outcomes and all2503 included entries unchanged (74c19cb7...)."),
    (191, "p6-current-status-data",
     "Original formal affected17 is running as PRE-P6-CURRENT-STATUS-DATA-A with no terminal result yet.",
     "Original formal complete affected17 Linux x86_64/Python3.14.8 leg passed8907 with CLEAN source receipt, zero other outcomes and all2501 included entries unchanged (259c4999...)."),
]
records = []
for number, folder, old, new in specs:
    body = (E / (folder + ".md")).read_text(encoding="utf-8")
    assert body.count(old) == 1
    body = body.replace(old, new, 1)
    path = V / (folder + ".md")
    path.write_text(body, encoding="utf-8", newline="\n")
    expected = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=R / ".claude/worktrees" / folder, text=True).strip()
    query = [gh, "pr", "view", str(number), "--repo", "prositesa/crypto", "--json", "headRefOid,headRefName,isDraft,url"]
    before = json.loads(subprocess.check_output(query, cwd=R, encoding="utf-8"))
    assert before["headRefOid"] == expected and before["headRefName"] == "codex/" + folder and before["isDraft"]
    subprocess.run([gh, "pr", "edit", str(number), "--repo", "prositesa/crypto", "--body-file", str(path)], cwd=R, check=True)
    after = json.loads(subprocess.check_output(query, cwd=R, encoding="utf-8"))
    assert before == after
    records.append(after)
    (V / "VERIFIED_UPDATES.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8", newline="\n")
print("DRAFT190_191_MEASURED_VALIDATION_UPDATED_NO_MERGE")
