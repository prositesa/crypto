"""Prove proposed batch 2 (test_review_additions_inner.py) on Linux x64 in the gate image:
the whole union + BOTH proposed files PASS on the candidate bytes, each batch-2 test FAILS on
the mutant it targets, and the unchanged union suite alone does NOT kill that mutant.
The candidate tree is never written (copy in ./prove-inner/source).
Usage: python -I prove_inner.py <out.json>"""
import hashlib
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAND = HERE.parents[1]
WORK = HERE / "prove-inner"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
V = "src/trader_safebox/vault/"
T1 = "tests/safebox/vault/test_review_additions.py"
T2 = "tests/safebox/vault/test_review_additions_inner.py"
MUTANTS = [
    ("vault L30 drop $", V + "vault.py",
     'PREFIX_PATTERN: Final = r"^[a-z0-9_]{0,41}$"', 'PREFIX_PATTERN: Final = r"^[a-z0-9_]{0,41}"',
     "pattern_texts"),
    ("vault L34 drop $", V + "vault.py",
     'NAMESPACE_PATTERN: Final = r"^[a-z][a-z0-9_.-]{2,63}$"',
     'NAMESPACE_PATTERN: Final = r"^[a-z][a-z0-9_.-]{2,63}"', "pattern_texts"),
    ("vaultkey L103 return -> None", V + "vaultkey.py",
     "    except binascii.Error:\n        return None, KeyMalformedReason.CHARSET",
     "    except binascii.Error:\n        return None", "base64_error"),
    ("vaultkey L151 raise -> pass", V + "vaultkey.py",
     '            raise RuntimeError("vault key decoder returned no result")', "            pass",
     "decoder_without"),
    ("index_codec L109 return -> None", V + "index_codec.py",
     "def _entry_name(value: object) -> TypeGuard[str]:\n    if type(value) is not str:\n        return False",
     "def _entry_name(value: object) -> TypeGuard[str]:\n    if type(value) is not str:\n        return None",
     "name_guards"),
    ("index_codec L113 return -> None", V + "index_codec.py",
     "        validate_entry_name(value)\n    except InvalidNameError:\n        return False",
     "        validate_entry_name(value)\n    except InvalidNameError:\n        return None", "name_guards"),
    ("index_codec L119 return -> None", V + "index_codec.py",
     "def _namespace(value: object) -> TypeGuard[str]:\n    if type(value) is not str:\n        return False",
     "def _namespace(value: object) -> TypeGuard[str]:\n    if type(value) is not str:\n        return None",
     "name_guards"),
    ("index_codec L123 return -> None", V + "index_codec.py",
     "        validate_namespace(value)\n    except InvalidNameError:\n        return False",
     "        validate_namespace(value)\n    except InvalidNameError:\n        return None", "name_guards"),
    ("index_codec L326 Lt -> LtE", V + "index_codec.py",
     "and (len(token) < len(_UINT64_TEXT) or token <= _UINT64_TEXT)",
     "and (len(token) <= len(_UINT64_TEXT) or token <= _UINT64_TEXT)", "json_integer"),
    ("index_codec L360 And -> Or", V + "index_codec.py",
     "                type(decoded) is bytes\n                and len(decoded) <= maximum\n"
     "                and (exact is None or len(decoded) == exact)\n                and _b64_encode(decoded) == value",
     "                type(decoded) is bytes\n                or len(decoded) <= maximum\n"
     "                or (exact is None or len(decoded) == exact)\n                or _b64_encode(decoded) == value",
     "binary"),
    ("index_codec L375 Or -> And", V + "index_codec.py",
     "if type(plain) is not dict or set(plain) != _ENTRY_FIELDS:",
     "if type(plain) is not dict and set(plain) != _ENTRY_FIELDS:", "plain_shape"),
    ("index_codec L386 Or -> And", V + "index_codec.py",
     "if type(plain) is not dict or set(plain) != _TOP_FIELDS:",
     "if type(plain) is not dict and set(plain) != _TOP_FIELDS:", "plain_shape"),
    ("filevault L240 return -> None", V + "filevault.py",
     '    except Exception:  # noqa: BLE001 -- Fixed storage refusal without path/library detail.\n'
     '        return "STORAGE", None',
     '    except Exception:  # noqa: BLE001 -- Fixed storage refusal without path/library detail.\n'
     '        return None', "walk_ordinary"),
]
INNER = r'''import json, os, shutil, subprocess, sys
from pathlib import Path
cases = json.loads(Path("/control/cases.json").read_text())
for case in cases:
    root = Path("/tmp/source")
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree("/source", root)
    for p in [root, *root.rglob("*")]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    if case["file"]:
        shutil.copyfile("/variants/" + case["variant"] + ".py", root / case["file"])
    for p in Path("/vault-test").iterdir():
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONDONTWRITEBYTECODE="1")
    shutil.rmtree("/tmp/basetemp", ignore_errors=True)
    done = subprocess.run(["/opt/venv/bin/python", "-m", "pytest", "-p", "no:cacheprovider", "-q", "--no-header",
                           "--basetemp=/tmp/basetemp", *case["args"]], cwd=root, env=env, capture_output=True,
                          timeout=900)
    out = done.stdout.decode("utf-8", "replace").splitlines()
    print("RES " + json.dumps({"id": case["id"], "exit": done.returncode,
          "failed": [l[:200] for l in out if l.startswith(("FAILED", "ERROR"))][:6],
          "tail": [l for l in out if l.strip()][-1:]}), flush=True)
'''


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK)
    src = WORK / "source"
    shutil.copytree(CAND / "tree", src, ignore=shutil.ignore_patterns("__pycache__"))
    ini = subprocess.run(["git", "-C", WT, "show", "31925f6e:tests/safebox/pytest.ini"],
                         capture_output=True, check=True).stdout
    (src / "tests/safebox/pytest.ini").write_bytes(ini)
    for name in ("test_review_additions.py", "test_review_additions_inner.py"):
        shutil.copyfile(HERE / "proposed" / name, src / "tests/safebox/vault" / name)
    (WORK / "variants").mkdir()
    union = ["tests/safebox/vault", "tests/safebox/test_duration.py"]
    cases = [{"id": "candidate-union-plus-both", "file": None, "variant": None, "mutant": "none",
              "args": union}]
    for n, (desc, rel, old, new, flt) in enumerate(MUTANTS, 1):
        original = (CAND / "tree" / rel).read_text(encoding="utf-8")
        assert original.count(old) == 1, desc
        vid = f"M{n:02d}"
        (WORK / "variants" / f"{vid}.py").write_text(original.replace(old, new), encoding="utf-8")
        cases.append({"id": vid, "file": rel, "variant": vid, "mutant": desc, "args": [T2, "-k", flt]})
        cases.append({"id": vid + "-union", "file": rel, "variant": vid,
                      "mutant": desc + " (unchanged union only)",
                      "args": [*union, "--ignore", T1, "--ignore", T2]})
    (WORK / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    (WORK / "inner.py").write_text(INNER, encoding="utf-8")
    command = [
        "docker", "run", "--rm", "--pull=never", "--name", "si3-review-inner-" + uuid.uuid4().hex[:10],
        "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000",
        "--memory", "2g", "--cpus", "2", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
        "--tmpfs", "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",
        "--mount", f"type=bind,source={src},target=/source,readonly",
        "--mount", f"type=bind,source={WORK / 'variants'},target=/variants,readonly",
        "--mount", f"type=bind,source={WORK},target=/control,readonly",
        "--workdir", "/tmp", "--env", "LC_ALL=C.UTF-8", "--env", "HOME=/tmp",
        "--entrypoint", "/opt/venv/bin/python", IMAGE, "-I", "-B", "/control/inner.py",
    ]
    done = subprocess.run(command, capture_output=True, check=False, timeout=5400)
    rows = [json.loads(x[4:]) for x in done.stdout.decode("utf-8", "replace").splitlines()
            if x.startswith("RES ")]
    meta = {c["id"]: c["mutant"] for c in cases}
    for r in rows:
        r["mutant"] = meta.get(r["id"], "?")
        if r["id"].startswith("candidate"):
            r["outcome"] = "BASELINE_GREEN" if r["exit"] == 0 else "BASELINE_RED"
        elif r["id"].endswith("-union"):
            r["outcome"] = "SURVIVES_UNION" if r["exit"] == 0 else "KILLED_BY_UNION"
        else:
            r["outcome"] = "KILLED_BY_PROPOSED_TEST" if r["exit"] != 0 else "NOT_KILLED"
    record = {"proposed_sha256": {n: hashlib.sha256((HERE / "proposed" / n).read_bytes()).hexdigest()
                                  for n in ("test_review_additions.py", "test_review_additions_inner.py")},
              "image": IMAGE, "container_exit": done.returncode, "results": rows,
              "stderr_tail": done.stderr.decode("utf-8", "replace")[-800:]}
    Path(sys.argv[1]).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r['outcome']:24s} {r['id']:10s} {r['mutant'][:60]:60s} {r['tail']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
