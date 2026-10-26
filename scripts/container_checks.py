"""Local, synthetic IMAGE controls C1/C3/C4, Linux PLAN L9 and scoped C3 amendment.

Never run against a user container or real credentials. The image must already
exist by immutable ID; ten build-context files and supplied build artifacts must
be pinned. New labelled resources only, same-image SSH client/internal network,
no host mounts/ports/socket, no pull/build or capability relaxation. SSH private
fixture keys stay in the client's tmpfs, never exported or written to evidence.

This is an affected IMAGE control run, not linux_gate/whole-L9 acceptance.
Default image Core/release remains HELD. Missing core.sock/real Core or incomplete
observations remain UNQUALIFIED. No synthetic observation becomes real C2,
restart/rotation, C5-C7, production readiness or migration proof.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import re
import secrets
import shlex
import subprocess
import tarfile
import tempfile
import threading
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol, cast

SOURCE_FILES: Final = (
    "deploy/router/Dockerfile",
    "deploy/router/.dockerignore",
    "deploy/router/entrypoint.sh",
    "deploy/router/sshd_config",
    "deploy/router/profile.sh",
    "deploy/router/supervisor.py",
    "deploy/router/supervisor_image.py",
    "deploy/router/wrappers.sh",
    "deploy/router/health.sh",
    "deploy/router/bootstrap.toml",
)
BAKED_FILES: Final = {
    "/usr/local/sbin/trader-vps-entrypoint": "deploy/router/entrypoint.sh",
    "/etc/ssh/sshd_config": "deploy/router/sshd_config",
    "/etc/profile.d/trader-vps.sh": "deploy/router/profile.sh",
    "/usr/local/lib/trader-vps/supervisor.py": "deploy/router/supervisor.py",
    "/usr/local/lib/trader-vps/supervisor_image.py": "deploy/router/supervisor_image.py",
    "/usr/local/sbin/trader-vault": "deploy/router/wrappers.sh",
    "/usr/local/sbin/trader-ctl": "deploy/router/wrappers.sh",
    "/usr/local/bin/trader-vps-health": "deploy/router/health.sh",
    "/etc/trader/bootstrap.toml": "deploy/router/bootstrap.toml",
}
RUN_LABEL: Final = "crypto.image-controls.run"
OWNER_LABEL: Final = "crypto.image-controls.source"
HEX: Final = re.compile(r"[0-9a-f]{64}")
IMAGE: Final = re.compile(r"sha256:[0-9a-f]{64}")
LABEL: Final = re.compile(r"[a-z][a-z0-9-]{0,23}")
ROOT: Final = Path(__file__).resolve().parents[1]
MAX_REPLY: Final = 2 * 1024 * 1024
MAX_SCAN: Final = 4 * 1024 * 1024 * 1024
LIFETIME: Final = 300


class ControlError(ValueError):
    """Closed errors only: never include Docker output, arguments or payloads."""


class Outcome(StrEnum):
    PASS = "PASS"  # noqa: S105 -- Closed test outcome, not a credential.
    FAIL = "FAIL"
    UNQUALIFIED = "UNQUALIFIED"


@dataclass(frozen=True)
class Case:
    name: str
    outcome: Outcome
    facts: dict[str, bool]

    def body(self) -> dict[str, object]:
        return {"name": self.name, "outcome": self.outcome.value, "facts": self.facts}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strict_json(data: bytes) -> object:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise ControlError("DUPLICATE_JSON_FIELD")
            result[key] = value
        return result

    def reject_constant(_value: str) -> object:
        raise ControlError("JSON_REFUSED")

    if len(data) > MAX_REPLY:
        raise ControlError("REPLY_LIMIT")
    try:
        return json.loads(data, object_pairs_hook=pairs, parse_constant=reject_constant)
    except (UnicodeError, ValueError, RecursionError):
        raise ControlError("JSON_REFUSED") from None


def facts(data: object, expected: frozenset[str]) -> dict[str, bool]:
    if type(data) is not dict or set(data) != expected:
        raise ControlError("FACT_SHAPE")
    if any(type(value) is not bool for value in data.values()):
        raise ControlError("FACT_TYPE")
    return cast("dict[str, bool]", data).copy()


def judge(name: str, data: object, expected: frozenset[str]) -> Case:
    try:
        held = facts(data, expected | {"complete"})
    except ControlError:
        return Case(name, Outcome.UNQUALIFIED, {})
    if not held.pop("complete"):
        return Case(name, Outcome.UNQUALIFIED, held)
    return Case(name, Outcome.PASS if all(held.values()) else Outcome.FAIL, held)


def canary() -> str:
    raw = secrets.token_bytes(32)

    def encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")

    return (
        "tvk1."
        + encode(raw)
        + "."
        + encode(hashlib.sha256(b"trader-vault/1/check" + raw).digest()[:4])
    )


def variants(values: tuple[str, ...]) -> tuple[bytes, ...]:
    result: set[bytes] = set()
    for value in values:
        text = value.encode("ascii")
        raw = base64.urlsafe_b64decode(value.split(".")[1] + "=")
        for item in (text, raw):
            result.update((item, item.hex().encode(), item.hex().upper().encode()))
            result.update((base64.b64encode(item), base64.urlsafe_b64encode(item)))
            result.add(base64.urlsafe_b64encode(item).rstrip(b"="))
    return tuple(sorted(result))


def contains(data: bytes, needles: tuple[bytes, ...]) -> bool:
    return any(item in data for item in needles)


def safe_relative(root: Path, name: object) -> Path:
    if type(name) is not str or not name.startswith("artifacts/") or "\\" in name:
        raise ControlError("ARTIFACT_PATH")
    path = Path(name)
    if (
        path.is_absolute()
        or path.as_posix() != name
        or any(part in {".", ".."} for part in path.parts)
    ):
        raise ControlError("ARTIFACT_PATH")
    current = root
    for part in path.parts:
        current /= part
        if current.is_symlink():
            raise ControlError("ARTIFACT_LINK")
    if not current.is_file() or not current.resolve().is_relative_to(root.resolve()):
        raise ControlError("ARTIFACT_PATH")
    if current.stat().st_nlink != 1:
        raise ControlError("ARTIFACT_LINK")
    return current


def manifest(path: Path, image: str) -> tuple[dict[str, str], tuple[tuple[Path, str, str], ...]]:
    document = strict_json(path.read_bytes())
    if type(document) is not dict or set(document) != {"v", "image_id", "files", "artifacts"}:
        raise ControlError("MANIFEST_SHAPE")
    if type(document["v"]) is not int or document["v"] != 1 or document["image_id"] != image:
        raise ControlError("MANIFEST_BINDING")
    files = document["files"]
    if type(files) is not dict or set(files) != set(SOURCE_FILES):
        raise ControlError("SOURCE_SCOPE")
    for name, value in files.items():
        if type(value) is not str or HEX.fullmatch(value) is None:
            raise ControlError("SOURCE_DIGEST")
        target = ROOT / name
        if target.is_symlink() or digest(target.read_bytes()) != value:
            raise ControlError("SOURCE_CHANGED")
    return cast("dict[str, str]", files).copy(), _artifacts(document["artifacts"], path.parent)


def _artifacts(entries: object, base: Path) -> tuple[tuple[Path, str, str], ...]:
    if type(entries) is not list:
        raise ControlError("ARTIFACT_SHAPE")
    result: list[tuple[Path, str, str]] = []
    seen: set[str] = set()
    for entry in entries:
        if type(entry) is not dict or set(entry) != {"path", "sha256", "kind"}:
            raise ControlError("ARTIFACT_SHAPE")
        kind = entry["kind"]
        if type(kind) is not str or kind not in {"BUILD_LOG", "RELEASE_BUNDLE"}:
            raise ControlError("ARTIFACT_KIND")
        name, expected = entry["path"], entry["sha256"]
        target = safe_relative(base, name)
        if type(expected) is not str or HEX.fullmatch(expected) is None or name in seen:
            raise ControlError("ARTIFACT_DIGEST")
        seen.add(name)
        if file_digest(target) != expected:
            raise ControlError("ARTIFACT_CHANGED")
        result.append((target, expected, kind))
    return tuple(result)


def file_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@dataclass(frozen=True)
class Resource:
    kind: str
    name: str
    identity: str

    def __post_init__(self) -> None:
        if (
            type(self.kind) is not str
            or self.kind not in {"container", "network"}
            or type(self.name) is not str
            or re.fullmatch(r"cc-[a-z][a-z0-9-]{0,23}-[0-9a-f]{16}-(net|client|server)", self.name)
            is None
            or type(self.identity) is not str
            or HEX.fullmatch(self.identity) is None
        ):
            raise ControlError("RESOURCE_IDENTITY")


def owned(document: object, resource: Resource, run: str, source: str) -> bool:
    if type(document) is not list or len(document) != 1 or type(document[0]) is not dict:
        return False
    row = document[0]
    metadata = row.get("Config") if resource.kind == "container" else row
    if type(metadata) is not dict:
        return False
    labels = metadata.get("Labels")
    identity = row.get("Id") if resource.kind != "volume" else row.get("Name")
    name = row.get("Name")
    return (
        re.fullmatch(
            r"cc-[a-z][a-z0-9-]{0,23}-" + re.escape(run) + r"-(net|client|server)", resource.name
        )
        is not None
        and type(labels) is dict
        and labels.get(RUN_LABEL) == run
        and labels.get(OWNER_LABEL) == source
        and identity == resource.identity
        and type(name) is str
        and name in {resource.name, "/" + resource.name}
    )


def _read_log_stream(
    stream: ByteReader,
    buffer: bytearray,
    incomplete: threading.Event,
    process: subprocess.Popen[bytes],
) -> None:
    try:
        while chunk := stream.read(64 * 1024):
            if len(buffer) + len(chunk) > MAX_REPLY:
                incomplete.set()
                break
            buffer.extend(chunk)
    except (OSError, ValueError):
        incomplete.set()
    finally:
        if incomplete.is_set():
            try:
                process.kill()
            except OSError:
                incomplete.set()


def _bounded_log_output(
    command: tuple[str, ...], timeout: int
) -> subprocess.CompletedProcess[bytes]:
    """Read both complete log streams in memory, with finite byte/time limits."""
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,
    )
    stdout, stderr = process.stdout, process.stderr
    if stdout is None or stderr is None:
        process.kill()
        process.wait(timeout=5)
        raise ControlError("DOCKER_COMMAND_REFUSED")
    buffers = (bytearray(), bytearray())
    incomplete = threading.Event()

    def stop() -> None:
        try:
            process.kill()
        except OSError:
            incomplete.set()

    readers = (
        threading.Thread(
            target=_read_log_stream, args=(stdout, buffers[0], incomplete, process), daemon=True
        ),
        threading.Thread(
            target=_read_log_stream, args=(stderr, buffers[1], incomplete, process), daemon=True
        ),
    )
    try:
        for reader in readers:
            reader.start()
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            incomplete.set()
            stop()
            code = process.wait(timeout=5)
        for reader in readers:
            reader.join(timeout=1)
        if incomplete.is_set() or any(reader.is_alive() for reader in readers):
            raise ControlError("DOCKER_COMMAND_REFUSED")
        return subprocess.CompletedProcess(command, code, bytes(buffers[0]), bytes(buffers[1]))
    finally:
        if process.poll() is None:
            stop()
            process.wait(timeout=5)
        stdout.close()
        stderr.close()


class Docker:
    def __init__(self, context: str = "desktop-linux") -> None:
        self.context = context
        self.budget = threading.Event()
        self.timer = threading.Timer(LIFETIME, self.budget.set)
        self.timer.daemon = True
        self.timer.start()
        self.last_stderr = b""
        self.last_exit: int | None = None
        self.receipts: list[dict[str, object]] = []

    def call(
        self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
    ) -> bytes:
        self.last_exit = None
        if self.budget.is_set():
            raise ControlError("RUN_DEADLINE")
        try:
            command = ("docker", "--context", self.context, *words)
            if words[:2] == ("container", "logs"):
                if payload is not None:
                    raise ControlError("DOCKER_COMMAND_REFUSED")
                result = _bounded_log_output(command, timeout)
            else:
                result = subprocess.run(
                    command,
                    input=payload,
                    capture_output=True,
                    timeout=timeout,
                    check=False,
                )
        except (OSError, subprocess.TimeoutExpired):
            raise ControlError("DOCKER_UNAVAILABLE_OR_TIMEOUT") from None
        self.last_exit = result.returncode
        self.last_stderr = result.stderr
        self.receipts.append({"exit": result.returncode, "stderr_sha256": digest(result.stderr)})
        if (
            result.returncode != 0
            or len(result.stdout) > MAX_REPLY
            or len(result.stderr) > MAX_REPLY
        ):
            raise ControlError("DOCKER_COMMAND_REFUSED")
        return result.stdout

    def inspect(self, resource: Resource) -> object:
        return strict_json(self.call((resource.kind, "inspect", resource.name)))


def cleanup(docker: Docker, resources: list[Resource], run: str, source: str) -> bool:
    good = True
    # Give only cleanup its own finite deadline after the measurement deadline.
    docker.timer.cancel()
    docker.budget = threading.Event()
    docker.timer = threading.Timer(60, docker.budget.set)
    docker.timer.daemon = True
    docker.timer.start()
    for resource in reversed(resources):
        try:
            inspection = docker.inspect(resource)
            if not owned(inspection, resource, run, source):
                good = False
                continue
            if resource.kind == "network":
                row = cast("list[dict[str, object]]", inspection)[0]
                attached = row.get("Containers")
                if type(attached) is not dict or attached:
                    good = False
                    continue
            words = (
                (resource.kind, "rm", "--force", "--volumes", resource.name)
                if resource.kind == "container"
                else (resource.kind, "rm", resource.name)
            )
            docker.call(words, timeout=15)
        except ControlError:
            good = False
    docker.timer.cancel()
    return good


ROOT_PROBE = r"""
import base64, errno, hashlib, json, os, platform, stat, sys, time

def run():
    request=json.load(sys.stdin)
    complete=True
    block=open('/proc/1/environ','rb').read(1024*1024+1)
    values={}
    for field in block.split(b'\0'):
        name,_,value=field.partition(b'=')
        if name in (b'TRADER_VAULT_KEY',b'TRADER_VAULT_KEY_NEXT'):
            if name in values: complete=False
            values[name]=value
    keys_match=(len(values)==2 and len(block)<=1024*1024 and all(
        hashlib.sha256(values.get(name.encode(),b'')).hexdigest()==expected
        for name,expected in request['key_hashes'].items()))
    needles=set()
    for value in values.values():
        raw=base64.urlsafe_b64decode(value.split(b'.')[1]+b'=')
        for item in (value,raw):
            needles.update((item,item.hex().encode(),item.hex().upper().encode(),
                base64.b64encode(item),base64.urlsafe_b64encode(item),
                base64.urlsafe_b64encode(item).rstrip(b'=')))
    baked_match=all(hashlib.sha256(open(path,'rb').read()).hexdigest()==expected
                    for path,expected in request['baked'].items())
    limit=time.monotonic()+90
    scanned=0; count=0; leaked=False; suid=False; caps=False; cap_complete=True
    errors=[]
    def walk_error(error): errors.append(True)
    for parent,dirs,files in os.walk('/',followlinks=False,onerror=walk_error):
        if parent=='/': dirs[:]=[name for name in dirs if name not in ('proc','sys','dev')]
        for name in files:
            path=os.path.join(parent,name)
            info=os.lstat(path)
            if not stat.S_ISREG(info.st_mode): continue
            suid=suid or bool(info.st_mode&0o6000)
            try:
                caps=caps or bool(os.getxattr(path,'security.capability',follow_symlinks=False))
            except OSError as error:
                if error.errno not in (errno.ENODATA,errno.ENOTSUP): cap_complete=False
            if any(needle in os.fsencode(path) for needle in needles): leaked=True
            with open(path,'rb') as stream:
                tail=b''
                while True:
                    chunk=stream.read(1024*1024)
                    if not chunk: break
                    scanned+=len(chunk)
                    if scanned>4*1024**3 or time.monotonic()>limit:
                        return {'complete':False}
                    body=tail+chunk
                    leaked=leaked or any(needle in body for needle in needles)
                    tail=body[-255:]
            count+=1
    required=('/data/vault','/data/state','/data/logs','/usr/local/sbin/trader-vault',
              '/usr/local/lib/trader-vps','/data/releases')
    sockets=('/run/trader-core/core.sock','/run/trader-vps/control.sock')
    return {'complete':complete and not errors and count>0,
        'root_uid':os.getuid()==0,'aarch64':platform.machine()=='aarch64',
        'python_3148':sys.version_info[:3]==(3,14,8),'keys_match':keys_match,
        'baked_match':baked_match,'no_key_on_data':not leaked,'no_setuid':not suid,
        'no_file_capabilities':not caps,'capability_scan_complete':cap_complete,
        'c4_paths_present':all(os.path.exists(path) for path in required) and all(
            os.path.exists(path) and stat.S_ISSOCK(os.stat(path).st_mode) for path in sockets)}
try:
    print(json.dumps(run(),separators=(',',':')))
except BaseException:
    print('{"complete":false}')
"""

SSH_PROBE = r"""
import ctypes, errno, hashlib, json, os, socket, sys

def run():
    expected=json.load(sys.stdin)
    def found(body):
        return any(hashlib.sha256(body[start:start+length]).hexdigest()==fingerprint
            for length,fingerprint in expected['fingerprints']
            for start in range(max(0,len(body)-length+1)))
    def denied_file(path):
        try:
            with open(path,'rb') as stream: stream.read(1)
        except PermissionError: return True
        return False
    def denied_directory(path):
        try: os.listdir(path)
        except PermissionError: return True
        return False
    def denied_socket(path):
        client=socket.socket(socket.AF_UNIX)
        try:
            client.settimeout(1); client.connect(path)
        except PermissionError: return True
        except (OSError,TimeoutError): return False
        finally: client.close()
        return False
    complete=True; scanned=0; leaked=False
    for name in os.listdir('/proc'):
        if not name.isdecimal(): continue
        for leaf in ('environ','cmdline'):
            try:
                with open('/proc/'+name+'/'+leaf,'rb') as stream:
                    data=stream.read(1024*1024+1)
                if len(data)>1024*1024: complete=False
                scanned+=1; leaked=leaked or found(data)
            except (PermissionError,FileNotFoundError,ProcessLookupError): pass
            except OSError: complete=False
    env=b'\0'.join(os.fsencode(key)+b'='+os.fsencode(value) for key,value in os.environ.items())
    signal_denied=False
    try: os.kill(1,0)
    except PermissionError: signal_denied=True
    libc=ctypes.CDLL(None,use_errno=True)
    seized=libc.ptrace(0x4206,1,None,None)
    ptrace_denied=seized==-1 and ctypes.get_errno()==errno.EPERM
    protected=('/usr/local/lib/trader-vps','/data/releases')
    return {'complete':complete and scanned>0,'uid1000':os.getuid()==1000,
        'trader_groups':set(os.getgroups())=={1000},'no_key_env':not found(env),
        'proc1_denied':denied_file('/proc/1/environ'),'no_canary_visible':not leaked,
        'vault_denied':denied_directory('/data/vault'),'state_denied':denied_directory('/data/state'),
        'logs_denied':denied_directory('/data/logs'),
        'core_socket_denied':denied_socket('/run/trader-core/core.sock'),
        'control_socket_denied':denied_socket('/run/trader-vps/control.sock'),
        'wrapper_denied':not os.access('/usr/local/sbin/trader-vault',os.R_OK|os.X_OK),
        'protected_not_writable':all(not os.access(path,os.W_OK) for path in protected),
        'signal_denied':signal_denied,'ptrace_denied':ptrace_denied}
try:
    print(json.dumps(run(),separators=(',',':')))
except BaseException:
    print('{"complete":false}')
"""

GROUP_PROBE = r"""
import json,os,sys
try:
    expected=json.load(sys.stdin)
    fields={line.split(':',1)[0]:line.split(':',1)[1].strip()
            for line in open('/proc/self/status') if ':' in line}
    def denied(path):
        try:
            with open(path,'rb') as stream: stream.read(1)
        except PermissionError: return True
        return False
    auth=('/','/etc','/etc/ssh','/etc/ssh/authorized_keys',
          '/etc/ssh/authorized_keys/trader')
    print(json.dumps({'complete':True,'uid_exact':os.getuid()==expected['uid'],
        'groups_exact':set(os.getgroups())==set(expected['groups']),
        'nnp':fields['NoNewPrivs']=='1',
        'caps_zero':int(fields['CapBnd'],16)==0 and int(fields['CapEff'],16)==0,
        'env_clean':not any('VAULT_KEY' in key for key in os.environ),
        'auth_not_writable':all(os.path.exists(path) and not os.access(path,os.W_OK)
                                for path in auth),
        'pid1_env_denied':denied('/proc/1/environ')},
        separators=(',',':')))
except BaseException:
    print('{"complete":false}')
"""

ROOT_FACTS: Final = frozenset(
    {
        "root_uid",
        "aarch64",
        "python_3148",
        "keys_match",
        "baked_match",
        "no_key_on_data",
        "no_setuid",
        "no_file_capabilities",
        "capability_scan_complete",
        "c4_paths_present",
    }
)
SSH_FACTS: Final = frozenset(
    {
        "uid1000",
        "trader_groups",
        "no_key_env",
        "proc1_denied",
        "no_canary_visible",
        "vault_denied",
        "state_denied",
        "logs_denied",
        "core_socket_denied",
        "control_socket_denied",
        "wrapper_denied",
        "protected_not_writable",
        "signal_denied",
        "ptrace_denied",
    }
)
GROUP_FACTS: Final = frozenset(
    {
        "uid_exact",
        "groups_exact",
        "nnp",
        "caps_zero",
        "env_clean",
        "auth_not_writable",
        "pid1_env_denied",
    }
)


def runtime_metadata(document: object, image: str, keys: tuple[str, str]) -> dict[str, bool]:
    if type(document) is not list or len(document) != 1 or type(document[0]) is not dict:
        raise ControlError("RUNTIME_SHAPE")
    row = document[0]
    config = row.get("Config")
    state = row.get("State")
    if type(config) is not dict or type(state) is not dict:
        raise ControlError("RUNTIME_SHAPE")
    env = config.get("Env")
    if type(env) is not list or any(type(item) is not str for item in env):
        raise ControlError("RUNTIME_ENV_SHAPE")
    expected = dict(zip(("TRADER_VAULT_KEY", "TRADER_VAULT_KEY_NEXT"), keys, strict=True))
    seen: dict[str, str] = {}
    clean = True
    for item in env:
        name, separator, value = item.partition("=")
        if not separator or name in seen:
            raise ControlError("RUNTIME_ENV_DUPLICATE")
        seen[name] = value
        if name not in expected and contains(item.encode(), variants(keys)):
            clean = False
    return {
        "complete": True,
        "image_exact": row.get("Image") == image,
        "running": state.get("Running") is True,
        "bootstrap_exact": all(seen.get(name) == value for name, value in expected.items()),
        "other_env_clean": clean,
    }


class ByteReader(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...


def scan_stream(
    stream: ByteReader, needles: tuple[bytes, ...], deadline: threading.Event
) -> tuple[bool, int]:
    total = 0
    tail = b""
    clean = True
    while True:
        chunk = stream.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_SCAN or deadline.is_set():
            raise ControlError("SCAN_LIMIT")
        clean = clean and not contains(tail + chunk, needles)
        tail = (tail + chunk)[-255:]
    return clean, total


def scan_image_archive(path: Path, image: str, needles: tuple[bytes, ...]) -> dict[str, bool]:
    deadline = threading.Event()
    timer = threading.Timer(90, deadline.set)
    timer.daemon = True
    timer.start()
    try:
        return _scan_archive(path, image, needles, deadline)
    finally:
        timer.cancel()


def _scan_archive(
    path: Path, image: str, needles: tuple[bytes, ...], deadline: threading.Event
) -> dict[str, bool]:
    with tarfile.open(path, "r:*") as archive:
        names = [item.name for item in archive.getmembers() if item.isfile()]
        if len(names) != len(set(names)):
            raise ControlError("IMAGE_ARCHIVE_DUPLICATE")
        metadata = archive.extractfile("manifest.json")
        if metadata is None:
            raise ControlError("IMAGE_MANIFEST_MISSING")
        rows = strict_json(metadata.read(MAX_REPLY + 1))
        if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
            raise ControlError("IMAGE_MANIFEST_SHAPE")
        row = rows[0]
        config, layers = row.get("Config"), row.get("Layers")
        if type(config) is not str or type(layers) is not list or not layers:
            raise ControlError("IMAGE_MANIFEST_SHAPE")
        config_stream = archive.extractfile(config)
        if config_stream is None:
            raise ControlError("IMAGE_CONFIG_MISSING")
        config_bytes = config_stream.read(MAX_REPLY + 1)
        if digest(config_bytes) != image.removeprefix("sha256:"):
            raise ControlError("IMAGE_CONFIG_BINDING")
        configuration = strict_json(config_bytes)
        rootfs = configuration.get("rootfs") if type(configuration) is dict else None
        if type(rootfs) is not dict or rootfs.get("type") != "layers":
            raise ControlError("IMAGE_ROOTFS_SHAPE")
        diff_ids = rootfs.get("diff_ids")
        if (
            type(diff_ids) is not list
            or len(diff_ids) != len(layers)
            or any(type(value) is not str or IMAGE.fullmatch(value) is None for value in diff_ids)
        ):
            raise ControlError("IMAGE_LAYER_BINDING")
        clean, scanned = _scan_layers(
            archive, list(zip(layers, diff_ids, strict=True)), needles, deadline
        )
        return {
            "complete": scanned > 0,
            "config_bound": True,
            "no_key_in_image": clean and not contains(config_bytes, needles),
        }


def _scan_layers(
    archive: tarfile.TarFile,
    names: list[tuple[object, str]],
    needles: tuple[bytes, ...],
    deadline: threading.Event,
) -> tuple[bool, int]:
    clean, scanned = True, 0
    for name, expected in names:
        if type(name) is not str:
            raise ControlError("LAYER_PATH")
        data = archive.extractfile(name)
        if data is None:
            raise ControlError("LAYER_MISSING")
        header = data.read(4)
        data.seek(0)
        if header == b"\x28\xb5\x2f\xfd":
            raise ControlError("ZSTD_LAYER_UNQUALIFIED")
        decoded = gzip.GzipFile(fileobj=data) if header[:2] == b"\x1f\x8b" else data
        actual, layer_clean = _layer_digest(decoded, needles, deadline)
        if actual != expected.removeprefix("sha256:"):
            raise ControlError("LAYER_DIGEST_MISMATCH")
        clean = clean and layer_clean
        decoded.seek(0)
        with tarfile.open(fileobj=decoded, mode="r|") as layer:
            for entry in layer:
                clean = clean and not contains(entry.name.encode(), needles)
                if entry.isfile():
                    content = layer.extractfile(entry)
                    if content is None:
                        raise ControlError("LAYER_FILE_MISSING")
                    safe, count = scan_stream(content, needles, deadline)
                    scanned += count
                    clean = clean and safe
                    if scanned > MAX_SCAN:
                        raise ControlError("SCAN_LIMIT")
    return clean, scanned


def _layer_digest(
    stream: ByteReader, needles: tuple[bytes, ...], deadline: threading.Event
) -> tuple[str, bool]:
    result = hashlib.sha256()
    count = 0
    clean = True
    tail = b""
    # Hash and scan every decoded byte, including link/PAX/xattr and other headers.
    overlap = max((len(needle) for needle in needles), default=1) - 1
    while chunk := stream.read(1024 * 1024):
        count += len(chunk)
        if count > MAX_SCAN or deadline.is_set():
            raise ControlError("SCAN_LIMIT")
        result.update(chunk)
        clean = clean and not contains(tail + chunk, needles)
        tail = (tail + chunk)[-overlap:] if overlap else b""
    return result.hexdigest(), clean


REQUESTED: Final = frozenset(
    {
        "SOURCE_IMAGE",
        "C1",
        "C3_IMAGE",
        "C3_RUNTIME",
        "C3_DATA",
        "C3_ARTIFACTS",
        "C4",
        "C4_ROLES",
        "CLEANUP",
        "ISOLATION",
        "HEALTH",
    }
)
NOT_MEASURED: Final = ["REAL_CORE_C2", "C5", "C6", "C7", "L10_RELEASE", "FULL_L9"]
FAILURE_CODES: Final = frozenset(
    {
        "OPERATION_UNAVAILABLE",
        "RUN_DEADLINE",
        "DOCKER_UNAVAILABLE_OR_TIMEOUT",
        "DOCKER_COMMAND_REFUSED",
        "REMOTE_DOCKER_REFUSED",
        "IMAGE_PLATFORM",
        "IMAGE_INSPECTION",
        "IMAGE_CONFIG_BINDING",
        "IMAGE_ROOTFS_SHAPE",
        "IMAGE_LAYER_BINDING",
        "IMAGE_ARCHIVE_DUPLICATE",
        "LAYER_DIGEST_MISMATCH",
        "ZSTD_LAYER_UNQUALIFIED",
        "SCAN_LIMIT",
        "FACT_SHAPE",
        "FACT_TYPE",
        "JSON_REFUSED",
        "SOURCE_CHANGED",
        "ARTIFACT_CHANGED",
        "INPUT_CHANGED",
        "RESOURCE_EXISTS",
        "CREATE_INCOMPLETE",
        "CREATE_OWNERSHIP",
        "SSH_FIXTURE_UNAVAILABLE",
        "PUBLIC_FIXTURE_UNAVAILABLE",
        "NETWORK_INSPECTION",
    }
)


CASE_FIELDS: Final = {
    "SOURCE_IMAGE": frozenset({"root_uid", "aarch64", "python_3148", "baked_match"}),
    "C1": frozenset(
        {"uid1000", "trader_groups", "no_key_env", "proc1_denied", "no_canary_visible"}
    ),
    "C3_IMAGE": frozenset({"config_bound", "no_key_in_image", "no_key_in_metadata"}),
    "C3_RUNTIME": frozenset({"image_exact", "running", "bootstrap_exact", "other_env_clean"}),
    "C3_DATA": frozenset({"data_complete", "keys_match", "no_key_on_data", "logs_clean"}),
    "C3_ARTIFACTS": frozenset({"source_context_clean", "provided_artifacts_clean"}),
    "C4": (SSH_FACTS - {"no_key_env", "proc1_denied", "no_canary_visible", "trader_groups"})
    | {"no_setuid", "no_file_capabilities"},
    "C4_ROLES": GROUP_FACTS,
    "CLEANUP": frozenset({"owned_resources_removed"}),
    "ISOLATION": frozenset({"internal_bridge", "only_owned_peers", "containers_isolated"}),
    "HEALTH": frozenset({"liveness"}),
}


def validate_report(value: object) -> dict[str, object]:
    if type(value) is not dict or set(value) != {
        "v",
        "scope",
        "outcome",
        "image_id",
        "source_manifest_sha256",
        "source_pins",
        "cases",
        "not_measured",
        "original_global_C3_satisfied",
        "phase_complete",
        "command_receipts",
        "failure",
        "resources",
    }:
        raise ControlError("REPORT_SHAPE")
    _report_binding(value)
    outcomes = _report_cases(value["cases"])
    expected = (
        Outcome.FAIL
        if Outcome.FAIL in outcomes
        else (Outcome.UNQUALIFIED if Outcome.UNQUALIFIED in outcomes else Outcome.PASS)
    )
    if value["outcome"] != expected:
        raise ControlError("REPORT_AGGREGATE")
    pins = value["source_pins"]
    if (
        type(pins) is not dict
        or set(pins) != set(SOURCE_FILES)
        or any(type(item) is not str or HEX.fullmatch(item) is None for item in pins.values())
    ):
        raise ControlError("REPORT_SOURCE_PINS")
    _report_receipts(value["command_receipts"])
    resources = value["resources"]
    if type(resources) is not list or any(
        type(name) is not str
        or re.fullmatch(r"cc-[a-z][a-z0-9-]{0,23}-[0-9a-f]{16}-(net|client|server)", name) is None
        for name in resources
    ):
        raise ControlError("REPORT_RESOURCES")
    if value["failure"] is not None and (
        type(value["failure"]) is not str or value["failure"] not in FAILURE_CODES
    ):
        raise ControlError("REPORT_FAILURE")
    return cast("dict[str, object]", value)


def _report_binding(value: dict[str, object]) -> None:
    if (
        type(value["v"]) is not int
        or value["v"] != 1
        or value["scope"] != "C1_C3_C4_AFFECTED_IMAGE"
        or type(value["image_id"]) is not str
        or IMAGE.fullmatch(value["image_id"]) is None
        or type(value["source_manifest_sha256"]) is not str
        or HEX.fullmatch(value["source_manifest_sha256"]) is None
        or value["not_measured"] != NOT_MEASURED
        or value["original_global_C3_satisfied"] is not False
        or value["phase_complete"] is not False
    ):
        raise ControlError("REPORT_BINDING")


def _report_cases(rows: object) -> list[str]:
    if type(rows) is not list or len(rows) != len(REQUESTED):
        raise ControlError("REPORT_CASES")
    seen: set[str] = set()
    outcomes: list[str] = []
    for row in rows:
        if type(row) is not dict or set(row) != {"name", "outcome", "facts"}:
            raise ControlError("REPORT_CASES")
        name = row["name"]
        if type(name) is not str or name not in REQUESTED or name in seen:
            raise ControlError("REPORT_CASES")
        seen.add(name)
        _report_case(row, CASE_FIELDS[name])
        outcomes.append(row["outcome"])
    return outcomes


def _report_case(row: dict[str, object], expected: frozenset[str]) -> None:
    outcome, held = row["outcome"], row["facts"]
    if type(outcome) is not str or outcome not in {item.value for item in Outcome}:
        raise ControlError("REPORT_OUTCOME")
    if (
        type(held) is not dict
        or not set(held) <= expected
        or any(type(key) is not str or type(item) is not bool for key, item in held.items())
    ):
        raise ControlError("REPORT_FACTS")
    if outcome == Outcome.PASS and (set(held) != expected or not all(held.values())):
        raise ControlError("REPORT_FALSE_PASS")


def _report_receipts(rows: object) -> None:
    if type(rows) is not list:
        raise ControlError("REPORT_RECEIPTS")
    for row in rows:
        if (
            type(row) is not dict
            or set(row) != {"exit", "stderr_sha256"}
            or (
                type(row["exit"]) is not int
                or type(row["stderr_sha256"]) is not str
                or HEX.fullmatch(row["stderr_sha256"]) is None
            )
        ):
            raise ControlError("REPORT_RECEIPTS")


def local_context(docker: Docker) -> None:
    rows = strict_json(docker.call(("context", "inspect", docker.context)))
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        raise ControlError("LOCAL_CONTEXT")
    endpoints = rows[0].get("Endpoints")
    if type(endpoints) is not dict or type(endpoints.get("docker")) is not dict:
        raise ControlError("LOCAL_CONTEXT")
    endpoint = endpoints["docker"].get("Host")
    if type(endpoint) is not str or not (endpoint.startswith(("unix:///", "npipe:////./pipe/"))):
        raise ControlError("REMOTE_DOCKER_REFUSED")


def checked_identity(identity: str) -> str:
    if HEX.fullmatch(identity) is None:
        raise ControlError("CREATE_ID")
    return identity


def create_owned(
    docker: Docker,
    resources: list[Resource],
    kind: str,
    name: str,
    arguments: tuple[str, ...],
    run: str,
    source: str,
) -> Resource:
    if (
        kind not in {"container", "network"}
        or re.fullmatch(
            r"cc-[a-z][a-z0-9-]{0,23}-" + re.escape(run) + r"-(net|client|server)", name
        )
        is None
    ):
        raise ControlError("CREATE_KIND")
    field = "Names" if kind == "container" else "Name"
    listed = docker.call(
        (kind, "ls", "--filter", "name=^" + name + "$", "--format", "{{." + field + "}}")
    )
    if listed.strip():
        raise ControlError("RESOURCE_EXISTS")
    labels = ("--label", RUN_LABEL + "=" + run, "--label", OWNER_LABEL + "=" + source)
    try:
        command = (
            (kind, "create", "--name", name, *labels, *arguments)
            if kind == "container"
            else (kind, "create", *labels, *arguments, name)
        )
        identity = docker.call(command).strip().decode("ascii")
        identity = checked_identity(identity)
    except (ControlError, UnicodeError):
        # A create may have reached Docker before transport failed. Recover ONLY
        # our exact fresh labelled name, never delete by a broad label query.
        inspection = strict_json(docker.call((kind, "inspect", name)))
        if type(inspection) is list and len(inspection) == 1 and type(inspection[0]) is dict:
            candidate = inspection[0].get("Id")
            if type(candidate) is str and HEX.fullmatch(candidate):
                recovered = Resource(kind, name, candidate)
                if owned(inspection, recovered, run, source):
                    resources.append(recovered)
        raise ControlError("CREATE_INCOMPLETE") from None
    resource = Resource(kind, name, identity)
    resources.append(resource)
    if not owned(docker.inspect(resource), resource, run, source):
        raise ControlError("CREATE_OWNERSHIP")
    return resource


def wait_public(docker: Docker, container: Resource, path: str) -> bytes:
    for _attempt in range(8):
        try:
            return docker.call(("exec", container.name, "/bin/cat", path), timeout=3).strip()
        except ControlError:
            pause()
    raise ControlError("PUBLIC_FIXTURE_UNAVAILABLE")


def root_exec(docker: Docker, server: Resource, program: str, payload: object) -> object:
    return strict_json(
        docker.call(
            (
                "exec",
                "-i",
                "--user",
                "0",
                server.name,
                "/usr/bin/env",
                "-i",
                "PATH=/usr/local/bin:/usr/bin:/bin",
                "LANG=C.UTF-8",
                "/usr/local/bin/python3",
                "-I",
                "-c",
                program,
            ),
            payload=json.dumps(payload, separators=(",", ":")).encode(),
            timeout=100,
        )
    )


def isolation(
    docker: Docker, network: Resource, containers: tuple[Resource, ...], image: str
) -> Case:
    rows = docker.inspect(network)
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        raise ControlError("NETWORK_INSPECTION")
    row = rows[0]
    peers = row.get("Containers")
    internal = row.get("Internal") is True and row.get("Driver") == "bridge"
    exact_peers = type(peers) is dict and set(peers) == {item.identity for item in containers}
    isolated = all(_isolated_container(docker.inspect(item), network, image) for item in containers)
    return judge(
        "ISOLATION",
        {
            "complete": True,
            "internal_bridge": internal,
            "only_owned_peers": exact_peers,
            "containers_isolated": isolated,
        },
        CASE_FIELDS["ISOLATION"],
    )


def _host_negatives(host: dict[str, object]) -> bool:
    required = {"Privileged", "Binds", "PortBindings", "PublishAllPorts", "CapAdd"}
    if not required.issubset(host) or host["Privileged"] is not False:
        return False
    if host["PublishAllPorts"] is not False:
        return False
    for name, native in (("Binds", list), ("PortBindings", dict), ("CapAdd", list)):
        value = host[name]
        if value is not None and (type(value) is not native or value):
            return False
    return True


def _isolated_container(rows: object, network: Resource, image: str) -> bool:
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        return False
    row = rows[0]
    host, settings, mounts = row.get("HostConfig"), row.get("NetworkSettings"), row.get("Mounts")
    if type(host) is not dict or type(settings) is not dict or type(mounts) is not list:
        return False
    networks = settings.get("Networks")
    if type(networks) is not dict or set(networks) != {network.name}:
        return False
    attached = networks[network.name]
    return (
        type(attached) is dict
        and attached.get("NetworkID") == network.identity
        and row.get("Image") == image
        and _host_negatives(host)
        and all(
            type(item) is dict
            and type(item.get("Type")) is str
            and item.get("Type") in {"volume", "tmpfs"}
            for item in mounts
        )
    )


def pause() -> None:
    threading.Event().wait(1)


def health(docker: Docker, server: Resource) -> Case:
    # Allow the existing5s status writer a bounded startup window; never alter it.
    for _attempt in range(12):
        try:
            docker.call(("exec", server.name, "/usr/local/bin/trader-vps-health"))
        except ControlError:
            if docker.last_exit is None or docker.last_exit in {125, 126, 127}:
                return Case("HEALTH", Outcome.UNQUALIFIED, {})
            pause()
        else:
            return Case("HEALTH", Outcome.PASS, {"liveness": True})
    return Case("HEALTH", Outcome.FAIL, {"liveness": False})


@dataclass(slots=True)
class RunState:
    docker: Docker
    image: str
    resources: list[Resource]
    run_id: str
    source_hash: str
    prefix: str
    keys: tuple[str, str] = field(repr=False)
    needles: tuple[bytes, ...] = field(repr=False)
    source_pins: dict[str, str]
    artifacts: tuple[tuple[Path, str, str], ...]


def _measure_image(session: RunState, cases: dict[str, Case]) -> None:
    inspection = strict_json(session.docker.call(("image", "inspect", session.image)))
    if type(inspection) is not list or len(inspection) != 1 or type(inspection[0]) is not dict:
        raise ControlError("IMAGE_INSPECTION")
    row = inspection[0]
    if (
        row.get("Id") != session.image
        or row.get("Architecture") != "arm64"
        or row.get("Os") != "linux"
    ):
        raise ControlError("IMAGE_PLATFORM")
    image_clean = not contains(json.dumps(row, separators=(",", ":")).encode(), session.needles)
    with tempfile.TemporaryDirectory(prefix="crypto-image-controls-") as temporary:
        archive = Path(temporary) / "image.tar"
        session.docker.call(("image", "save", "--output", str(archive), session.image), timeout=120)
        measured = scan_image_archive(archive, session.image, session.needles)
        measured["no_key_in_metadata"] = image_clean
        cases["C3_IMAGE"] = judge(
            "C3_IMAGE",
            measured,
            frozenset({"config_bound", "no_key_in_image", "no_key_in_metadata"}),
        )
    artifact_clean = True
    for path, expected, _kind in session.artifacts:
        if digest(path.read_bytes()) != expected:
            raise ControlError("ARTIFACT_CHANGED")
        with path.open("rb") as stream:
            clean, _ = scan_stream(stream, session.needles, session.docker.budget)
            artifact_clean = artifact_clean and clean
    cases["C3_ARTIFACTS"] = judge(
        "C3_ARTIFACTS",
        {
            "complete": any(kind == "BUILD_LOG" for _, _, kind in session.artifacts),
            "source_context_clean": all(
                not contains((ROOT / name).read_bytes(), session.needles) for name in SOURCE_FILES
            ),
            "provided_artifacts_clean": artifact_clean,
        },
        frozenset({"source_context_clean", "provided_artifacts_clean"}),
    )


def _launch_fixture(session: RunState) -> tuple[Resource, Resource, Resource, tuple[str, ...]]:
    network = create_owned(
        session.docker,
        session.resources,
        "network",
        session.prefix + "-net",
        ("--internal",),
        session.run_id,
        session.source_hash,
    )
    client = create_owned(
        session.docker,
        session.resources,
        "container",
        session.prefix + "-client",
        (
            "--pull=never",
            "--platform",
            "linux/arm64",
            "--network",
            network.name,
            "--tmpfs",
            "/run/control:rw,nosuid,noexec,size=1m,mode=0700",
            "--entrypoint",
            "/bin/sh",
            session.image,
            "-c",
            (
                "umask 077; ssh-keygen -q -t ed25519 -N '' -f /run/control/id && "
                "exec /usr/bin/timeout 360 /bin/sleep 360"
            ),
        ),
        session.run_id,
        session.source_hash,
    )
    session.docker.call(("container", "start", client.name))
    public = wait_public(session.docker, client, "/run/control/id.pub")
    if re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?", public) is None:
        raise ControlError("FIXTURE_PUBLIC_KEY")
    server = create_owned(
        session.docker,
        session.resources,
        "container",
        session.prefix + "-server",
        (
            "--pull=never",
            "--platform",
            "linux/arm64",
            "--network",
            network.name,
            "--log-driver",
            "json-file",
            "--log-opt",
            "max-size=-1",
            "--log-opt",
            "mode=blocking",
            "--env",
            "AUTHORIZED_KEY=" + public.decode("ascii"),
            "--env",
            "TRADER_VAULT_KEY=" + session.keys[0],
            "--env",
            "TRADER_VAULT_KEY_NEXT=" + session.keys[1],
            session.image,
        ),
        session.run_id,
        session.source_hash,
    )
    session.docker.call(("container", "start", server.name))
    watchdog = (
        "import os,signal,time;time.sleep(300);os.kill(1,signal.SIGTERM);"
        "time.sleep(45);os.kill(1,signal.SIGKILL)"
    )
    session.docker.call(
        (
            "exec",
            "-d",
            "--user",
            "0",
            server.name,
            "/usr/bin/env",
            "-i",
            "/usr/local/bin/python3",
            "-I",
            "-c",
            watchdog,
        )
    )
    # Public host key pin from the owned server, never private credential bytes.
    host_public = wait_public(session.docker, server, "/etc/ssh/keys/ssh_host_ed25519_key.pub")
    if re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?", host_public) is None:
        raise ControlError("HOST_PUBLIC_KEY")
    session.docker.call(
        (
            "exec",
            "-i",
            client.name,
            "/bin/sh",
            "-c",
            "umask 077; cat > /run/control/known_hosts",
        ),
        payload=server.name.encode() + b" " + host_public + b"\n",
    )
    ssh = (
        "exec",
        "-i",
        client.name,
        "/usr/bin/ssh",
        "-T",
        "-i",
        "/run/control/id",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "UserKnownHostsFile=/run/control/known_hosts",
        "-o",
        "ConnectTimeout=3",
        "trader@" + server.name,
    )
    # SSH is retried only while the owned fixture starts, with a hard deadline.
    ready = False
    for _attempt in range(8):
        try:
            session.docker.call((*ssh, "true"), timeout=5)
            ready = True
            break
        except ControlError:
            pause()
    if not ready:
        raise ControlError("SSH_FIXTURE_UNAVAILABLE")
    return network, client, server, ssh


def _observe_fixture(
    session: RunState, server: Resource, ssh: tuple[str, ...], cases: dict[str, Case]
) -> None:
    cases["C3_RUNTIME"] = judge(
        "C3_RUNTIME",
        runtime_metadata(session.docker.inspect(server), session.image, session.keys),
        frozenset({"image_exact", "running", "bootstrap_exact", "other_env_clean"}),
    )
    root = facts(
        root_exec(
            session.docker,
            server,
            ROOT_PROBE,
            {
                "key_hashes": dict(
                    zip(
                        ("TRADER_VAULT_KEY", "TRADER_VAULT_KEY_NEXT"),
                        (digest(value.encode()) for value in session.keys),
                        strict=True,
                    )
                ),
                "baked": {path: session.source_pins[name] for path, name in BAKED_FILES.items()},
            },
        ),
        ROOT_FACTS | {"complete"},
    )
    cases["SOURCE_IMAGE"] = judge(
        "SOURCE_IMAGE",
        {
            key: root[key]
            for key in ("complete", "root_uid", "aarch64", "python_3148", "baked_match")
        },
        frozenset({"root_uid", "aarch64", "python_3148", "baked_match"}),
    )
    cases["C3_DATA"] = judge(
        "C3_DATA",
        {
            "complete": False,
            "data_complete": root["complete"],
            "keys_match": root["keys_match"],
            "no_key_on_data": root["no_key_on_data"],
            "logs_clean": False,
        },
        CASE_FIELDS["C3_DATA"],
    )
    payload = {"fingerprints": [[len(item), digest(item)] for item in session.needles]}
    # Program travels through SSH stdin; no key value is ever given to uid1000.
    observed = facts(
        strict_json(
            session.docker.call(
                (*ssh, "/usr/local/bin/python3 -I -c " + shlex.quote(SSH_PROBE)),
                payload=json.dumps(payload).encode(),
                timeout=90,
            )
        ),
        SSH_FACTS | {"complete"},
    )
    cases["C1"] = judge(
        "C1",
        {
            key: observed[key]
            for key in (
                "complete",
                "uid1000",
                "trader_groups",
                "no_key_env",
                "proc1_denied",
                "no_canary_visible",
            )
        },
        frozenset({"uid1000", "trader_groups", "no_key_env", "proc1_denied", "no_canary_visible"}),
    )
    c4 = {
        key: observed[key]
        for key in SSH_FACTS - {"no_key_env", "proc1_denied", "no_canary_visible", "trader_groups"}
    }
    c4.update(
        {
            "complete": observed["complete"]
            and root["c4_paths_present"]
            and root["capability_scan_complete"],
            "no_setuid": root["no_setuid"],
            "no_file_capabilities": root["no_file_capabilities"],
        }
    )
    cases["C4"] = judge("C4", c4, frozenset(c4) - {"complete"})


def _role_groups(session: RunState, server: Resource, cases: dict[str, Case]) -> None:
    group_rows = []
    for uid, groups in ((1001, [1001, 1004]), (1002, [1002, 1004]), (1003, [1003, 1004, 1005])):
        raw = session.docker.call(
            (
                "exec",
                "-i",
                "--user",
                "0",
                server.name,
                "/usr/bin/setpriv",
                "--reuid=" + str(uid),
                "--regid=" + str(uid),
                "--init-groups",
                "--no-new-privs",
                "--bounding-set=-all",
                "--inh-caps=-all",
                "--ambient-caps=-all",
                "--",
                "/usr/bin/env",
                "-i",
                "PATH=/usr/local/bin:/usr/bin:/bin",
                "/usr/local/bin/python3",
                "-I",
                "-c",
                GROUP_PROBE,
            ),
            payload=json.dumps({"uid": uid, "groups": groups}).encode(),
        )
        group_rows.append(facts(strict_json(raw), GROUP_FACTS | {"complete"}))
    cases["C4_ROLES"] = judge(
        "C4_ROLES",
        {key: all(row[key] for row in group_rows) for key in GROUP_FACTS | {"complete"}},
        GROUP_FACTS,
    )


def _complete_log_profile(rows: object) -> bool:
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        return False
    host = rows[0].get("HostConfig")
    state = rows[0].get("State")
    logging = host.get("LogConfig") if type(host) is dict else None
    return (
        type(state) is dict
        and state.get("Running") is False
        and type(logging) is dict
        and logging.get("Type") == "json-file"
        and type(logging.get("Config")) is dict
        and logging["Config"] == {"max-size": "-1", "mode": "blocking"}
    )


def _logs(session: RunState, server: Resource, cases: dict[str, Case]) -> None:
    # No tail/since filtering: only a complete, nonrotating, blocking log stream qualifies.
    logs = session.docker.call(("container", "logs", server.name))
    logs_clean = not contains(logs + session.docker.last_stderr, session.needles)
    try:
        rows = session.docker.inspect(server)
        complete = owned(
            rows, server, session.run_id, session.source_hash
        ) and _complete_log_profile(rows)
    except (ControlError, KeyError):
        complete = False
    complete = (
        complete
        and not session.docker.budget.is_set()
        and len(logs) <= MAX_REPLY
        and len(session.docker.last_stderr) <= MAX_REPLY
    )
    prior = cases["C3_DATA"]
    cases["C3_DATA"] = judge(
        "C3_DATA",
        {
            "complete": complete and prior.facts.get("data_complete", False),
            **prior.facts,
            "logs_clean": logs_clean,
        },
        CASE_FIELDS["C3_DATA"],
    )


def run(image: str, label: str, source_manifest: Path, output: Path, context: str) -> int:
    if (
        type(image) is not str
        or type(label) is not str
        or IMAGE.fullmatch(image) is None
        or LABEL.fullmatch(label) is None
    ):
        raise ControlError("CLOSED_ARGUMENTS")
    if context not in {"desktop-linux", "default"}:
        raise ControlError("LOCAL_CONTEXT")
    if output.exists() or output.is_symlink() or output.parent.is_symlink():
        raise ControlError("OUTPUT_MUST_BE_FRESH")
    source_pins, artifacts = manifest(source_manifest, image)
    source_hash = digest(source_manifest.read_bytes())
    output.mkdir(parents=False, exist_ok=False)
    docker = Docker(context)
    resources: list[Resource] = []
    run_id = secrets.token_hex(8)
    prefix = "cc-" + label + "-" + run_id
    keys = (canary(), canary())
    needles = variants(keys)
    cases = {name: Case(name, Outcome.UNQUALIFIED, {}) for name in REQUESTED}
    session = RunState(
        docker, image, resources, run_id, source_hash, prefix, keys, needles, source_pins, artifacts
    )
    failure = None
    try:
        local_context(docker)
        _measure_image(session, cases)
        network, client, server, ssh = _launch_fixture(session)
        cases["ISOLATION"] = isolation(docker, network, (client, server), image)
        cases["HEALTH"] = health(docker, server)
        _observe_fixture(session, server, ssh, cases)
        _role_groups(session, server, cases)
        # Close the measured log lifetime before retrieval; mutate only our observed identity.
        if not owned(docker.inspect(server), server, run_id, source_hash):
            raise ControlError("CREATE_OWNERSHIP")
        docker.call(("container", "stop", "--time", "35", server.name), timeout=45)
        _logs(session, server, cases)
        # Full source/artifact identity is checked again after observations.
        if manifest(source_manifest, image) != (source_pins, artifacts):
            raise ControlError("INPUT_CHANGED")
        if digest(source_manifest.read_bytes()) != source_hash:
            raise ControlError("INPUT_CHANGED")
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        tarfile.TarError,
        subprocess.SubprocessError,
    ) as error:
        code = str(error) if type(error) is ControlError else "OPERATION_UNAVAILABLE"
        failure = code if code in FAILURE_CODES else "OPERATION_UNAVAILABLE"
    finally:
        clean = cleanup(docker, resources, run_id, source_hash)
        cases["CLEANUP"] = judge(
            "CLEANUP",
            {"complete": True, "owned_resources_removed": clean},
            frozenset({"owned_resources_removed"}),
        )
    outcomes = [row.outcome for row in cases.values()]
    outcome = (
        Outcome.FAIL
        if Outcome.FAIL in outcomes
        else (Outcome.UNQUALIFIED if failure or Outcome.UNQUALIFIED in outcomes else Outcome.PASS)
    )
    if failure and all(row.outcome is Outcome.PASS for row in cases.values()):
        cases["SOURCE_IMAGE"] = Case("SOURCE_IMAGE", Outcome.UNQUALIFIED, {})
    report = {
        "v": 1,
        "scope": "C1_C3_C4_AFFECTED_IMAGE",
        "outcome": outcome.value,
        "image_id": image,
        "source_manifest_sha256": source_hash,
        "source_pins": source_pins,
        "cases": [cases[name].body() for name in sorted(cases)],
        "not_measured": NOT_MEASURED,
        "original_global_C3_satisfied": False,
        "phase_complete": False,
        "command_receipts": docker.receipts,
        "failure": failure,
        "resources": [row.name for row in resources],
    }
    held = validate_report(report)
    (output / "result.json").write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    # Only closed status: raw stdout/stderr/Env/private keys never enter evidence.
    print(
        json.dumps(
            {
                "outcome": outcome.value,
                "result_sha256": digest((output / "result.json").read_bytes()),
            }
        )
    )
    return 0 if outcome is Outcome.PASS else 1 if outcome is Outcome.FAIL else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--source-manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--context", choices=("desktop-linux", "default"), default="desktop-linux")
    arguments = parser.parse_args()
    try:
        return run(
            arguments.image_id,
            arguments.label,
            arguments.source_manifest,
            arguments.output,
            arguments.context,
        )
    except (OSError, ValueError, TypeError, KeyError):
        print('{"outcome":"UNQUALIFIED","failure":"INPUT_OR_OUTPUT_REFUSED"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
