"""Stage an immutable historical source packet without rewriting evolving author files."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
P = B / "core-runner-author-v1/checkpoint-006-final-base9"
E = B / "root-immutable-base9-preservation-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha((P / "CHECKPOINT.json").read_bytes()) == "a9282e8eeee961cbcd2778088d8a500bd36dc3067cf6c682e411f029e664f19c"
cp = json.loads((P / "CHECKPOINT.json").read_bytes())
assert len(cp["sources"]) == 9 and cp["literal_test_cases"] == 60
assert not E.exists()
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
source = {}
for name, row in cp["sources"].items():
    path = P / "SOURCE" / name
    assert ".." not in Path(name).parts and name.startswith(("src/", "tests/"))
    raw = path.read_bytes()
    assert sha(raw) == row["sha256"]
    ast.parse(raw.decode("utf-8"), filename=name)
    source[name] = raw
assert sha((W / "docs/spec/readme-answers.md").read_bytes()) == "3a4328dfd8e6f21398abd31b7feab3b4fcef4f33a93082c020573ee95d899b7a"
E.mkdir()
live_observed = {n: sha((W / n).read_bytes()) for n in source}
old_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
hf = W / "docs/HANDOFF.md"
old_hf = hf.read_bytes()
parts = old_hf.decode("utf-8").split("\n\n")
current = [i for i, para in enumerate(parts) if para.startswith("ANSWER ") and "CURRENTSTARTUP" in para]
assert len(current) == 1
parts[current[0]] = (
    "ANSWER 2026-11-13 TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP THISCOMMIT preserves IMMUTABLE BASE9 "
    "a9282e8 sourcepacket fromits exactSOURCE/raw files viaGitindex ONLY; evolvingauthorworkingfiles NOTrewritten/reset/rebased. "
    "All9indexed/committedblobs exactsnapshot (owner565b/runtimeb699/publisherc753/producerd7d6/query1f9f/clientd76/workerb9f/"
    "Coretest0af2/Runner3b7c), actualbase9static5775Ruff-format-Mypy9PASS and30functions60literalALLruntimeUNRUN. "
    "This is preservedBASE snapshot, NOTcurrentdenial/busy livecode qualification; liveCore3/newcontrols evolve independently. "
    "Original005scope-sealrefusal retained; branchinheritedanswers21c/base4a reconciledexactcanonical3a by2e9 "
    "withbothraws/diff/qualifiedexistinguserinstructions, all5effectivepinsnowmatchc70; no productScope/guardwaiver. "
    "Basefixesinclude helpercapsule/cleanupallrows/unknownsendbroken/exactSessionlatecleandebt/UTC-beforemaps/boundednotified/"
    "V2clientprimary; allcausalcontrolsUNRUN, no executedcure. Source20prod+new5nowauthored butNOTaccepted. "
    "CurrentCore3/SBox3 typeddenial live underCLAIMdb4a; unknown/genericprooflossHOLD unchanged. "
    "SBoxsource3WIP7932 preserved2e9, post-custodyraise correction/nativecausalcontrols+staticACTIVE; initialf0da76 preserved. "
    "OriginalAccountOperationOwner1 typedknownheldcompanion CLAIMbb653/545f active/Coreauthor, unknownowner/journal stillpropagate. "
    "Integratedbatch alsofound producerbound-proof retention afterobsoletecleanresults; sameCoreauthorboundedcleanup/controlACTIVE, "
    "alloutstandingUNKNOWN/currentpositive proof+Rootno-retry keys retained. Rootrecovery80d1sourcewired/newfactoryrestartcontrolUNRUN; "
    "Roota6econsumer/1d29oracle/primary2b0sourceC0 retained; MF32162fSTALEunderactualdenialdelta andmustrepinbeforegates. "
    "ONEintegratedsourcebatchACTIVE/final9+newnegativecontrols reviewpending. c990Timerfull4A7755PASS488e scopedoldinputonly. "
    "STARTUPUNHOOKED/VERSIONHELD/default/native/Homes/cohort/portal/release/full6OPEN. "
    "NEXT finalCore/SBox source/controlfreeze+MF/batchreview/pre-gate/realhealthy; Portal8proposal4837 afterwards. "
    "Latest54326syncLOCK_HELD/mirrorUNCONFIRMED/no break; trackedsource/docs pushed."
)
text = "\n\n".join(parts)
lines = text.splitlines()
rows = [i for i, l in enumerate(lines) if l.startswith("| P6 genuine current-account STARTUP STATUS vertical |")]
assert len(rows) == 1
lines[rows[0]] = (
    "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / CoreRunnertransport7 +SafeBoxcanary10 +Rootfinal3 / win-naji; "
    "codex/p6-current-status-startup | THISCOMMIT IMMUTABLEBASE9a928 snapshot stagedfromSOURCE/raw only/no livefilewrite, "
    "all9blobsexact/static5775PASS/30functions60casesUNRUN (historicalBASE notlivecodequalification). "
    "ActualdenialCore3/SBox3/newcontrols +typedknownAccountOpheld1 +obsoleteboundproofcleanup ACTIVE, packet007notfinal. "
    "Canonicalanswers3a reconciled2e9/5pinsvalid; scope-refusalpreserved. SBoxf0da76/Root62/sourcea6e/1d29/recovery80d1 retained/"
    "allruntimeUNRUN/MF321stale-needsrepin/integratedbatchACTIVE. c9907755boundedoldscopeGreenonly. "
    "STARTUPUNHOOKED/VERSION/default/native/cohort/portal/release/full6OPEN; nextfinalfreeze/MF/review/pre-gate/healthy. |"
)
summary = [i for i, l in enumerate(lines) if l.startswith("- حُفظ تنفيذSTATUS عند الإقلاع")]
assert len(summary) == 1
lines[summary[0]] = (
    "- حُفظ تنفيذSTATUS عند الإقلاع ونسخة ضوابطCore والمشغّل الستين مع نجاح فحوص مصدرها؛ لم تُشغّل بعد. "
    "تستمر ضوابط سحب الإذن والانشغال والتعافي وتنظيف الذاكرة قبل اعتماد المسار. البوابة والراوتر والقبول الكامل للمرحلة٦ باقية."
)
assert hf.read_bytes() == old_hf
temp = hf.with_name(hf.name + ".root-cas-tmp")
assert not temp.exists()
temp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
assert hf.read_bytes() == old_hf
os.replace(temp, hf)
objects = {}
for name, raw in source.items():
    hashed = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=W, input=raw, capture_output=True, check=True)
    oid = hashed.stdout.decode("ascii").strip()
    assert len(oid) == 40
    subprocess.run(["git", "update-index", "--add", "--cacheinfo", "100644", oid, name], cwd=W, check=True)
    assert subprocess.check_output(["git", "show", ":" + name], cwd=W) == raw
    objects[name] = oid
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=W, check=True)
staged = set(subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).decode("utf-8").splitlines())
assert staged <= set(source) | {"docs/HANDOFF.md"} and "docs/HANDOFF.md" in staged
subprocess.run(["git", "commit", "-m", "WIP: preserve immutable checked startup Core and runner baseline"], cwd=W, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=W).decode().strip()
count = len(subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD"], cwd=W).split(b"\0")) - 1
assert all(subprocess.check_output(["git", "show", "HEAD:" + name], cwd=W) == raw for name, raw in source.items())
subprocess.run(["git", "push", "origin", "HEAD:refs/heads/codex/p6-current-status-startup"], cwd=W, check=True)
assert subprocess.check_output(["git", "ls-remote", "origin", "refs/heads/codex/p6-current-status-startup"], cwd=W).decode().split()[0] == head
result = {
    "head": head, "tree": tree, "git_metadata_count": count, "parent": old_head,
    "immutable_source_sha256": {n: sha(raw) for n, raw in source.items()}, "git_objects": objects,
    "live_observed_before_no_rewrite": live_observed, "mode": "EXACT_HISTORICAL_INDEX_SNAPSHOT_NO_WORKTREE_SOURCE_WRITES",
    "all9_indexed_and_committed_exact": True, "remote_verified": True,
    "current_live_source_can_differ": "Authors continue declared denial/busy fixes; no reset/check-out/overwrite performed",
    "scope": "WIP_BASELINE_PRESERVATION_ONLY_NO_RUNTIME_OR_CURRENT_ACCEPTANCE",
}
(E / "SOURCE_COMMIT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"head": head, "tree": tree, "git_metadata_count": count, "all9_snapshot_blobs_exact": True, "remote_verified": True}))
