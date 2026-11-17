"""Reviewed host DATA helper; Materialize is explicit and never executes the saved bytes."""
import argparse
import hashlib
import json
import stat
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUNTIME = Path("C:/Users/NSDAA/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/powershell")
SOURCES = {'Measure-GrokPayload.cs': 'fe514fdfc70f022c466182d6a741e8f501162b03dc6932c34ce345931debff40', 'measure_grok_payload.ps1': 'abc0a09ea65e05f8cfce02988f0b2acf146a1b18f18c6842833c6f28b0bf7ff1'}
RUNTIME_FILES = {'pwsh.exe': '362a356ce7f0940ec74f73a8fc2c990a2cc24a38a11c90bbd8eca947110ad139', 'System.IO.Compression.Brotli.dll': 'f6ac00e499ec8f6cd60e092c83391ea9bc176baabed66e9479ddcea796de3448', 'System.IO.Compression.dll': '99fc38bd6a7defd709b7459ff7e454543c15442d1c295238094504b6301a1050', 'System.IO.Compression.Native.dll': '5869c7b088d1886f19f91b8be0d4b6db89ddb07dcfb02fb7dd759c92ef722919'}
DATA = Path("C:/Users/NSDAA/CRYPTO/.cache/p8-cli-artifacts/grok-1.0.52/grok-linux-arm64.decoded.data")
EXPECTED_BYTES = 160670952
EXPECTED_SHA256 = "fc32410b6883c15a39b9f33ec04a6bfb7d070b383e5dbad7efbc48c787e5050d"
EXPECTED_HEADER = "7f454c460201010000000000000000000200b70001000000006b3a02000000004000000000000000a89f93090000000000000000400038000a00400015001400"


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def observe_data():
    try:
        before = DATA.lstat()
    except FileNotFoundError:
        return {"exists": False}
    if not stat.S_ISREG(before.st_mode) or stat.S_ISLNK(before.st_mode):
        return {"exists": True, "regular": False}
    with DATA.open("rb") as stream:
        header = stream.read(64).hex()
    sha = digest(DATA)
    after = DATA.lstat()
    same = (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns) == (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
    return {"exists": True, "regular": True, "bytes": after.st_size, "sha256": sha, "header64": header, "identity_unchanged": same}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("Selfcheck", "Measure", "Materialize"), nargs="?", default="Selfcheck")
    args = parser.parse_args()
    filename = {"Selfcheck":"HOST_MATERIALIZER_SELF_CHECK.json", "Measure":"HOST_MATERIALIZER_MEASUREMENT.json", "Materialize":"HOST_DATA_MATERIALIZATION.json"}[args.mode]
    output = BASE / filename
    if output.exists():
        raise RuntimeError("existing evidence is never overwritten")
    driver_before = digest(Path(__file__))
    before = {name:digest(BASE/name) for name in SOURCES}
    libraries = {name:digest(RUNTIME/name) for name in RUNTIME_FILES}
    if before != SOURCES or libraries != RUNTIME_FILES:
        raise RuntimeError("reviewed source/runtime identity mismatch")
    existing = DATA.exists() or DATA.is_symlink()
    if args.mode == "Materialize" and existing:
        record = {"status":"REFUSED", "reason":"DATA_ALREADY_EXISTS", "mode":args.mode,
                  "data_state":"PRESERVED_EXISTING", "helper_source_sha256":before,
                  "helper_source_after_sha256":{name:digest(BASE/name) for name in SOURCES},
                  "runtime_sha256":libraries,"runtime_after_sha256":{name:digest(RUNTIME/name) for name in RUNTIME_FILES},
                  "driver_sha256":driver_before,"driver_after_sha256":digest(Path(__file__)),
                  "product_executed":False,"installed":False}
        with output.open("x",encoding="utf-8") as stream:
            json.dump(record,stream,sort_keys=True,indent=2)
            stream.write("\n")
        raise SystemExit(1)
    command = [str(RUNTIME/"pwsh.exe"), "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(BASE/"measure_grok_payload.ps1"), "-Mode", args.mode]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    try:
        stdout, stderr = process.communicate(timeout=210)
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate(timeout=10)
        result = {"status":"REFUSED", "reason":"HOST_HELPER_TIMEOUT"}
    else:
        try:
            result = json.loads(stdout.decode("utf-8"))
        except (ValueError, UnicodeError):
            result = {"status":"REFUSED", "reason":"HOST_HELPER_OUTPUT"}
    after = {name:digest(BASE/name) for name in SOURCES}
    library_after = {name:digest(RUNTIME/name) for name in RUNTIME_FILES}
    driver_after = digest(Path(__file__))
    unchanged = before == after and libraries == library_after and driver_before == driver_after
    success = unchanged and process.returncode == 0 and result.get("status") == "HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX"
    data = {"exists":False}
    if args.mode == "Materialize":
        try:
            data = observe_data()
        except OSError:
            data = {"exists":True,"observed":False}
        exact = data.get("regular") is True and data.get("bytes") == EXPECTED_BYTES and data.get("sha256") == EXPECTED_SHA256 and data.get("header64") == EXPECTED_HEADER and data.get("identity_unchanged") is True
        success = success and exact and result.get("data_file_saved") is True and result.get("decoded_bytes") == EXPECTED_BYTES and result.get("decoded_sha256") == EXPECTED_SHA256 and result.get("first64_elf_hex") == EXPECTED_HEADER
    record = {
        "status":"HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX" if success else "REFUSED", "mode":args.mode,
        "helper_source_sha256":before,"helper_source_after_sha256":after,
        "runtime_sha256":libraries,"runtime_after_sha256":library_after,
        "identity_unchanged":unchanged,"returncode":process.returncode,
        "stdout_sha256":hashlib.sha256(stdout).hexdigest(),"stderr_sha256":hashlib.sha256(stderr).hexdigest(),
        "stderr_bytes":len(stderr),"result":result,"driver_sha256":driver_before,"driver_after_sha256":driver_after,
        "data":data,"data_state":("VERIFIED_DATA_ONLY" if success else "INVALID_PARTIAL_NEVER_USABLE") if args.mode == "Materialize" else "NO_OUTPUT_MODE",
        "executable_output":False,"product_executed":False,"installed":False,
    }
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(record,stream,sort_keys=True,indent=2)
        stream.write("\n")
    if not success:
        raise SystemExit(1)
    print(json.dumps({"evidence":str(output),"sha256":digest(output),"result":result},sort_keys=True))


if __name__ == "__main__":
    main()
