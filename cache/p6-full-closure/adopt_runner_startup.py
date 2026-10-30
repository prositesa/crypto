import hashlib
import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
repo = pathlib.Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
evidence = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/runner-startup-v1")
receipt = json.loads((evidence / "ready-static.json").read_text(encoding="utf-8"))
for name, sha in receipt["owned_files"].items():
    data = (repo / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == sha, name
    assert b"\r" not in data, name
for name, sha in receipt["inputs"].items():
    assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == sha, name
assert hashlib.sha256((repo / "tests/unit/brain/test_invocation_session.py").read_bytes()).hexdigest() == receipt["original_receiver_test_sha256"]
dockerfile = repo / "deploy/router/Dockerfile"
data = dockerfile.read_bytes().replace(b"\r\n", b"\n")
marker = b"COPY --chmod=0644 brain_spawn_helper.py brain_root_policy.py brain_release.py /usr/local/lib/trader-vps/\n"
assert data.count(marker) == 1 and b"COPY --chmod=0644 brain_startup.py" not in data
dockerfile.write_bytes(data.replace(marker, marker + b"COPY --chmod=0644 brain_startup.py /usr/local/lib/trader-vps/\n", 1))
ignore = repo / "deploy/router/.dockerignore"
data = ignore.read_bytes().replace(b"\r\n", b"\n")
assert b"!brain_startup.py" not in data
ignore.write_bytes(data + b"!brain_startup.py\n")
handoff = repo / "docs/HANDOFF.md"
lines = handoff.read_text(encoding="utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " Runnerstartup6 exactadopted receipt runner-startup-v1/ready-static: startup86aba2d6/main2e1ceffe/invocationf0a6cfe3/IMAGE79447142/tests a4a9e9ee+a8db1915; static6GREEN/allinputpinsheld/fixedscope17methods+oldreceivertestbyteexact. Realprocess_guard/nativeUID/nonce andprotectedactualVERSIONobservationthroughroothelperUID1120, independentlyobservedtree/version notdesiredpins, boundedownedmediatorreap/helddebt. ActualCoreauthenticatedcomposite suppliespercallaccount afterReplayGuard (NOTcredentialHOMEbinding). RootASTscopelawpreflightnew3srcZEROfindings, no inventedunusedctypesgrant. DockerCOPY+allowlist addsONLYfixedIMAGE brain_startup.py (noexecution/gluefactoryyet). NEXT new63+failedmanifest/nativeaffectedreceiver/architecture, then actualCorepin/sharedprojection/finitepolicy/controls/signin/canary/accounts/SI9/wheels/target/fullgate/review/verifiedmerge/release/deploy."
newrow = "| P6 runner and IMAGE startup observation | ROOT01a187fc / win-naji; integratedPR48 | Exact6source receipt runner-startup-v1/ready-static/staticGREEN; protectedactualVERSION/tree/roothelperUID1120 + guardedproviderboot/deferredaccount. Fixedscopeoldtestbyteexact; no Corepin/sharedprojection/IMAGEfinitepolicy/control/accountcredentialbinding yet. Native63UNRUN/sourcependingbatchreview; full6OPEN. |"
matches = [i for i, line in enumerate(lines) if line.startswith("| P6 runner and IMAGE startup observation |")]
assert not matches
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 attestd production startup |"))
lines.insert(i + 1, newrow)
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[i] = "- 2026-10-30: حُفظ بدء المشغّل وقياس نسخةCLIوالشجرة فعليًا عبر المساعد، مع حمايةLinuxوربط الحساب بطلبCoreالمصادق عليه. فحوصه الساكنة ناجحة؛ التالي فحوصLinuxللمصدر الجديد ثم الربط والقبول والنشر."
handoff.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
files = [*receipt["owned_files"], "deploy/router/Dockerfile", "deploy/router/.dockerignore", "docs/HANDOFF.md"]
for argv in (["git", "add", *files], ["git", "commit", "-m", "feat(p6): bootstrap runner from measured IMAGE installation facts"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(argv, cwd=repo, check=True)
