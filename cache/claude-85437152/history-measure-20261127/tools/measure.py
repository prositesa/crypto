"""Read-only keyless measurement of public trade-history archives (HISTORY-DESIGN.md section 8).

Usage: python -I measure.py OUTDIR PHASE...   (PHASE: bybit okx kraken)

Rules kept by construction:
- GET or HEAD only, https only, to a fixed host allow-list; no cookies, keys or personal data;
  a generic User-Agent.
- At most one request per GAP seconds per host (1.2 s; www.okx.com 2.0 s, the listing API).
- A data file body is never read beyond 64 KiB: Range is sent, and reading stops at 64 KiB even if
  the server ignores Range (the connection is then closed).
- Every request and its full response headers go to OUTDIR/raw/requests.jsonl; raw bodies are kept
  under OUTDIR/raw/; parsed results go to OUTDIR/results-<phase>.json.
"""

from __future__ import annotations

import calendar
import datetime as dt
import http.client
import json
import re
import struct
import sys
import time
import zlib
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

UA = "history-measure/1.0"
ALLOWED = {"public.bybit.com", "www.okx.com", "static.okx.com", "futures.kraken.com"}
GAP = {"www.okx.com": 2.0}
DEFAULT_GAP = 1.2
CHUNK = 65536
API_CAP = 8 * 1024 * 1024


def utc_now() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")


class Http:
    def __init__(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        self.raw = raw
        self.last: dict[str, float] = {}
        self.log = (raw / "requests.jsonl").open("a", encoding="utf-8", newline="\n")
        self.count = Counter[str]()

    def request(
        self, method: str, url: str, rng: str | None = None, cap: int = CHUNK
    ) -> tuple[dict[str, Any], bytes]:
        if method not in ("GET", "HEAD"):
            raise ValueError(method)
        parts = urlsplit(url)
        host = parts.hostname or ""
        if parts.scheme != "https" or host not in ALLOWED:
            raise ValueError(f"host not allowed: {url}")
        wait = self.last.get(host, -1e9) + GAP.get(host, DEFAULT_GAP) - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.last[host] = time.monotonic()
        path = parts.path + ("?" + parts.query if parts.query else "")
        headers = {"User-Agent": UA, "Accept-Encoding": "identity", "Connection": "close"}
        if rng:
            headers["Range"] = rng
        rec: dict[str, Any] = {"utc": utc_now(), "method": method, "url": url, "range": rng}
        body = b""
        conn = http.client.HTTPSConnection(host, timeout=60)
        t0 = time.monotonic()
        try:
            conn.request(method, path, headers=headers)
            resp = conn.getresponse()
            rec["status"] = resp.status
            rec["reason"] = resp.reason
            hdrs: dict[str, str] = {}
            for k, v in resp.getheaders():
                k = k.lower()
                hdrs[k] = f"{hdrs[k]}, {v}" if k in hdrs else v
            rec["headers"] = hdrs
            if method == "GET":
                body = resp.read(cap)
                rec["unread_bytes_left"] = resp.length
        except Exception as exc:  # noqa: BLE001 -- a measurement records every failure
            rec["error"] = repr(exc)
        finally:
            conn.close()
        rec["elapsed_s"] = round(time.monotonic() - t0, 3)
        rec["bytes_read"] = len(body)
        self.count[host] += 1
        self.log.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.log.flush()
        return rec, body


def etag_form(etag: str | None) -> str | None:
    if etag is None:
        return None
    e = etag.strip()
    weak = e.startswith("W/")
    e = e.removeprefix("W/").strip('"')
    if re.fullmatch(r"[0-9a-f]{32}", e):
        form = "md5-32hex"
    elif re.fullmatch(r"[0-9a-f]{32}-\d+", e):
        form = "multipart-32hex-N"
    elif re.fullmatch(r"[0-9A-F]{32}", e):
        form = "md5-32HEX-upper"
    else:
        form = "other"
    return ("weak-" if weak else "") + form


def file_headers(rec: dict[str, Any]) -> dict[str, Any]:
    h = rec.get("headers") or {}
    keep = (
        "content-length",
        "content-range",
        "etag",
        "last-modified",
        "accept-ranges",
        "content-md5",
        "content-type",
        "content-encoding",
        "server",
        "x-cache",
        "cache-control",
    )
    out = {k: h[k] for k in keep if k in h}
    out["status"] = rec.get("status")
    if "error" in rec:
        out["error"] = rec["error"]
    out["etag_form"] = etag_form(h.get("etag"))
    return out


def time_form(v: str) -> str:
    v = v.strip().strip('"')
    if re.fullmatch(r"\d{10}", v):
        return "epoch_s_int"
    m = re.fullmatch(r"\d{10}\.(\d+)", v)
    if m:
        return f"epoch_s_frac{len(m.group(1))}"
    if re.fullmatch(r"\d{13}", v):
        return "epoch_ms"
    if re.fullmatch(r"\d{16}", v):
        return "epoch_us"
    if re.fullmatch(r"\d{19}", v):
        return "epoch_ns"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(\.\d+)?Z?", v):
        return "iso_datetime"
    return "other"


def decode_line(b: bytes) -> tuple[str, str]:
    b = b.rstrip(b"\r")
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return b.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return b.decode("latin-1"), "latin-1"


def csv_prefix(data: bytes, n: int = 3) -> dict[str, Any]:
    """The first n complete lines of a decompressed CSV prefix, decoded, with column analysis."""
    parts = data.split(b"\n")
    complete = parts[:-1]
    lines = []
    for raw_line in complete[:n]:
        text, enc = decode_line(raw_line)
        lines.append(
            {
                "text": text,
                "encoding": enc,
                "ascii": raw_line.isascii(),
                "hex_if_non_ascii": None if raw_line.isascii() else raw_line.hex(),
                "ncol": len(text.split(",")),
            }
        )
    out: dict[str, Any] = {"complete_lines_in_prefix": len(complete), "lines": lines}
    if len(lines) >= 2:
        header = lines[0]["text"].split(",")
        first = lines[1]["text"].split(",")
        out["header_cols"] = header
        out["ncol_header"] = len(header)
        out["ncol_data"] = [ln["ncol"] for ln in lines[1:]]
        out["data_col_forms"] = [time_form(x) for x in first]
        out["header_is_numeric_row"] = all(time_form(x) != "other" or _num(x) for x in header)
    return out


def _num(x: str) -> bool:
    try:
        float(x)
    except ValueError:
        return False
    return True


def gzip_header(b: bytes) -> dict[str, Any] | None:
    if b[:2] != b"\x1f\x8b" or len(b) < 10:
        return None
    method, flags = b[2], b[3]
    mtime = struct.unpack("<I", b[4:8])[0]
    pos = 10
    if flags & 4:
        xlen = struct.unpack("<H", b[pos : pos + 2])[0]
        pos += 2 + xlen
    name = None
    if flags & 8:
        end = b.index(b"\0", pos)
        name = b[pos:end].decode("latin-1")
    return {
        "method": method,
        "flags": flags,
        "mtime": mtime,
        "mtime_utc": dt.datetime.fromtimestamp(mtime, dt.UTC).isoformat() if mtime else None,
        "fname": name,
    }


def content_range_total(rec: dict[str, Any]) -> int | None:
    cr = (rec.get("headers") or {}).get("content-range", "")
    m = re.fullmatch(r"bytes \d+-\d+/(\d+)", cr.strip())
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- Bybit


BYBIT = "https://public.bybit.com/trading"


def bybit_file(http: Http, sym: str, day: str, head: bool = True) -> dict[str, Any]:
    url = f"{BYBIT}/{sym}/{sym}{day}.csv.gz"
    res: dict[str, Any] = {"symbol": sym, "day": day, "url": url}
    if head:
        rec_h, _ = http.request("HEAD", url)
        res["head"] = file_headers(rec_h)
        if rec_h.get("status") != 200:
            return res
    rec_g, body = http.request("GET", url, rng=f"bytes=0-{CHUNK - 1}")
    res["range_get"] = file_headers(rec_g)
    res["range_get"]["bytes_read"] = len(body)
    res["range_get"]["unread_bytes_left"] = rec_g.get("unread_bytes_left")
    if rec_g.get("status") not in (200, 206) or not body:
        return res
    p = http.raw / "bybit" / sym / f"{sym}{day}.csv.gz.range0-{CHUNK - 1}.bin"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(body)
    res["raw_file"] = str(p)
    res["gzip_header"] = gzip_header(body)
    try:
        data = zlib.decompressobj(31).decompress(body)
    except zlib.error as exc:
        res["gunzip_error"] = repr(exc)
        return res
    res["decompressed_prefix_bytes"] = len(data)
    res["csv"] = csv_prefix(data)
    return res


def header_key(r: dict[str, Any]) -> str | None:
    lines = (r.get("csv") or {}).get("lines") or []
    return lines[0]["text"] if lines else None


def phase_bybit(http: Http, out: Path) -> None:
    results: dict[str, Any] = {"started_utc": utc_now(), "census": [], "bisect": [], "largest": []}
    plan: list[tuple[str, str]] = []
    for d in (
        "2020-03-25",
        "2020-12-15",
        "2021-06-15",
        "2022-06-15",
        "2023-06-15",
        "2024-06-15",
        "2025-06-15",
        "2026-06-15",
        "2026-11-26",
    ):
        plan.append(("BTCUSDT", d))
    for d in ("2023-06-15", "2024-06-15", "2025-06-15", "2026-11-26"):
        plan.append(("BTCPERP", d))
    for d in (
        "2020-12-15",
        "2021-06-15",
        "2022-06-15",
        "2023-06-15",
        "2024-06-15",
        "2025-06-15",
        "2026-11-26",
    ):
        plan.append(("XTZUSDT", d))
    for sym, d in plan:
        r = bybit_file(http, sym, d)
        results["census"].append(r)
        print("bybit", sym, d, (r.get("head") or {}).get("status"), header_key(r), flush=True)
    # bisect every adjacent BTCUSDT header change, at most 24 range GETs (no HEAD)
    btc = [r for r in results["census"] if r["symbol"] == "BTCUSDT" and header_key(r)]
    budget = 24
    for a, b in zip(btc, btc[1:], strict=False):
        if header_key(a) == header_key(b):
            continue
        lo = dt.date.fromisoformat(a["day"])
        hi = dt.date.fromisoformat(b["day"])
        ka, kb = header_key(a), header_key(b)
        steps = []
        while (hi - lo).days > 1 and budget > 0:
            mid = lo + (hi - lo) // 2
            r = bybit_file(http, "BTCUSDT", mid.isoformat(), head=False)
            budget -= 1
            k = header_key(r)
            steps.append({"day": mid.isoformat(), "header": k, "status": r["range_get"]["status"]})
            print("bisect", mid, k, flush=True)
            if k == ka:
                lo = mid
            elif k == kb:
                hi = mid
            else:
                break
        results["bisect"].append(
            {
                "from_header": ka,
                "to_header": kb,
                "last_day_old_form": lo.isoformat(),
                "first_day_new_form": hi.isoformat(),
                "resolved_to_one_day": (hi - lo).days == 1,
                "steps": steps,
            }
        )
    # largest-file candidates: HEAD only
    for sym in ("BTCUSDT", "ETHUSDT"):
        for d in ("2021-05-19", "2022-11-09", "2024-08-05", "2025-10-10", "2026-02-05"):
            url = f"{BYBIT}/{sym}/{sym}{d}.csv.gz"
            rec, _ = http.request("HEAD", url)
            results["largest"].append({"symbol": sym, "day": d, "url": url} | file_headers(rec))
            print("largest", sym, d, (rec.get("headers") or {}).get("content-length"), flush=True)
    results["finished_utc"] = utc_now()
    results["requests_by_host"] = dict(http.count)
    write_json(out / "results-bybit.json", results)


def bybit_traits(r: dict[str, Any]) -> dict[str, Any] | None:
    lines = (r.get("csv") or {}).get("lines") or []
    if len(lines) < 3:
        return None
    t1 = lines[1]["text"].split(",")[0]
    t2 = lines[2]["text"].split(",")[0]
    tod = float(t1) % 86400
    return {
        "first_ts": t1,
        "second_ts": t2,
        "first_ts_time_of_day_s": round(tod, 4),
        "order": "ascending" if tod < 43200 else "descending",
        "fraction": "." in t1,
    }


def phase_bybit2(http: Http, out: Path) -> None:
    """Bisect, on BTCUSDT range GETs only, the row-order change and the integer-seconds period seen
    in the census (descending rows and fractional seconds up to 2021-06-15, ascending integer
    seconds on 2022-06-15, ascending fractional seconds again on 2023-06-15)."""
    results: dict[str, Any] = {"started_utc": utc_now(), "bisections": []}
    cache: dict[str, dict[str, Any] | None] = {}

    def traits(day: dt.date) -> dict[str, Any] | None:
        k = day.isoformat()
        if k not in cache:
            r = bybit_file(http, "BTCUSDT", k, head=False)
            cache[k] = bybit_traits(r)
            print("bybit2", k, cache[k], flush=True)
        return cache[k]

    jobs = [
        ("order", "2021-06-15", "2022-06-15"),
        ("fraction", "2021-06-15", "2022-06-15"),
        ("fraction", "2022-06-15", "2023-06-15"),
    ]
    for trait, a, b in jobs:
        lo, hi = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
        ta, tb = traits(lo), traits(hi)
        if ta is None or tb is None or ta[trait] == tb[trait]:
            results["bisections"].append({"trait": trait, "from": a, "to": b, "error": "no change"})
            continue
        steps = 0
        while (hi - lo).days > 1 and steps < 10:
            mid = lo + (hi - lo) // 2
            tm = traits(mid)
            steps += 1
            if tm is None:
                break
            if tm[trait] == ta[trait]:
                lo = mid
            else:
                hi = mid
        results["bisections"].append(
            {
                "trait": trait,
                "old_value": ta[trait],
                "new_value": tb[trait],
                "last_day_old": lo.isoformat(),
                "first_day_new": hi.isoformat(),
                "resolved_to_one_day": (hi - lo).days == 1,
                "probes": steps,
            }
        )
    results["samples"] = cache
    results["finished_utc"] = utc_now()
    results["requests_by_host"] = dict(http.count)
    write_json(out / "results-bybit2.json", results)


# ---------------------------------------------------------------- OKX


OKX_LIST = "https://www.okx.com/api/v5/public/market-data-history"
OKX_FAMILIES = "BTC-USDT,ETH-USDT,BTC-USDC,ETH-USDC,SOL-USDT"
OKX_MONTHS = ("2021-10", "2022-10", "2023-10", "2024-10", "2025-10", "2026-10")
OKX_NAME_RE = re.compile(r"([A-Z0-9]{1,30}-USD[TC])-SWAP-trades-(\d{4}-\d{2})\.zip")
OKX_URL_RE = re.compile(
    r"https://static\.okx\.com/cdn/okex/traderecords/trades/monthly/(\d{6})/"
    r"([A-Za-z0-9._-]+)(?:\?v=\d{1,6})?"
)


def utc8_ms(day: dt.date) -> int:
    return calendar.timegm(day.timetuple()) * 1000 - 8 * 3_600_000


def zip_tail(tail: bytes, total: int) -> dict[str, Any]:
    out: dict[str, Any] = {"tail_bytes": len(tail), "total": total}
    i = tail.rfind(b"PK\x05\x06")
    if i < 0:
        out["error"] = "no EOCD in tail"
        return out
    (_, disk, cddisk, n_disk, n_total, cd_size, cd_off, clen) = struct.unpack(
        "<IHHHHIIH", tail[i : i + 22]
    )
    out["eocd"] = {
        "offset_in_file": total - len(tail) + i,
        "entries_total": n_total,
        "cd_size": cd_size,
        "cd_offset": cd_off,
        "comment_len": clen,
    }
    zip64 = n_total == 0xFFFF or cd_size == 0xFFFFFFFF or cd_off == 0xFFFFFFFF
    out["zip64"] = False
    j = tail.rfind(b"PK\x06\x07", 0, i)
    if j >= 0:
        _, _, z64_off, _ = struct.unpack("<IIQI", tail[j : j + 20])
        k = z64_off - (total - len(tail))
        if 0 <= k and tail[k : k + 4] == b"PK\x06\x06":
            (_, _, _, _, _, _, n_disk64, n_total64, cd_size64, cd_off64) = struct.unpack(
                "<IQHHIIQQQQ", tail[k : k + 56]
            )
            out["zip64"] = True
            out["zip64_eocd"] = {
                "entries_total": n_total64,
                "cd_size": cd_size64,
                "cd_offset": cd_off64,
            }
            n_total, cd_size, cd_off = n_total64, cd_size64, cd_off64
    elif zip64:
        out["error"] = "zip64 markers but no locator in tail"
        return out
    start = cd_off - (total - len(tail))
    if start < 0:
        out["error"] = "central directory starts before the tail"
        return out
    members = []
    pos = start
    for _ in range(min(n_total, 50)):
        if tail[pos : pos + 4] != b"PK\x01\x02":
            break
        f = struct.unpack("<IHHHHHHIIIHHHHHII", tail[pos : pos + 46])
        flags, method, crc, csize, usize, nlen, elen, clen2, lho = (
            f[3],
            f[4],
            f[7],
            f[8],
            f[9],
            f[10],
            f[11],
            f[12],
            f[16],
        )
        name_b = tail[pos + 46 : pos + 46 + nlen]
        extra = tail[pos + 46 + nlen : pos + 46 + nlen + elen]
        # ZIP64 extended information extra field (0x0001)
        q = 0
        while q + 4 <= len(extra):
            hid, hlen = struct.unpack("<HH", extra[q : q + 4])
            if hid == 1:
                vals = extra[q + 4 : q + 4 + hlen]
                vi = 0
                if usize == 0xFFFFFFFF:
                    usize = struct.unpack("<Q", vals[vi : vi + 8])[0]
                    vi += 8
                if csize == 0xFFFFFFFF:
                    csize = struct.unpack("<Q", vals[vi : vi + 8])[0]
                    vi += 8
                if lho == 0xFFFFFFFF:
                    lho = struct.unpack("<Q", vals[vi : vi + 8])[0]
            q += 4 + hlen
        name, enc = decode_line(name_b)
        members.append(
            {
                "name": name,
                "name_encoding": enc,
                "flags": flags,
                "method": method,
                "crc32": f"{crc:08x}",
                "compressed": csize,
                "uncompressed": usize,
                "local_header_offset": lho,
            }
        )
        pos += 46 + nlen + elen + clen2
    out["members"] = members
    return out


def zip_head(head: bytes) -> dict[str, Any]:
    out: dict[str, Any] = {"head_bytes": len(head)}
    if head[:4] != b"PK\x03\x04":
        out["error"] = f"no local file header, starts {head[:8].hex()}"
        return out
    f = struct.unpack("<IHHHHHIIIHH", head[:30])
    flags, method, crc, csize, usize, nlen, elen = f[2], f[3], f[6], f[7], f[8], f[9], f[10]
    name, enc = decode_line(head[30 : 30 + nlen])
    out["local_header"] = {
        "name": name,
        "name_encoding": enc,
        "flags": flags,
        "data_descriptor_flag": bool(flags & 8),
        "method": method,
        "crc32": f"{crc:08x}",
        "compressed": csize,
        "uncompressed": usize,
        "extra_len": elen,
    }
    data = head[30 + nlen + elen :]
    if method == 8:
        try:
            text = zlib.decompressobj(-15).decompress(data)
        except zlib.error as exc:
            out["inflate_error"] = repr(exc)
            return out
    elif method == 0:
        text = data
    else:
        out["error"] = f"unsupported method {method}"
        return out
    out["decompressed_prefix_bytes"] = len(text)
    out["csv"] = csv_prefix(text)
    return out


def phase_okx(http: Http, out: Path) -> None:
    results: dict[str, Any] = {"started_utc": utc_now(), "listings": [], "files": []}
    rows: list[dict[str, Any]] = []
    for month in OKX_MONTHS:
        begin = utc8_ms(dt.date(int(month[:4]), int(month[5:7]), 1))
        params = {
            "module": "1",
            "instType": "SWAP",
            "instFamilyList": OKX_FAMILIES,
            "dateAggrType": "monthly",
            "begin": begin,
            "end": begin,
        }
        url = f"{OKX_LIST}?{urlencode(params)}"
        rec, body = http.request("GET", url, cap=API_CAP)
        p = http.raw / "okx" / f"listing-module1-monthly-{month}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
        entry: dict[str, Any] = {
            "month": month,
            "url": url,
            "status": rec.get("status"),
            "raw_file": str(p),
            "bytes": len(body),
        }
        try:
            data = json.loads(body)
        except ValueError as exc:
            entry["json_error"] = repr(exc)
            results["listings"].append(entry)
            continue
        entry["code"] = data.get("code")
        entry["msg"] = data.get("msg")
        entry["top_keys"] = sorted(data)
        found = []
        for block in data.get("data") or []:
            bmeta = {k: v for k, v in block.items() if k != "details"}
            for detail in block.get("details") or []:
                dmeta = {k: v for k, v in detail.items() if k != "groupDetails"}
                for g in detail.get("groupDetails") or []:
                    row = {"month_listed": month, "block": bmeta, "detail": dmeta} | g
                    name = g.get("filename") or ""
                    m = OKX_NAME_RE.fullmatch(name)
                    u = OKX_URL_RE.fullmatch(g.get("url") or "")
                    row["name_re_match"] = bool(m)
                    row["url_re_match"] = bool(u) and u.group(2) == name
                    found.append(row)
        entry["files"] = len(found)
        results["listings"].append(entry)
        rows += found
        print("okx listing", month, rec.get("status"), entry.get("code"), len(found), flush=True)
    results["rows"] = rows

    def pick(fam: str, month: str) -> dict[str, Any] | None:
        for r in rows:
            if r.get("filename") == f"{fam}-SWAP-trades-{month}.zip":
                return r
        return None

    targets = [
        ("BTC-USDT", "2021-10", True),
        ("BTC-USDT", "2022-10", False),
        ("BTC-USDT", "2023-10", False),
        ("BTC-USDT", "2024-10", False),
        ("BTC-USDC", "2024-10", True),
        ("BTC-USDT", "2025-10", False),
        ("BTC-USDT", "2026-10", True),
    ]
    for fam, month, full in targets:
        r = pick(fam, month)
        if r is None:
            results["files"].append({"family": fam, "month": month, "error": "not listed"})
            continue
        url = r["url"]
        if not (urlsplit(url).hostname == "static.okx.com" and url.startswith("https://")):
            results["files"].append({"family": fam, "month": month, "error": f"bad url {url}"})
            continue
        fres: dict[str, Any] = {
            "family": fam,
            "month": month,
            "url": url,
            "listed_sizeMB": r.get("sizeMB"),
            "full": full,
        }
        rec_h, _ = http.request("HEAD", url)
        fres["head"] = file_headers(rec_h)
        total = None
        try:
            total = int((rec_h.get("headers") or {}).get("content-length"))
        except (TypeError, ValueError):
            pass
        if total is not None and r.get("sizeMB") not in (None, ""):
            fres["listed_sizeMB_x_2pow20"] = round(float(r["sizeMB"]) * 2**20)
            fres["content_length_MiB"] = round(total / 2**20, 2)
        rec_a, head = http.request("GET", url, rng=f"bytes=0-{CHUNK - 1}")
        fres["range_head"] = file_headers(rec_a) | {
            "bytes_read": len(head),
            "unread_bytes_left": rec_a.get("unread_bytes_left"),
        }
        name = r.get("filename") or "file.zip"
        base = http.raw / "okx" / name
        if head:
            base.with_name(name + f".range0-{CHUNK - 1}.bin").write_bytes(head)
            fres["zip_head"] = zip_head(head)
        if full:
            rec_b, tail = http.request("GET", url, rng=f"bytes=-{CHUNK}")
            fres["range_tail"] = file_headers(rec_b) | {
                "bytes_read": len(tail),
                "unread_bytes_left": rec_b.get("unread_bytes_left"),
            }
            if tail and rec_b.get("status") == 206:
                base.with_name(name + f".range-tail{CHUNK}.bin").write_bytes(tail)
                tot = content_range_total(rec_b) or total
                if tot:
                    fres["zip_tail"] = zip_tail(tail, tot)
        results["files"].append(fres)
        print(
            "okx file",
            name,
            fres["head"].get("status"),
            fres["head"].get("content-length"),
            ((fres.get("zip_head") or {}).get("csv") or {}).get("header_cols"),
            flush=True,
        )
    # largest listed file, HEAD only when not measured above
    sized = [r for r in rows if r.get("sizeMB") not in (None, "")]
    if sized:
        big = max(sized, key=lambda r: float(r["sizeMB"]))
        done = {f.get("url") for f in results["files"]}
        entry = {"filename": big.get("filename"), "url": big.get("url"), "sizeMB": big["sizeMB"]}
        if big.get("url") not in done and urlsplit(big["url"]).hostname == "static.okx.com":
            rec, _ = http.request("HEAD", big["url"])
            entry |= file_headers(rec)
        results["largest_listed"] = entry
    results["finished_utc"] = utc_now()
    results["requests_by_host"] = dict(http.count)
    write_json(out / "results-okx.json", results)


def okx_traits(zh: dict[str, Any], raw_head: bytes) -> dict[str, Any] | None:
    lh = zh.get("local_header") or {}
    if not lh:
        return None
    off = 30 + len(lh["name"].encode()) + lh["extra_len"]
    try:
        text = zlib.decompressobj(-15).decompress(raw_head[off:])
    except zlib.error:
        return None
    lines = text.split(b"\n")
    rows = [ln.rstrip(b"\r").decode().split(",") for ln in lines[1:-1]]
    ids = Counter(r[1] for r in rows)
    return {
        "header": lines[0].rstrip(b"\r").decode(),
        "ncol": len(rows[0]) if rows else None,
        "side_values": sorted({r[2] for r in rows}),
        "side_upper": any(r[2].isupper() for r in rows),
        "rows_in_prefix": len(rows),
        "distinct_trade_ids": len(ids),
        "max_rows_per_trade_id": max(ids.values()) if ids else None,
        "first_created_time": rows[0][5] if rows else None,
        "crlf": lines[0].endswith(b"\r"),
    }


def phase_okx2(http: Http, out: Path) -> None:
    """Windowed monthly listings of BTC-USDT and ETH-USDT 2021-11..2026-09 (sizes of every month),
    then range-head bisections of the CSV layout changes seen in phase okx, and the tail of one
    ZIP64 file (BTC-USDT 2025-10)."""
    results: dict[str, Any] = {"started_utc": utc_now(), "listings": [], "bisections": []}
    windows = [
        ("2021-11", "2022-08"),
        ("2022-09", "2023-06"),
        ("2023-07", "2024-04"),
        ("2024-05", "2025-02"),
        ("2025-03", "2025-12"),
        ("2026-01", "2026-09"),
    ]
    rows: list[dict[str, Any]] = []
    for a, b in windows:
        params = {
            "module": "1",
            "instType": "SWAP",
            "instFamilyList": "BTC-USDT,ETH-USDT",
            "dateAggrType": "monthly",
            "begin": utc8_ms(dt.date(int(a[:4]), int(a[5:7]), 1)),
            "end": utc8_ms(dt.date(int(b[:4]), int(b[5:7]), 1)),
        }
        url = f"{OKX_LIST}?{urlencode(params)}"
        rec, body = http.request("GET", url, cap=API_CAP)
        p = http.raw / "okx" / f"listing-module1-monthly-BTC-ETH-USDT-{a}..{b}.json"
        p.write_bytes(body)
        entry: dict[str, Any] = {"window": [a, b], "url": url, "status": rec.get("status")}
        try:
            data = json.loads(body)
        except ValueError as exc:
            entry["json_error"] = repr(exc)
            results["listings"].append(entry)
            continue
        entry["code"], entry["msg"] = data.get("code"), data.get("msg")
        n = 0
        for block in data.get("data") or []:
            for detail in block.get("details") or []:
                for g in detail.get("groupDetails") or []:
                    rows.append({"window": [a, b]} | g)
                    n += 1
        entry["files"] = n
        results["listings"].append(entry)
        print("okx2 listing", a, b, rec.get("status"), entry["code"], n, flush=True)
    results["rows"] = rows
    by_name = {r.get("filename"): r for r in rows}
    prev = json.loads((out / "results-okx.json").read_text(encoding="utf-8"))
    for r in prev["rows"]:
        by_name.setdefault(r.get("filename"), r)
    cache: dict[str, dict[str, Any] | None] = {}

    def traits(month: str) -> dict[str, Any] | None:
        if month in cache:
            return cache[month]
        r = by_name.get(f"BTC-USDT-SWAP-trades-{month}.zip")
        if r is None or urlsplit(r["url"]).hostname != "static.okx.com":
            cache[month] = None
            return None
        name = r["filename"]
        saved = http.raw / "okx" / f"{name}.range0-{CHUNK - 1}.bin"
        if saved.exists():  # fetched by phase okx: reuse, no second request
            rec, head = {"status": 206, "reused": str(saved)}, saved.read_bytes()
        else:
            rec, head = http.request("GET", r["url"], rng=f"bytes=0-{CHUNK - 1}")
            saved.write_bytes(head)
        zh = zip_head(head) if rec.get("status") == 206 else {}
        cache[month] = okx_traits(zh, head)
        if cache[month] is not None:
            cache[month] |= {"status": rec.get("status"), "zip_local_header": zh["local_header"]}
        print("okx2", month, cache[month] and {k: cache[month][k] for k in ("ncol", "side_upper", "max_rows_per_trade_id")}, flush=True)
        return cache[month]

    def months(a: str, b: str) -> list[str]:
        out_m, y, m = [], int(a[:4]), int(a[5:7])
        while f"{y:04d}-{m:02d}" <= b:
            out_m.append(f"{y:04d}-{m:02d}")
            m += 1
            if m == 13:
                y, m = y + 1, 1
        return out_m

    jobs = [
        ("ncol", "2023-10", "2024-10"),
        ("side_upper", "2021-10", "2022-10"),
        ("max_rows_per_trade_id", "2021-10", "2022-10"),
    ]
    for trait, a, b in jobs:
        ms = months(a, b)
        lo, hi = 0, len(ms) - 1
        ta, tb = traits(ms[lo]), traits(ms[hi])
        if ta is None or tb is None or ta[trait] == tb[trait]:
            results["bisections"].append({"trait": trait, "from": a, "to": b, "error": "no change"})
            continue
        while hi - lo > 1:
            mid = (lo + hi) // 2
            tm = traits(ms[mid])
            if tm is None:
                break
            if tm[trait] == ta[trait]:
                lo = mid
            else:
                hi = mid
        results["bisections"].append(
            {
                "trait": trait,
                "old_value": ta[trait],
                "new_value": tb[trait],
                "last_month_old": ms[lo],
                "first_month_new": ms[hi],
                "resolved": hi - lo == 1,
            }
        )
    results["samples"] = cache
    # tail of a ZIP64 member (uncompressed > 4 GiB per its local header)
    big = by_name.get("BTC-USDT-SWAP-trades-2025-10.zip")
    if big is not None and urlsplit(big["url"]).hostname == "static.okx.com":
        rec, tail = http.request("GET", big["url"], rng=f"bytes=-{CHUNK}")
        (http.raw / "okx" / "BTC-USDT-SWAP-trades-2025-10.zip.range-tail65536.bin").write_bytes(tail)
        tot = content_range_total(rec)
        results["zip64_tail_BTC-USDT-2025-10"] = file_headers(rec) | (
            {"zip_tail": zip_tail(tail, tot)} if tot and rec.get("status") == 206 else {}
        )
    results["finished_utc"] = utc_now()
    results["requests_by_host"] = dict(http.count)
    write_json(out / "results-okx2.json", results)


def phase_okxbig(http: Http, out: Path) -> None:
    """HEAD of the largest file over all listings of phases okx and okx2."""
    rows = json.loads((out / "results-okx.json").read_text(encoding="utf-8"))["rows"]
    rows += json.loads((out / "results-okx2.json").read_text(encoding="utf-8"))["rows"]
    big = max(rows, key=lambda r: float(r["sizeMB"]))
    res: dict[str, Any] = {"filename": big["filename"], "url": big["url"], "sizeMB": big["sizeMB"]}
    if urlsplit(big["url"]).hostname == "static.okx.com":
        rec, _ = http.request("HEAD", big["url"])
        res |= file_headers(rec)
        res["listed_sizeMB_x_2pow20"] = round(float(big["sizeMB"]) * 2**20)
    write_json(out / "results-okxbig.json", res)
    print("okxbig", res.get("filename"), res.get("status"), res.get("content-length"))


# ---------------------------------------------------------------- Kraken


KRAKEN = "https://futures.kraken.com/api/history/v3/market"


def key_paths(obj: Any, prefix: str, acc: Counter[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_paths(v, f"{prefix}.{k}" if prefix else k, acc)
    elif isinstance(obj, list):
        acc[f"{prefix}[]"] += 1
        for v in obj:
            key_paths(v, f"{prefix}[]", acc)
    else:
        acc[f"{prefix}:{type(obj).__name__}"] += 1


def find_values(obj: Any, name: str, acc: Counter[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == name and not isinstance(v, (dict, list)):
                acc[str(v)] += 1
            find_values(v, name, acc)
    elif isinstance(obj, list):
        for v in obj:
            find_values(v, name, acc)


def kraken_call(http: Http, label: str, url: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    rec, body = http.request("GET", url, cap=API_CAP)
    p = http.raw / "kraken" / f"{label}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(body)
    res: dict[str, Any] = {
        "label": label,
        "url": url,
        "status": rec.get("status"),
        "headers": rec.get("headers"),
        "bytes": len(body),
        "unread_bytes_left": rec.get("unread_bytes_left"),
        "raw_file": str(p),
    }
    try:
        data = json.loads(body)
    except ValueError as exc:
        res["json_error"] = repr(exc)
        return res, None
    res["top_keys"] = sorted(data) if isinstance(data, dict) else type(data).__name__
    els = data.get("elements") if isinstance(data, dict) else None
    if isinstance(data, dict):
        res["top_scalars"] = {
            k: (v if not isinstance(v, str) or len(v) < 80 else v[:40] + "...(len %d)" % len(v))
            for k, v in data.items()
            if not isinstance(v, (dict, list))
        }
    if isinstance(els, list):
        res["n_elements"] = len(els)
        acc: Counter[str] = Counter()
        for e in els:
            key_paths(e, "", acc)
        res["element_key_paths"] = dict(sorted(acc.items()))
        res["event_kinds"] = dict(
            Counter(next(iter(e["event"])) for e in els if isinstance(e.get("event"), dict))
        )
        for fld in ("executionType", "type", "orderType", "direction", "limitFilled"):
            c: Counter[str] = Counter()
            find_values(els, fld, c)
            if c:
                res[f"values_{fld}"] = dict(c.most_common(20))
        ts = [e.get("timestamp") for e in els]
        res["first_timestamp"] = ts[0] if ts else None
        res["last_timestamp"] = ts[-1] if ts else None
        res["timestamps_non_decreasing"] = all(a <= b for a, b in zip(ts, ts[1:], strict=False))
        uids = []
        for e in els:
            ex = ((e.get("event") or {}).get("Execution") or {}).get("execution") or {}
            uids.append(ex.get("uid"))
        res["execution_uids_unique"] = len(set(uids)) == len(uids)
        res["first_element"] = els[0] if els else None
        res["_uids"] = uids
    return res, data


def phase_kraken(http: Http, out: Path) -> None:
    results: dict[str, Any] = {"started_utc": utc_now(), "calls": []}
    sym = "PF_XBTUSD"
    s = calendar.timegm((2026, 11, 25, 0, 0, 0)) * 1000
    b = s + 3_600_000
    u1 = f"{KRAKEN}/{sym}/executions?since={s}&before={b}&sort=asc&count=1000"
    r1, d1 = kraken_call(http, "call1-window", u1)
    tok_body = d1.get("continuationToken") if isinstance(d1, dict) else None
    tok_hdr = (r1.get("headers") or {}).get("next-continuation-token")
    r1["continuation_token_in_body"] = tok_body is not None
    r1["continuation_token_in_header"] = tok_hdr is not None
    r1["body_and_header_token_equal"] = tok_body == tok_hdr if tok_body and tok_hdr else None
    results["calls"].append(r1)
    print("kraken 1", r1.get("status"), r1.get("n_elements"), bool(tok_body), bool(tok_hdr))
    tok = tok_body or tok_hdr
    if tok:
        u2 = u1 + "&continuation_token=" + quote(tok, safe="")
        r2, _ = kraken_call(http, "call2-continuation_token", u2)
        u1s, u2s = set(r1.get("_uids") or []), set(r2.get("_uids") or [])
        r2["uid_overlap_with_call1"] = len(u1s & u2s)
        r2["starts_at_or_after_call1_last"] = (
            r2.get("first_timestamp") is not None
            and r1.get("last_timestamp") is not None
            and r2["first_timestamp"] >= r1["last_timestamp"]
        )
        results["calls"].append(r2)
        print("kraken 2", r2.get("status"), r2.get("n_elements"), r2["uid_overlap_with_call1"])
    u3 = f"{KRAKEN}/{sym}/executions?since=1514764800000&sort=asc&count=1000"
    r3, _ = kraken_call(http, "call3-depth-since-2018", u3)
    results["calls"].append(r3)
    print("kraken 3", r3.get("status"), r3.get("n_elements"), r3.get("first_timestamp"))
    for r in results["calls"]:
        r.pop("_uids", None)
        for k in ("first_timestamp", "last_timestamp"):
            if isinstance(r.get(k), int):
                r[k + "_utc"] = dt.datetime.fromtimestamp(r[k] / 1000, dt.UTC).isoformat()
    results["window_ms"] = {"since": s, "before": b}
    results["finished_utc"] = utc_now()
    results["requests_by_host"] = dict(http.count)
    write_json(out / "results-kraken.json", results)


def main() -> None:
    out = Path(sys.argv[1]).resolve()
    http = Http(out / "raw")
    phases = {
        "bybit": phase_bybit,
        "bybit2": phase_bybit2,
        "okx": phase_okx,
        "okx2": phase_okx2,
        "okxbig": phase_okxbig,
        "kraken": phase_kraken,
    }
    for name in sys.argv[2:]:
        phases[name](http, out)


if __name__ == "__main__":
    main()
