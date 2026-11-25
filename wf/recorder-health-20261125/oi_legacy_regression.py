"""Supplemental unchanged legacy suites in an owned Linux container, not qualification."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/oi-recovery-20261125"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--head", required=True)
parser.add_argument("--word-ban-variant", action="store_true",
                    help="explicit supplemental variant removing only obsolete source-word assertion")
args = parser.parse_args()
assert re.fullmatch("[0-9a-f]{40}", args.head)
assert subprocess.check_output(["git", "-C", str(args.source), "rev-parse", "HEAD"]).decode().strip() == args.head
suffix = "-word-ban-variant" if args.word_ban_variant else ""
stage = AREA / ("legacy-stage-" + args.head[:12] + suffix)
stage.mkdir()
members = {}
paths = ["tests/__init__.py", "tests/test_tape_recorder.py",
         "tests/test_tape_recorder_rev.py", "tests/stub/websockets.py"]
for name in paths + ["tape_recorder.py"]:
    source = args.source / "deploy/router/tape_recorder.py" if name == "tape_recorder.py" else CANON / ".cache/recorder" / name
    body = source.read_bytes()
    target = stage / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(body)
    members[name] = hashlib.sha256(body).hexdigest()
variant = None
if args.word_ban_variant:
    target = stage / "tests/test_tape_recorder_rev.py"
    before_test = target.read_bytes()
    needle = b'        self.assertNotIn("retention", source.lower())\n'
    assert before_test.count(needle) == 1
    after_test = before_test.replace(needle, b"", 1)
    target.write_bytes(after_test)
    variant = {"original_test_sha256": hashlib.sha256(before_test).hexdigest(),
               "variant_test_sha256": hashlib.sha256(after_test).hexdigest(),
               "only_removed_assertion": needle.decode().strip(),
               "kept": "all400day/count400/oldestgzip/KEEP_DAYS and every other legacy assertion",
               "original_RED_is_preserved": True, "not_original_suite_GREEN": True}
    members["tests/test_tape_recorder_rev.py"] = variant["variant_test_sha256"]
harness_path = CANON / ".cache/sync-router/docker_unittest.py"
harness = harness_path.read_bytes()
tree = ast.parse(harness)
image = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
             and any(isinstance(target, ast.Name) and target.id == "IMAGE" for target in node.targets))
assert re.fullmatch(r"python:3\.14-slim-trixie@sha256:[0-9a-f]{64}", image)
label = "binance-oi-legacy-" + args.head[:12] + suffix
cidfile = AREA / (label + ".cid")
assert not cidfile.exists()
stdout = AREA / (label + ".stdout.txt")
stderr = AREA / (label + ".stderr.txt")
command = ["docker", "create", "--cidfile", str(cidfile), "--label", "codex.owner=" + label,
           "--network", "none", "--pull=never", "--tmpfs", "/tmp", "-v", f"{stage}:/src:ro", image,
           "sh", "-c", "cp -r /src /tmp/w && cd /tmp/w && unset START_SCRIPT_TEST && "
           "python -I -B -m unittest discover -s tests -t ."]
env = dict(os.environ, MSYS_NO_PATHCONV="1")
create = subprocess.run(command, capture_output=True, env=env, timeout=60)
assert create.returncode == 0, create.stderr.decode(errors="replace")
cid = cidfile.read_text(encoding="ascii").strip()
assert re.fullmatch("[0-9a-f]{64}", cid) and create.stdout.decode().strip() == cid
def inspect():
    return json.loads(subprocess.check_output(["docker", "inspect", cid], timeout=30))[0]
before = inspect()
assert before["Id"] == cid and before["Config"]["Labels"]["codex.owner"] == label
assert before["Config"]["Image"] == image and before["HostConfig"]["NetworkMode"] == "none"
code = None
timed_out = False
cleanup = None
try:
    with stdout.open("xb") as out, stderr.open("xb") as err:
        child = subprocess.Popen(["docker", "start", "-a", cid], stdout=out, stderr=err, env=env,
                                 creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            code = child.wait(timeout=1800)
        except subprocess.TimeoutExpired:
            timed_out = True
            subprocess.run(["docker", "stop", "--time", "10", cid], check=True, timeout=30)
            code = child.wait(timeout=30)
    after = inspect()
    assert not after["State"]["Running"]
    assert after["Config"]["Labels"]["codex.owner"] == label and after["Id"] == cid
    assert not timed_out and code == after["State"]["ExitCode"]
finally:
    actual = inspect()
    assert actual["Id"] == cid and actual["Config"]["Labels"]["codex.owner"] == label
    assert not actual["State"]["Running"], "preserve active owned container; retirement unconfirmed"
    cleanup = subprocess.run(["docker", "rm", cid], capture_output=True, timeout=30)
    assert cleanup.returncode == 0
for name, expected in members.items():
    assert hashlib.sha256((stage / name).read_bytes()).hexdigest() == expected
result = {"status": ("SUPPLEMENTAL_LEXICAL_VARIANT_GREEN_NOT_ORIGINAL_OR_QUALIFICATION"
                     if variant else "SUPPLEMENTAL_LINUX_LEGACY_GREEN_NOT_QUALIFICATION") if code == 0 else "RED",
          "head": args.head, "members": members, "harness_sha256": hashlib.sha256(harness).hexdigest(),
          "harness_image": image, "container_id": cid, "container_image_id": before["Image"],
          "exit": code, "timed_out": timed_out, "owned_container_removed": cleanup.returncode == 0,
          "stdout_sha256": hashlib.sha256(stdout.read_bytes()).hexdigest(),
          "stderr_sha256": hashlib.sha256(stderr.read_bytes()).hexdigest(), "stage": str(stage),
          "production_test_or_mutation": False, "explicit_variant": variant}
with (AREA / (label + ".json")).open("xb") as stream:
    stream.write((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps(result))
raise SystemExit(code)
