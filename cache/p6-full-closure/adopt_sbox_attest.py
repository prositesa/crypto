import ast
import hashlib
import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
repo = ROOT / ".claude/worktrees/wf_9d669769-6a3-9"
evidence = ROOT / ".cache/p6-full-closure/sbox-attest-producer-v1"
ready = json.loads((evidence / "ready-static.json").read_text(encoding="utf-8"))
files = ready["files_sha256"]
for rel, expected in files.items():
    data = (repo / rel).read_bytes()
    assert hashlib.sha256(data).hexdigest() == expected, rel
    assert b"\r\n" not in data, rel
    tree = ast.parse(data.decode("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert "request" not in [item.strip() for item in node.args[0].value.split(",")], rel

manifest = repo / "src/trader_safebox/data/MANIFEST.toml"
old = manifest.read_text(encoding="utf-8")
updated = old
for rel, sha in files.items():
    assert f'path = "{rel}"' not in old, rel
    updated += f'\n[[file]]\npath = "{rel}"\nkind = "FILE"\nsha256 = "{sha}"\n'
manifest.write_text(updated, encoding="utf-8", newline="\n")

scope = repo / "tests/architecture/rules/scope_sb.py"
old_scope = scope.read_text(encoding="utf-8")
marker = "SB_GRANTS: tuple[Grant, ...] = (\n"
assert old_scope.count(marker) == 1
rows = ""
for detail, reason in (
    ("imports socket", "Authenticate only the fixed sbox AF_UNIX endpoint before any request byte."),
    ("calls sock_connect", "Connect only the protected read-only sbox attest socket with explicit PA mode."),
    ("calls sock_sendall", "Send bounded SI5 attest chunks or charter.get only after kernel peer uid1010."),
    ("calls sock_recv", "Read bounded strict SI5 replies and require the exact durable commit ACK."),
):
    rows += ('    Grant(\n        "src/trader_safebox/attestd/sbox_client.py",\n'
             '        "SCOPE-NET",\n' + f'        "{detail}",\n'
             '        SB_PLAN + " 4.7; SI6A durable attestation and stored charter transport",\n'
             f'        "{reason}",\n    ),\n')
scope.write_text(old_scope.replace(marker, marker + rows, 1), encoding="utf-8", newline="\n")

venv = str(ROOT / ".venv/Scripts/python.exe")
checks = []
for argv in (
    [venv, "-m", "ruff", "check", "--no-cache", "--output-format", "concise", str(scope)],
    [venv, "-m", "ruff", "format", "--check", str(scope)],
):
    result = subprocess.run(argv, cwd=repo, check=False, text=True, encoding="utf-8", capture_output=True)
    checks.append({"argv": argv, "exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr})
    if result.returncode:
        (evidence / "root-metadata-static-failure.json").write_text(json.dumps(checks, indent=2)+"\n", encoding="utf-8", newline="\n")
        print(result.stdout, result.stderr)
        raise SystemExit(result.returncode)

handoff = repo / "docs/HANDOFF.md"
lines = handoff.read_text(encoding="utf-8").splitlines()
first = next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first] = "- 2026-10-30: حُفظ منتج إيصال الحفظ الدائم وعميله؛ لا يُعلن نجاحًا قبل اكتمال المعاملة وتطابق الإيصال. فحوص المصدر ناجحة، وفحصLinuxللملفات الجديدة وحدودها هو التالي؛ ربطSI5وميثاقSI7ومصنع التشغيل ما زالت مفتوحة."
prefix = "- **P6 integrated startup CURRENT CLAIM"
matches = [i for i,line in enumerate(lines) if line.startswith(prefix)]
assert len(matches) == 1
lines[matches[0]] += " ADOPTED exactSI6A4 (receipt sbox-attest-producer-v1/ready-static.json): actualexistingSQLiteWALFULL commit-beforeexactACK, immutablecall_id+retryoriginalrecv_ns, strictboundedchunksunderunchanged65536framecap/512KiBcallcap, actualSI4SPKIfingerprint, genuinecharterportabsentHELD, fixedsboxkerneluid1010beforebytes/PA2missingkeyownerHELD. MANIFEST4FILErows+ONLY4exactnonrestrictedNETrows; allpreviousrestrictedpins/stdlib/oldtestsheld. Agentstatic4GREEN54literalcases; ROOT nativeUNRUNnextnew54+affectedManifest/import/grant checks. Syntheticpositivecustody/leasefixturesunitONLY; no actualSI5dispatch/targetauth/factory acceptance."
row = "| P6 SI6A durable attestation producer and client | ROOT01a187fc / win-naji; integratedPR48 | Exact4source staticGREEN/new54literalcases/nativeUNRUN; source receipt sbox-attest-producer-v1. Real SQLite commit/immutable ACK+chunk/protected approval identity, actual wrong-uid refusal control; positivepairs explicitlysyntheticcustody/lease. ActualSI5handlercomposition/SI7charter/factory/P0target/whole6OPEN. |"
assert not any(line.startswith("| P6 SI6A durable attestation producer and client |") for line in lines)
index = next(i for i,line in enumerate(lines) if line.startswith("| P6 attestd production startup |"))
lines.insert(index + 1, row)
handoff.write_text("\n".join(lines)+"\n", encoding="utf-8", newline="\n")

receipt = {"source": files, "source_LF_bytes_exact": True, "manifest_added_FILE_only": list(files), "scope_NET_grants": ["imports socket", "calls sock_connect", "calls sock_sendall", "calls sock_recv"], "previous_metadata_preimage_sha256": {"MANIFEST": hashlib.sha256(old.encode()).hexdigest(), "scope_sb": hashlib.sha256(old_scope.encode()).hexdigest()}, "metadata_checks": checks, "native_status": "UNRUN", "remaining": ready["remaining"]}
(evidence / "root-adoption.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+"\n", encoding="utf-8", newline="\n")
for argv in (["git", "add", *files, "src/trader_safebox/data/MANIFEST.toml", "tests/architecture/rules/scope_sb.py", "docs/HANDOFF.md"], ["git", "commit", "-m", "feat(p6): persist attest frames before issuing exact durable acknowledgements"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(argv, cwd=repo, check=True)
