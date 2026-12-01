"""Fixed public Gemma input acquisition, never a product/build/runtime admission."""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/p8-cli-artifacts/gemma4-e4b")
DISCOVERY = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/integration/p8-resume-20261201/"
    "model-proof/gemma4-e4b-discovery"
)
DISCOVERY_SHA = "7844d5cec3c62aa412037cfd28f71ad313b5c0655054156debe9cc7f84faadd3"
VENDOR_SHA = "dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c"
OWNER = "p8_provider_completion-gemma4-e4b-20261201"
CHUNK = 1024 * 1024
PROGRESS_BYTES = 256 * CHUNK
RECEIPT = ROOT / "PROVENANCE.json"
STATE = {}
RECEIPT_ID = None


class AcquisitionError(Exception):
    pass


class HTTPSOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise AcquisitionError("NON_HTTPS_REDIRECT")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@dataclass(frozen=True)
class Spec:
    kind: str
    size: int
    sha256: str
    relative: str

    @property
    def url(self):
        return "https://registry.ollama.ai/v2/library/gemma4/blobs/sha256:" + self.sha256


def utc():
    return datetime.now(timezone.utc).isoformat()


def identity(info):
    return [info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns]


def regular(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise AcquisitionError("CACHE_NOT_REGULAR")
    return identity(info)


def small_bytes(path, maximum):
    with path.open("rb") as source:
        data = source.read(maximum + 1)
    if len(data) > maximum:
        raise AcquisitionError("METADATA_SIZE")
    return data


def sanitized_error(data):
    text = data.decode("utf-8", errors="replace")
    text = re.sub(r"(?i)https?://[^\s<>\"']+", "<URL_REDACTED>", text)
    return re.sub(r"(?i)(token|signature|authorization|cookie|x-amz-[a-z-]+)\s*[:=]\s*[^\s,;]+", r"\1=<REDACTED>", text).strip()


def same_path(path, held):
    if regular(path) != held:
        raise AcquisitionError("CACHE_CHANGED")


def hash_held(stream, expected_size):
    digest = hashlib.sha256()
    total = 0
    head = b""
    while total < expected_size:
        data = stream.read(min(CHUNK, expected_size - total))
        if not data:
            raise AcquisitionError("CACHE_SHORT")
        if len(head) < 24:
            head += data[: 24 - len(head)]
        digest.update(data)
        total += len(data)
    if stream.read(1):
        raise AcquisitionError("CACHE_EXTRA")
    return digest, head


def verified_path(path, spec):
    before = regular(path)
    if before[3] != spec.size:
        raise AcquisitionError("CACHE_SIZE")
    with path.open("rb") as source:
        if identity(os.fstat(source.fileno())) != before:
            raise AcquisitionError("CACHE_OPEN_CHANGED")
        digest, head = hash_held(source, spec.size)
        if identity(os.fstat(source.fileno())) != before:
            raise AcquisitionError("CACHE_READ_CHANGED")
    same_path(path, before)
    if digest.hexdigest() != spec.sha256:
        raise AcquisitionError("CACHE_SHA256")
    return before, head


def save():
    global RECEIPT_ID
    STATE["updated_utc"] = utc()
    encoded = (json.dumps(STATE, indent=2, sort_keys=True) + "\n").encode("ascii")
    temporary = ROOT / (".PROVENANCE." + str(os.getpid()) + ".tmp")
    if RECEIPT_ID is None:
        with RECEIPT.open("xb") as target:
            target.write(encoded)
            target.flush()
            os.fsync(target.fileno())
    else:
        same_path(RECEIPT, RECEIPT_ID)
        with temporary.open("xb") as target:
            target.write(encoded)
            target.flush()
            os.fsync(target.fileno())
        same_path(RECEIPT, RECEIPT_ID)
        os.replace(temporary, RECEIPT)
    RECEIPT_ID = regular(RECEIPT)


def publish(part, spec, final_identity, head, origin):
    same_path(part, final_identity)
    final = ROOT / spec.relative
    # Windows rename is atomic and fails when the destination already exists.
    os.rename(part, final)
    if regular(final)[:3] != final_identity[:3] or final.stat().st_size != spec.size:
        raise AcquisitionError("PUBLISH_CHANGED")
    STATE["files"][spec.relative] = {
        "state": "VERIFIED_INPUT_BYTES",
        "kind": spec.kind,
        "expected_bytes": spec.size,
        "expected_sha256": spec.sha256,
        "actual_bytes": spec.size,
        "actual_sha256": spec.sha256,
        "identity": regular(final),
        "origin": origin,
        "verified_utc": utc(),
        "first_24_bytes_hex": head.hex(),
    }
    save()
    print(json.dumps({"event": "INPUT_VERIFIED", "kind": spec.kind, "bytes": spec.size}), flush=True)


def copy_public(source, spec):
    source_identity, _ = verified_path(source, spec)
    part = ROOT / (spec.relative + ".part." + OWNER)
    if part.exists():
        raise AcquisitionError("COPY_PART_EXISTS")
    digest = hashlib.sha256()
    head = b""
    with source.open("rb") as held, part.open("xb") as target:
        if identity(os.fstat(held.fileno())) != source_identity:
            raise AcquisitionError("SOURCE_CHANGED")
        remaining = spec.size
        while remaining:
            data = held.read(min(CHUNK, remaining))
            if not data:
                raise AcquisitionError("SOURCE_SHORT")
            if len(head) < 24:
                head += data[: 24 - len(head)]
            target.write(data)
            digest.update(data)
            remaining -= len(data)
        if held.read(1) or identity(os.fstat(held.fileno())) != source_identity:
            raise AcquisitionError("SOURCE_CHANGED")
        same_path(source, source_identity)
        target.flush()
        os.fsync(target.fileno())
        final_identity = identity(os.fstat(target.fileno()))
    if digest.hexdigest() != spec.sha256:
        raise AcquisitionError("SOURCE_SHA256")
    publish(part, spec, final_identity, head, {"type": "VERIFIED_PUBLIC_CACHE", "path": str(source), "identity": source_identity})


def read_headers(pipe):
    for _ in range(12):
        line = pipe.readline(65_537)
        if not line:
            raise AcquisitionError("HTTP_HEADER_EOF")
        if not line.startswith(b"HTTP/"):
            raise AcquisitionError("HTTP_STATUS_LINE")
        parts = line.split(None, 2)
        if len(parts) < 2 or not parts[1].isdigit():
            raise AcquisitionError("HTTP_STATUS_LINE")
        status = int(parts[1])
        size = len(line)
        headers = {}
        while True:
            line = pipe.readline(65_537)
            size += len(line)
            if not line or size > 65_536:
                raise AcquisitionError("HTTP_HEADERS_SIZE")
            if line in {b"\r\n", b"\n"}:
                break
            key, separator, value = line.partition(b":")
            if not separator:
                raise AcquisitionError("HTTP_HEADER_SHAPE")
            key = key.strip().lower()
            if key in {b"content-length", b"content-range", b"content-encoding"}:
                if key in headers:
                    raise AcquisitionError("HTTP_DUPLICATE_BOUND")
                headers[key] = value.strip()
        if 300 <= status < 400 or status == 100:
            continue
        return status, headers
    raise AcquisitionError("HTTP_REDIRECT_BOUND")


def transfer(spec):
    part = ROOT / (spec.relative + ".part." + OWNER)
    prior = STATE["files"].get(spec.relative)
    if part.exists():
        if prior is None or prior.get("state") != "PARTIAL" or prior.get("part") != str(part):
            raise AcquisitionError("PART_OWNER_OR_RETIREMENT_UNKNOWN")
        before = regular(part)
        if before != prior.get("part_identity"):
            raise AcquisitionError("PART_CHANGED")
        mode = "r+b"
    else:
        before = None
        mode = "x+b"
    process = None
    status = None
    curl_exit = None
    started = time.monotonic()
    with part.open(mode) as target:
        held = identity(os.fstat(target.fileno()))
        if before is not None and held != before:
            raise AcquisitionError("PART_OPEN_CHANGED")
        offset = held[3]
        if not 0 <= offset <= spec.size:
            raise AcquisitionError("PART_SIZE")
        target.seek(0)
        digest, head = hash_held(target, offset)
        if before is not None and digest.hexdigest() != prior["partial_sha256"]:
            raise AcquisitionError("PART_SHA256_CHANGED")
        target.seek(offset)
        actual = offset
        STATE["files"][spec.relative] = {
            "state": "DOWNLOADING", "kind": spec.kind,
            "expected_bytes": spec.size, "expected_sha256": spec.sha256,
            "part": str(part), "part_identity": held,
            "started_utc": utc(), "resumed_at": offset, "source_url": spec.url,
        }
        save()
        print(json.dumps({"event": "DOWNLOAD_START", "kind": spec.kind, "offset": offset, "expected_bytes": spec.size}), flush=True)
        try:
            if actual != spec.size:
                args = [
                    "curl.exe", "--ipv4", "--location", "--max-redirs", "10",
                    "--proto", "=https", "--proto-redir", "=https",
                    "--fail", "--silent", "--show-error", "--include",
                    "--header", "Accept-Encoding: identity",
                    "--max-filesize", str(spec.size - offset),
                ]
                if offset:
                    args.extend(["--range", str(offset) + "-"])
                args.append(spec.url)
                process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
                STATE["active_curl_pid"] = process.pid
                save()
                status, headers = read_headers(process.stdout)
                if status != (206 if offset else 200):
                    raise AcquisitionError("HTTP_STATUS_" + str(status))
                if headers.get(b"content-length") != str(spec.size - offset).encode():
                    raise AcquisitionError("HTTP_CONTENT_LENGTH")
                if headers.get(b"content-encoding", b"identity").lower() != b"identity":
                    raise AcquisitionError("HTTP_CONTENT_ENCODING")
                if offset and headers.get(b"content-range") != ("bytes " + str(offset) + "-" + str(spec.size - 1) + "/" + str(spec.size)).encode():
                    raise AcquisitionError("HTTP_CONTENT_RANGE")
                next_progress = ((actual // PROGRESS_BYTES) + 1) * PROGRESS_BYTES
                while True:
                    data = process.stdout.read(min(CHUNK, spec.size - actual + 1))
                    if not data:
                        break
                    if len(data) > spec.size - actual:
                        raise AcquisitionError("HTTP_EXTRA_BYTES")
                    if len(head) < 24:
                        head += data[: 24 - len(head)]
                    target.write(data)
                    digest.update(data)
                    actual += len(data)
                    if actual >= next_progress:
                        print(json.dumps({"event": "DOWNLOAD_PROGRESS", "kind": spec.kind, "actual_bytes": actual, "expected_bytes": spec.size}), flush=True)
                        next_progress += PROGRESS_BYTES
                curl_exit = process.wait()
                error_output = process.stderr.read(8193)
                if len(error_output) > 8192:
                    raise AcquisitionError("CURL_ERROR_OUTPUT_BOUND")
                if curl_exit != 0:
                    STATE["last_sanitized_transport_reason"] = sanitized_error(error_output)
                    raise AcquisitionError("CURL_EXIT_" + str(curl_exit))
            if actual != spec.size:
                raise AcquisitionError("HTTP_SHORT_BYTES")
            if digest.hexdigest() != spec.sha256:
                raise AcquisitionError("BLOB_SHA256")
            target.flush()
            os.fsync(target.fileno())
            final_identity = identity(os.fstat(target.fileno()))
            same_path(part, final_identity)
        except BaseException as exc:
            if process is not None:
                if process.poll() is None:
                    process.terminate()
                curl_exit = process.wait()
                error_output = process.stderr.read(8193)
                if error_output:
                    STATE["last_sanitized_transport_reason"] = sanitized_error(error_output[:8192])
            if isinstance(exc, urllib.error.HTTPError):
                status = exc.code
                exc.close()
                error_code = "HTTP_STATUS_" + str(status)
            else:
                error_code = str(exc) if isinstance(exc, AcquisitionError) else type(exc).__name__
            target.flush()
            os.fsync(target.fileno())
            STATE["files"][spec.relative].update({
                "state": "PARTIAL", "part_identity": identity(os.fstat(target.fileno())),
                "actual_bytes": actual, "partial_sha256": digest.hexdigest(),
                "error": error_code,
                "http_status": status, "curl_exit": curl_exit,
                "sanitized_transport_reason": STATE.get("last_sanitized_transport_reason"),
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "finished_utc": utc(),
            })
            STATE["state"] = "PARTIAL_OR_ERROR_NOT_QUALIFIED"
            STATE.setdefault("transfer_errors", []).append(dict(STATE["files"][spec.relative]))
            STATE.pop("active_curl_pid", None)
            save()
            raise
        finally:
            if process is not None:
                if process.poll() is None:
                    process.terminate()
                process.wait()
                process.stdout.close()
                process.stderr.close()
    STATE.pop("active_curl_pid", None)
    publish(part, spec, final_identity, head, {"type": "PUBLIC_HTTPS", "client": "curl_Schannel_certificate_verified_IPv4", "url": spec.url, "http_status": status, "curl_exit": curl_exit, "resumed_at": offset, "elapsed_seconds": round(time.monotonic() - started, 3)})


def main():
    global STATE, RECEIPT_ID
    discovery_raw = small_bytes(DISCOVERY / "DISCOVERY.json", 14_394)
    if hashlib.sha256(discovery_raw).hexdigest() != DISCOVERY_SHA:
        raise AcquisitionError("DISCOVERY_PIN")
    discovery = json.loads(discovery_raw)
    vendor_spec = Spec("vendor_manifest", 1552, VENDOR_SHA, "manifest.json")
    raw = small_bytes(DISCOVERY / "tag-manifest.raw.json", 1552)
    if len(raw) != vendor_spec.size or hashlib.sha256(raw).hexdigest() != VENDOR_SHA:
        raise AcquisitionError("VENDOR_PIN")
    vendor = json.loads(raw)
    if vendor.get("runner") != "llamacpp" or vendor.get("format") != "gguf":
        raise AcquisitionError("VENDOR_BRANCH")
    specs = tuple(Spec("config" if i == 0 else d["mediaType"].rsplit(".", 1)[1], d["size"], d["digest"][7:], "blobs/sha256-" + d["digest"][7:]) for i, d in enumerate([vendor["config"], *vendor["layers"]]))
    if len(specs) != 7 or sum(s.size for s in specs) != 6_583_656_505:
        raise AcquisitionError("DESCRIPTOR_PINS")
    if RECEIPT.exists():
        RECEIPT_ID = regular(RECEIPT)
        if RECEIPT_ID[3] > 262_144:
            raise AcquisitionError("RECEIPT_SIZE")
        STATE = json.loads(small_bytes(RECEIPT, 262_144))
        same_path(RECEIPT, RECEIPT_ID)
        if STATE.get("owner") != OWNER or STATE.get("discovery_sha256") != DISCOVERY_SHA or STATE.get("vendor_sha256") != VENDOR_SHA:
            raise AcquisitionError("RECEIPT_OWNER")
        if STATE.get("active_curl_pid") is not None:
            raise AcquisitionError("PRIOR_TRANSFER_RETIREMENT_UNKNOWN")
        if "transfer_errors" not in STATE:
            STATE["transfer_errors"] = [dict(row) for row in STATE["files"].values() if row.get("state") == "PARTIAL"]
    else:
        STATE = {
            "format": "p8.ollama-public-model-inputs.v1", "owner": OWNER,
            "model": "gemma4:e4b", "runner": "llamacpp", "weight_format": "gguf",
            "discovery_path": str(DISCOVERY / "DISCOVERY.json"), "discovery_sha256": DISCOVERY_SHA,
            "vendor_sha256": VENDOR_SHA, "vendor_bytes": 1552,
            "index_provenance": {"path": str(DISCOVERY / "tag-index.raw.json"), "bytes": 470, "sha256": discovery["manifest_list"]["sha256"]},
            "state": "PREPARING_NOT_QUALIFIED", "started_utc": utc(), "files": {},
            "built": False, "installed": False, "enabled": False, "executed": False,
            "inference": False, "signature_verified": False, "automatic_retries": 0,
            "redirect_headers_or_signed_urls_recorded": False,
        }
    free = shutil.disk_usage(ROOT).free
    needed = sum(s.size for s in (vendor_spec, *specs) if not (ROOT / s.relative).exists())
    STATE["disk_headroom_before"] = {"free_bytes": free, "remaining_full_input_bytes_upper_bound": needed, "observed_utc": utc()}
    if free < needed:
        raise AcquisitionError("DISK_HEADROOM")
    STATE["state"] = "PREPARING_NOT_QUALIFIED"
    diagnostic = Path(__file__).with_name("projector-transport-diagnostic.json")
    diagnostic_raw = small_bytes(diagnostic, 16_384)
    STATE["transport_diagnostic"] = {"path": str(diagnostic), "sha256": hashlib.sha256(diagnostic_raw).hexdigest(), "result": "CERTIFICATE_VERIFIED_IPV4_HTTP206_16384_BYTES", "historical_error_messages": "Original discarded messages cannot be reconstructed; three original error records preserved."}
    save()
    for spec in (vendor_spec, *sorted(specs, key=lambda s: s.size)):
        final = ROOT / spec.relative
        if final.exists():
            observed, head = verified_path(final, spec)
            STATE["files"][spec.relative] = {"state": "VERIFIED_INPUT_BYTES", "kind": spec.kind, "expected_bytes": spec.size, "expected_sha256": spec.sha256, "actual_bytes": spec.size, "actual_sha256": spec.sha256, "identity": observed, "origin": {"type": "REVERIFIED_EXISTING_CACHE"}, "verified_utc": utc(), "first_24_bytes_hex": head.hex()}
            save()
            print(json.dumps({"event": "CACHE_REVERIFIED", "kind": spec.kind, "bytes": spec.size}), flush=True)
            continue
        cached = DISCOVERY / ("tag-manifest.raw.json" if spec.kind == "vendor_manifest" else "sha256-" + spec.sha256)
        if cached.exists():
            copy_public(cached, spec)
        else:
            transfer(spec)
    STATE["state"] = "ALL_PINNED_INPUT_BYTES_VERIFIED_NOT_BUILT"
    STATE["verified_descriptor_count"] = 7
    STATE["verified_blob_bytes"] = sum(s.size for s in specs)
    STATE["download_summary"] = {"descriptor_count": 7, "verified_descriptor_count": 7, "verified_blob_bytes": sum(s.size for s in specs), "remaining_blob_bytes": 0, "remaining_kinds": [], "failed_projector_attempts_preserved": len(STATE.get("transfer_errors", [])), "no_further_retry_running": True, "model_get_attempted": True}
    STATE["completed_utc"] = utc()
    STATE["disk_free_after_bytes"] = shutil.disk_usage(ROOT).free
    save()
    print(json.dumps({"event": "ALL_INPUTS_VERIFIED", "blob_count": 7, "blob_bytes": sum(s.size for s in specs), "built": False, "installed": False}), flush=True)


if __name__ == "__main__":
    try:
        main()
    except BaseException as error:
        code = str(error) if isinstance(error, AcquisitionError) else type(error).__name__
        if STATE and RECEIPT_ID is not None and STATE.get("state") != "PARTIAL_OR_ERROR_NOT_QUALIFIED":
            STATE["state"] = "ERROR_NOT_QUALIFIED"
            STATE["error"] = code
            save()
        print(json.dumps({"event": "ACQUISITION_STOPPED", "error": code, "qualified": False}), flush=True)
        sys.exit(1)
