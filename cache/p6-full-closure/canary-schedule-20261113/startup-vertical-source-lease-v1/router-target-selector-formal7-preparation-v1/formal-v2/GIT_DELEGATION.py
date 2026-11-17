from pathlib import Path
import hashlib
import json
import os
import subprocess

P = Path(__file__).parent
F = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-target206-default-ba89f2ecc")
keys = ("GIT_EXTERNAL_DIFF", "GIT_DIFF_OPTS", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_GLOBAL")
present = {name: bool(os.environ.get(name)) for name in keys}
assert not any(present.values()), "external Git reader environment present"
env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
command = ["git", "-c", "core.fsmonitor=false", "-C", str(F)]
# Only technical key names are returned, never config bodies or values.
result = subprocess.run(command + ["config", "--name-only", "--get-regexp", r"^(diff\.external|core\.attributesfile)$"],
                        capture_output=True, env=env)
assert result.returncode in (0, 1)
assert not result.stdout.strip(), "external diff/attribute config requires separate proof"
paths = ["tests/unit/scaffold/test_linux_gate.py", "tests/unit/scaffold/test_linux_gate_router.py"]
attrs = subprocess.check_output(command + ["check-attr", "-z", "--cached", "--all", "--", *paths], env=env)
parts = attrs.rstrip(b"\0").split(b"\0")
assert len(parts) % 3 == 0
triples = [tuple(part.decode("utf-8") for part in parts[index:index+3]) for index in range(0, len(parts), 3)]
assert all(path in paths and attribute in ("text", "eol") and value in ("auto", "set", "lf")
           for path, attribute, value in triples), "external attribute reader requires separate proof"
out = {"status": "BOUNDED_GIT_DELEGATION_CONTEXT_QUALIFIED", "worktree": str(F),
       "environment_nonempty": present, "external_key_names": [], "effective_changed_test_attributes": triples,
       "attribute_raw_sha256": hashlib.sha256(attrs).hexdigest(),
       "limits": "No config bodies, values, credential keys or home files read directly. Source/history/physical proofs are separate."}
(P / "GIT_DELEGATION.json").write_bytes((json.dumps(out, indent=2) + "\n").encode("utf-8"))
print(json.dumps(out))
