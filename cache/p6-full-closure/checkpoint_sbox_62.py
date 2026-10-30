import json
import pathlib
import subprocess

root = pathlib.Path("C:/Users/NSDAA/CRYPTO")
branch = root / ".claude/worktrees/wf_9d669769-6a3-9"
result_path = root / ".cache/p6-full-closure/sbox-attest-producer-v1/native-first/P6-SBOX-ATTEST-FIRST-c516-result.json"
result = json.loads(result_path.read_text(encoding="utf-8"))
assert result["qualified"] and result["exit"] == 0
assert result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 62}
assert result["archive_sha256"] == "8f6eca033cd4ec810afdb9139c08db48a9bd2911a7f63e51d3b449dbec492f81"
proof = "Actual SI6A new54+affected8 B62PASS0other on c5161046fe685561d8c87297c198391ee66face9 /1738/ZIP8f6eca03; raw21ff2ed7f9a4f830057df4f8d26aa2191c09a3b84105663b67068eeac3d3d3e8, source/ZIP/imageb04/Python3.14.8 held, result sbox-attest-producer-v1/native-first/P6-SBOX-ATTEST-FIRST-c516-result.json. SQLitecommit/firstidempotentACK/chunks/approvalloss/rollback/charterabsence/actualwronguidzero-requestbytes+Manifest/import/grantsPASS. Positivepaircustody/leasefixturesremainunit-only; actualSI5dispatch/mountP0/SI7charter/factory/wholephaseacceptanceOPEN."
summary = "- 2026-10-30: نجح فحص إيصال الحفظ وعميله وحدود الملفات والاستيراد:٦٢حالة بلا إخفاق. الإقرار لا يصدر قبل الحفظ الدائم؛ بقي توصيلSI5والميثاق والحساب وبدء التشغيل وقبول المرحلة والنشر. شواهد٣٢٠السابقة محفوظة ولا تُعاد."
for repo, canonical in ((branch, False), (root, True)):
    path = repo / "docs/HANDOFF.md"
    lines = path.read_text(encoding="utf-8").splitlines()
    first = next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
    lines[first] = summary
    for i,line in enumerate(lines):
        if line.startswith("- **P6 integrated startup CURRENT CLAIM") or line.startswith("- **Phase 6 CURRENT FULL CLOSURE"):
            line = line.replace("SI6A pairedproducer/client4 staticREADY54/nativeUNRUN", "SI6A pairedproducer/client4 actualB62PASS0other/c516/raw21ff2ed7")
            line = line.replace("ROOT nativeUNRUNnextnew54+affectedManifest/import/grant checks", "ROOT actualnativeB62PASS0other:54new+8affectedManifest/import/grant checks")
            lines[i] = line + " " + proof
        elif line.startswith("| Phase 6 full closure ("):
            lines[i] = line.replace("SI6A4staticREADY/nativeUNRUN", "SI6A4B62PASS0other/c516/raw21ff2ed7")
    row = "| P6 SI6A durable attestation producer and client | ROOT01a187fc / win-naji; integratedPR48 | " + proof + " |"
    matches = [i for i,line in enumerate(lines) if line.startswith("| P6 SI6A durable attestation producer and client |")]
    if matches:
        assert len(matches) == 1
        lines[matches[0]] = row
    else:
        ix = next(i for i,line in enumerate(lines) if line.startswith("| P6 helper production runtime |"))
        lines.insert(ix+1, row)
    path.write_text("\n".join(lines)+"\n", encoding="utf-8", newline="\n")
    for args in (("add", "docs/HANDOFF.md"), ("commit", "-m", "docs(p6): record durable attestation native qualification"), ("push", "origin", "main" if canonical else "claude/p6-attestd-runkinds")):
        subprocess.run(["git", *args], cwd=repo, check=True)
memory = pathlib.Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
lines = memory.read_text(encoding="utf-8").splitlines()
index = next(i for i,line in enumerate(lines) if line.startswith("CURRENT2026-10-30 user transfer:"))
lines[index] = lines[index].replace("SI6Apaired4staticREADY54/nativeUNRUN", "SI6Apaired4actualnativeB62PASS0other/c516/1738/ZIP8f6e/raw21ff2ed7; positivecustodyfixtureunit-only, actualSI5compositionstillOPEN") + " Newtest-onlyofflinefull-releasequalificationclaimedcdcb3a79d, signedowneractive; actualROexport+exactx86lockedwheelDATA, noARMwaiver."
memory.write_text("\n".join(lines)+"\n", encoding="utf-8", newline="\n")
