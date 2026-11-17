"""Pinned-source offline artifact qualification inside the native Linux runner only.

No vendor executable, model runtime, network request, extraction or installation is invoked.
Root owns the frozen source, mounted inputs, driver pin and outer receipt before dispatch.
"""

import hashlib
import json
import os
import signal
import subprocess
from pathlib import Path

OUT = Path("/p8-out")
PY = "/opt/venv/bin/python"
P8 = Path("/p8-input")
AGY = Path("/agy-input")
COMMAND_TIMEOUT_SECONDS = 1200
commands = []
items = []
active = None


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".partial")
    with temporary.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def logs_of(label):
    return {
        kind: {"file": label + "." + kind + ".log", "bytes": path.stat().st_size, "sha256": digest(path)}
        for kind in ("stdout", "stderr")
        if (path := OUT / (label + "." + kind + ".log")).exists()
    }


def failure(reason, status="FAILED"):
    record = {"status": status, "reason": reason, "active_command": active,
              "commands": commands, "completed_items": items,
              "provider_executed": False, "installed": False}
    write_json(OUT / "FAILURE.json", record)


def run(args, label):
    global active
    argv = [PY, "-I", *args]
    active = {"name": label, "command": argv, "status": "STARTED",
              "cwd": "/work", "timeout_seconds": COMMAND_TIMEOUT_SECONDS}
    write_json(OUT / (label + ".command.json"), active)
    process = None
    try:
        with (OUT / (label + ".stdout.log")).open("xb") as stdout, (OUT / (label + ".stderr.log")).open("xb") as stderr:
            process = subprocess.Popen(argv, cwd="/work", stdout=stdout, stderr=stderr, start_new_session=True)
            try:
                code = process.wait(timeout=COMMAND_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=30)
                raise
    except Exception as exc:
        active.update({"status": "TIMEOUT" if isinstance(exc, subprocess.TimeoutExpired) else "LAUNCH_OR_WAIT_FAILED",
                       "error_type": type(exc).__name__, "logs": logs_of(label)})
        write_json(OUT / (label + ".command.json"), active)
        commands.append(dict(active))
        failure(label + ": " + active["status"])
        raise
    active.update({"status": "EXITED", "returncode": code, "logs": logs_of(label)})
    write_json(OUT / (label + ".command.json"), active)
    commands.append(dict(active))
    if code:
        failure(label + ": NONZERO_EXIT")
        raise RuntimeError(label + " returned nonzero")
    try:
        raw = (OUT / (label + ".stdout.log")).read_text(encoding="utf-8")
        result = json.loads(raw)
        require(type(result) is dict, label + ": REPORT_OBJECT_REQUIRED")
    except Exception:
        failure(label + ": REPORT_JSON_INVALID")
        raise
    write_json(OUT / (label + ".json"), result)
    return result


def no_effects(report, model=False):
    require(report.get("executed") is False, "EXECUTED_FLAG")
    require(report.get("installed") is False, "INSTALLED_FLAG")
    require(report.get("signature_verified") is False, "SIGNATURE_FLAG")
    if model:
        require(report.get("loaded") is False, "LOADED_FLAG")
        require(report.get("installed_layout_measured") is False, "MODEL_LAYOUT_FLAG")
    else:
        require(report.get("installed_tree_measured") is False, "TREE_MEASURED_FLAG")


def progress():
    write_json(OUT / "PROGRESS.json", {"status": "IN_PROGRESS", "items": items, "commands": commands,
                                       "provider_executed": False, "installed": False})


def main():
    require(OUT.is_dir(), "OUTPUT_DIRECTORY_REQUIRED")
    require(not any((OUT / name).exists() for name in ("RESULT.json", "FAILURE.json", "PROGRESS.json")), "NEW_OUTPUT_REQUIRED")
    server = run(["scripts/deploy/qualify_ollama_server_artifact.py", "--artifact",
                  str(P8 / "ollama-0.40.3/ollama-linux-arm64.tar.zst")], "ollama-server-qualify")
    require(server.get("status") == "STATIC_OLLAMA_SERVER_QUALIFIED_RUNTIME_OPEN", "SERVER_STATUS")
    no_effects(server)
    require(server.get("archive_bytes") == 1558419074, "SERVER_SIZE")
    require(server.get("archive_sha256") == "5754700747a93ea14db88888f08072386d2da6fbf7dd75be19a684348b9f28b8", "SERVER_PIN")
    require(server.get("tar_bytes") == 2248079360, "SERVER_TAR_SIZE")
    require(type(server.get("members")) is list and len(server["members"]) == 51, "SERVER_CENSUS")
    require(server.get("binary", {}).get("class") == "ELF64" and server["binary"].get("machine") == "AArch64" and server["binary"].get("byte_order") == "little", "SERVER_ELF")
    items.append({"name": "ollama-server", "kind": "QUALIFIED_ARTIFACT", "report": server})
    progress()
    jobs = [("agy", ["scripts/deploy/build_cli_bundle.py", "--manifest", str(AGY / "linux_arm64.vendor-manifest.json"),
                     "--artifact", str(AGY / "agy-1.4.10-linux-arm64.vendor.tar.gz")],
             "scripts/deploy/verify_agy_bundle.py", False)]
    for provider, folder, filename in (("kimi_cli", "kimi-code-2.1.1", "kimi-code-linux-arm64.tar.gz"),
                                       ("codex_cli", "codex-0.162.1", "codex-aarch64-unknown-linux-musl.tar.gz"),
                                       ("copilot_cli", "copilot-1.0.95", "copilot-linux-arm64.tar.gz")):
        jobs.append((provider, ["scripts/deploy/build_pinned_cli_bundle.py", "--provider", provider,
                                "--artifact", str(P8 / folder / filename)], "scripts/deploy/verify_pinned_cli_bundle.py", False))
    jobs.append(("grok", ["scripts/deploy/build_grok_bundle.py", "--wrapper", str(P8 / "grok-1.0.52/grok-1.0.52.tgz"),
                          "--platform", str(P8 / "grok-1.0.52/grok-linux-arm64-1.0.52.tgz"), "--decoded-binary",
                          str(P8 / "grok-1.0.52/grok-linux-arm64.decoded.data")], "scripts/deploy/verify_grok_bundle.py", False))
    for name, model, folder in (("llama", "llama3.2:3b", "llama3.2-3b"), ("qwen", "qwen3.5:2b-q4_K_M", "qwen3.5-2b-q4_K_M")):
        jobs.append((name, ["scripts/deploy/build_ollama_model_bundle.py", "--model", model,
                           "--manifest", str(P8 / folder / "manifest.json"), "--blobs-dir", str(P8 / folder / "blobs")],
                     "scripts/deploy/verify_ollama_model_bundle.py", True))
    for name, build_command, verifier, model in jobs:
        paths = [OUT / (name + "-" + str(number) + ".tar.gz") for number in (1, 2)]
        builds = []
        for number, path in enumerate(paths, 1):
            record = run([*build_command, "--output", str(path)], name + "-build" + str(number))
            no_effects(record, model=model)
            expected = "BUNDLE_BUILT_RUNTIME_OPEN"
            require(record.get("status") == expected, name + ": BUILD_STATUS")
            builds.append(record)
        require(builds[0] == builds[1], name + ": BUILD_REPORT_MISMATCH")
        hashes = [digest(path) for path in paths]
        sizes = [path.stat().st_size for path in paths]
        require(hashes[0] == hashes[1] and sizes[0] == sizes[1], name + ": PHYSICAL_OUTPUT_MISMATCH")
        verified = []
        for number, path in enumerate(paths, 1):
            verify_command = [verifier, "--bundle", str(path)]
            if name == "grok":
                verify_command.append("--with-decoded-binary")
            record = run(verify_command, name + "-verify" + str(number))
            no_effects(record, model=model)
            expected = "BUNDLE_VERIFIED_RUNTIME_OPEN"
            require(record.get("status") == expected, name + ": VERIFY_STATUS")
            require(record.get("bundle_sha256") == hashes[number-1] == builds[number-1].get("bundle_sha256"), name + ": BUNDLE_HASH")
            require(record.get("bundle_bytes") == sizes[number-1] == builds[number-1].get("bundle_bytes"), name + ": BUNDLE_SIZE")
            require(record.get("tar_sha256") == builds[number-1].get("tar_sha256"), name + ": TAR_HASH")
            require(record.get("tar_bytes") == builds[number-1].get("tar_bytes"), name + ": TAR_SIZE")
            if name == "grok":
                require(record.get("installable") is False, "GROK_INSTALLABLE")
                require(record.get("decoded_binary_measured") is True, "GROK_DECODED_FLAG")
                require(record.get("decoded_binary_bytes") == 160670952, "GROK_DECODED_SIZE")
                require(record.get("decoded_binary_sha256") == "fc32410b6883c15a39b9f33ec04a6bfb7d070b383e5dbad7efbc48c787e5050d", "GROK_DECODED_SHA256")
                require(record.get("open_reason") == "INSTALLATION_AND_RUNTIME_OPEN", "GROK_OPEN_REASON")
                require(record.get("decoded_provenance") == "HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX", "GROK_PROVENANCE")
                require(record.get("tree_sha256") == builds[number-1].get("tree_sha256"), "GROK_LOGICAL_TREE")
                require(record.get("candidate_installed_tree_sha256") == builds[number-1].get("candidate_installed_tree_sha256"), "GROK_CANDIDATE_TREE")
            verified.append(record)
        require(verified[0] == verified[1], name + ": VERIFY_REPORT_MISMATCH")
        items.append({"name": name, "kind": "DOUBLE_BUILD_DOUBLE_VERIFY", "bundle_sha256": hashes[0],
                      "bytes": sizes[0], "builds": builds, "verifications": verified})
        progress()
        print(json.dumps({"name": name, "status": "DOUBLE_BUILD_DOUBLE_VERIFY", "sha256": hashes[0]}), flush=True)
    require(len(items) == 8 and len(commands) == 29, "INCOMPLETE_ARTIFACT_SET")
    write_json(OUT / "RESULT.json", {"status": "PASS", "scope": "OFFLINE_ARTIFACT_QUALIFICATION_ONLY",
                                    "items": items, "commands": commands, "provider_executed": False, "installed": False})


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if OUT.is_dir() and not (OUT / "FAILURE.json").exists():
            failure(type(exc).__name__ + ": " + str(exc))
        raise
