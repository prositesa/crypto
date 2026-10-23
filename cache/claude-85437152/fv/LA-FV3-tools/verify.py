"""LA-FV3: independent check of the fixtures against provenance and the raw captures (no network).

Usage: python -I verify.py <fixtures dir> <raw run dir> [<raw run dir> ...]

Checks:
- every request was a keyless https GET with only the three allowed headers, and a recorded final_url is on the
  requested scheme and host; every raw body matches its full_body_sha256;
- the top provenance names the sha256 and bytes of each venue provenance.json and of each fixture file;
- each fixture file has the sha256 and bytes its venue provenance names, is at most 300,000 bytes and parses
  (plain json and Decimal);
- each capture: the trimmed-body sha256, the request URL and status, and the body against the full body.
  An untrimmed body equals the full body. A trimmed body equals the full body everywhere except at the cuts the
  capture declares in "cuts": elsewhere every dict has exactly the full dict's keys in the same order, every list
  has the full list's length, and every leaf is byte-equal (compact form). At a declared list cut the kept elements
  are whole elements of the full list, in response order. A declared dict cut keeps whole entries in response
  order and is allowed only where ALLOWED_DICT_CUTS names it. Every cut has its declared counts, every declared
  cut exists, the cuts equal those in the venue provenance, and "kept" is the text of the cuts.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import urllib.parse
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build import compact, parse

MAX_FILE_BYTES = 300_000
ALLOWED_HEADERS = {"Accept", "Accept-encoding", "User-agent"}
# The only dict-map cut the fixtures may use: Kraken AssetPairs?aclass_base=tokenized_asset keeps 3 named pairs.
ALLOWED_DICT_CUTS = {("kraken", "spot.json", "AssetPairs_tokenized_asset", ("result",))}

Path = tuple[str | int, ...]
_RAW: dict[tuple[str, str], Any] = {}  # parsed raw bodies by (path, sha256): the raw files are 29 MB


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fmt(path: Path) -> str:
    return ".".join(str(p) for p in path) or "<root>"


def in_order(kept: list[str], full: list[str]) -> bool:
    """True when kept is a subsequence of full (each kept item matches a later full item than the previous one)."""
    rest: Iterator[str] = iter(full)
    return all(any(k == f for f in rest) for k in kept)


def cut_text(cuts: list[dict[str, Any]]) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in c['path'])}: {c['kept']} of {c['of']}{' keys' if c['kind'] == 'dict' else ''}" for c in cuts)


class TrimCheck:
    """Compares one trimmed body with its full body, allowing differences only at the declared cuts."""

    def __init__(self, where: str, key: tuple[str, str, str], cuts: list[dict[str, Any]], errs: list[str]) -> None:
        self.where = where
        self.key = key
        self.cuts = {tuple(c["path"]): c for c in cuts}
        self.n_declared = len(cuts)
        self.seen: set[Path] = set()
        self.errs = errs

    def err(self, path: Path, msg: str) -> None:
        self.errs.append(f"{self.where}:{fmt(path)} {msg}")

    def run(self, trim: Any, full: Any) -> None:
        if self.n_declared != len(self.cuts):
            self.err((), "two cuts declare the same path")
        self.walk(trim, full, ())
        for path in sorted(self.cuts.keys() - self.seen, key=str):
            self.err(path, "declared cut path not found in the body")

    def walk(self, trim: Any, full: Any, path: Path) -> None:
        cut = self.cuts.get(path)
        if cut is not None:
            self.seen.add(path)
            self.check_cut(cut, trim, full, path)
        elif isinstance(trim, dict) and isinstance(full, dict):
            if list(trim) != list(full):
                missing = [k for k in full if k not in trim]
                extra = [k for k in trim if k not in full]
                self.err(path, f"dict keys differ from the full body with no declared cut (missing {missing}, extra {extra}, or order)")
            for k, v in trim.items():
                if k in full:
                    self.walk(v, full[k], (*path, k))
        elif isinstance(trim, list) and isinstance(full, list):
            if len(trim) != len(full):
                self.err(path, f"list length {len(trim)} differs from the full body's {len(full)} with no declared cut")
            else:
                for i, (a, b) in enumerate(zip(trim, full, strict=True)):
                    self.walk(a, b, (*path, i))
        elif isinstance(trim, (dict, list)) or isinstance(full, (dict, list)):
            self.err(path, f"type differs ({type(trim).__name__} kept, {type(full).__name__} in the full body)")
        elif compact(trim) != compact(full):
            self.err(path, "value differs")

    def check_cut(self, cut: dict[str, Any], trim: Any, full: Any, path: Path) -> None:
        kind = cut.get("kind")
        if kind == "list":
            if not (isinstance(trim, list) and isinstance(full, list)):
                self.err(path, "declared list cut is not a list in both bodies")
                return
            if not in_order([compact(e) for e in trim], [compact(e) for e in full]):
                self.err(path, "kept elements are not whole elements of the full list in response order")
        elif kind == "dict":
            if (*self.key, path) not in ALLOWED_DICT_CUTS:
                self.err(path, "dict cut not allowed here (ALLOWED_DICT_CUTS)")
            if not (isinstance(trim, dict) and isinstance(full, dict)):
                self.err(path, "declared dict cut is not a dict in both bodies")
                return
            if not in_order(list(trim), list(full)):
                self.err(path, "kept keys are not keys of the full dict in response order")
            for k, v in trim.items():
                if k in full and compact(v) != compact(full[k]):
                    self.err((*path, k), "entry differs from the full body (a dict cut keeps whole entries)")
        else:
            self.err(path, f"unknown cut kind {kind!r}")
            return
        if len(trim) != cut.get("kept") or len(full) != cut.get("of"):
            self.err(path, f"declared counts {cut.get('kept')} of {cut.get('of')} differ from the bodies ({len(trim)} of {len(full)})")


def check_requests(recs: dict[str, tuple[pathlib.Path, dict[str, Any]]], errs: list[str]) -> None:
    for rid, (run, r) in recs.items():
        if r["method"] != "GET" or not r["url"].startswith("https://"):
            errs.append(f"{rid} not https GET")
        if set(r.get("request_headers", {})) - ALLOWED_HEADERS:
            errs.append(f"{rid} extra request header")
        final = r.get("final_url")
        if final is not None:
            asked, got = urllib.parse.urlsplit(r["url"]), urllib.parse.urlsplit(final)
            if (got.scheme, got.hostname) != (asked.scheme, asked.hostname):
                errs.append(f"{rid} answered from another host: {final}")
        if r.get("raw_file") is None:
            continue
        data = (run / r["raw_file"]).read_bytes()
        if sha(data) != r["full_body_sha256"]:
            errs.append(f"{rid} raw sha mismatch")


def raw_body(path: pathlib.Path) -> Any:
    data = path.read_bytes()
    key = (str(path), sha(data))
    if key not in _RAW:
        _RAW[key] = parse(data)
    return _RAW[key]


def check_capture(
    venue: str,
    fname: str,
    name: str,
    capd: dict[str, Any],
    cuts_declared: list[dict[str, Any]] | None,
    pc: dict[str, Any],
    recs: dict[str, tuple[pathlib.Path, dict[str, Any]]],
    errs: list[str],
) -> str:
    """capd is the capture parsed with the numbers' text kept (for the body); cuts_declared is its "cuts" read with
    plain json (paths and counts as int)."""
    where = f"{venue}/{fname}:{name}"
    if sha(compact(capd["body"]).encode("utf-8")) != pc["trimmed_body_sha256"]:
        errs.append(f"{where} trimmed sha mismatch")
    run, r = recs[pc["request_id"]]
    if capd["request"]["url"] != r["url"] or compact(capd["request"]["http_status"]) != str(r["http_status"]):
        errs.append(f"{where} request mismatch")
    full = raw_body(run / r["raw_file"])
    if capd["trimmed"]:
        cuts = cuts_declared or []
        if not cuts:
            errs.append(f"{where} trimmed but declares no cuts")
        if cuts != pc.get("cuts"):
            errs.append(f"{where} cuts differ from the venue provenance")
        if capd.get("kept") != cut_text(cuts):
            errs.append(f"{where} kept text {capd.get('kept')!r} is not the text of the cuts {cut_text(cuts)!r}")
        TrimCheck(where, (venue, fname, name), cuts, errs).run(capd["body"], full)
    else:
        if cuts_declared is not None or "cuts" in pc:
            errs.append(f"{where} untrimmed but declares cuts")
        if compact(capd["body"]) != compact(full):
            errs.append(f"{where} untrimmed body differs from the full body")
    return f"{where} status={r['http_status']} trimmed={capd['trimmed']} {capd.get('kept', '')}"


def verify(fx: pathlib.Path, runs: list[pathlib.Path]) -> tuple[list[str], dict[str, int], list[str]]:
    """Returns (errors, counts, one line per capture)."""
    recs: dict[str, tuple[pathlib.Path, dict[str, Any]]] = {}
    for run in runs:
        for r in json.loads((run / "index.json").read_text(encoding="utf-8"))["requests"]:
            recs[r["id"]] = (run, r)
    errs: list[str] = []
    lines: list[str] = []
    check_requests(recs, errs)
    top = json.loads((fx / "provenance.json").read_text(encoding="utf-8"))
    n_files = n_caps = 0
    for venue, vinfo in top["venues"].items():
        pdata = (fx / venue / "provenance.json").read_bytes()
        if sha(pdata) != vinfo["provenance.json"]["sha256"] or len(pdata) != vinfo["provenance.json"]["bytes"]:
            errs.append(f"{venue}/provenance.json sha/bytes mismatch with top provenance")
        prov = json.loads(pdata)
        if set(prov["files"]) != set(vinfo["files"]):
            errs.append(f"{venue}: the files named by the top provenance differ from the venue provenance")
        for fname, meta in prov["files"].items():
            n_files += 1
            data = (fx / venue / fname).read_bytes()
            if sha(data) != meta["sha256"] or len(data) != meta["bytes"]:
                errs.append(f"{venue}/{fname} sha/bytes mismatch")
            if vinfo["files"].get(fname) != {"bytes": len(data), "sha256": sha(data)}:
                errs.append(f"{venue}/{fname} sha/bytes mismatch with top provenance")
            if len(data) > MAX_FILE_BYTES:
                errs.append(f"{venue}/{fname} over {MAX_FILE_BYTES:,} bytes")
            json.loads(data, parse_float=Decimal)
            plain = json.loads(data)
            doc = parse(data)
            if set(doc["captures"]) != {k for k, v in meta["captures"].items() if "failed" not in v}:
                errs.append(f"{venue}/{fname} captures differ from the venue provenance")
            for name, capd in doc["captures"].items():
                n_caps += 1
                cuts_declared = plain["captures"][name].get("cuts")
                lines.append(check_capture(venue, fname, name, capd, cuts_declared, meta["captures"][name], recs, errs))
    return errs, {"files": n_files, "captures": n_caps, "requests": len(recs)}, lines


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    errs, counts, lines = verify(pathlib.Path(args[0]), [pathlib.Path(p) for p in args[1:]])
    for line in lines:
        print(line)
    print(f"files={counts['files']} captures={counts['captures']} requests={counts['requests']} errors={len(errs)}")
    for e in errs:
        print("ERROR", e)
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
