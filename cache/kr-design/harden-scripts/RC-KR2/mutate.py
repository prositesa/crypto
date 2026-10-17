"""Mutation runner for RC-KR2 (Kraken in venues.py and start-venues.sh). Runs INSIDE a Linux container (venues.py
needs fcntl), e.g.:

    docker run --rm --network none --tmpfs /tmp -v <this folder>:/h python:3.14-slim-trixie \
        python -I -B /h/mutate.py --base /h/base --out /h/results-base.json [--only M01,M02] [--jobs 6]

Each mutant: copy --base to /tmp/mut/<id>, apply ONE exact text replacement (it must occur exactly once), run the
whole offline suite (python -I -m unittest discover -s tests -t .) and record whether it was caught. No network.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

V = "venues.py"
S = "start-venues.sh"

MUTANTS = {
    "M01 Kraken stops after the THIRD refusal": (V, "KRAKEN_STOP_AFTER = 2 ", "KRAKEN_STOP_AFTER = 3 "),
    "M02 HTTP 403 is not a strike": (V, "        if status in (403, 429) or any(", "        if status in (429,) or any("),
    "M03 Cloudflare 1015 page is not a strike": (
        V, "(data is None and KRAKEN_1015_RE.search(body[:4096]))", "(data is None and False)"),
    "M04 apiLimitExceeded is not a strike": (V, 'frozenset({"apiLimitExceeded"})', "frozenset()"),
    "M05 the first refusal does not pause Kraken": (
        V, "            api.pacer.ban(api.ban_s)\n            continue\n        if status >= 500:",
        "            api.pacer.ban(0.0)\n            continue\n        if status >= 500:"),
    "M06 a good Kraken answer does not reset the strikes": (
        V, "        api.pacer.good()\n        return data\n    raise ApiError(f\"gave up after {API_TRIES} tries ({problem}): {url}\", \"retries\")\n\n\ndef kraken_candles_of",
        "        return data\n    raise ApiError(f\"gave up after {API_TRIES} tries ({problem}): {url}\", \"retries\")\n\n\ndef kraken_candles_of"),
    "M07 analytics seconds written as if they were ms": (V, "                ts = sec * 1000\n", "                ts = sec\n"),
    "M08 analytics calls without `to`": (
        V, 'params = {"since": since, "interval": interval, "to": to}', 'params = {"since": since, "interval": interval}'),
    "M09 an empty analytics window steps one interval": (
        V, "else since + KRAKEN_PAGE * interval", "else since + interval"),
    "M10 an empty candle page with more_candles ends the walk": (V, "else t + KRAKEN_PAGE * step", "else end"),
    "M11 the delisted cut is the last funding row (no + 1 h)": (V, "            return max(rows) + HOUR\n", "            return max(rows)\n"),
    "M12 the cut probe ignores funding": (V, "        if rows:\n            return max(rows) + HOUR", "        if False:\n            return max(rows) + HOUR"),
    "M13 delisted files are not cut": (V, 'stage, end = "delisted", min(today, cut)', 'stage, end = "delisted", today'),
    "M14 delisted symbols first": (V, 'KRAKEN_STAGES = ("live", "delisted")', 'KRAKEN_STAGES = ("delisted", "live")'),
    "M15 the top set is not sticky": (V, '        entry["top"] = prev.get("top") is True\n', '        entry["top"] = False\n'),
    "M16 top 30 instead of top 40": (V, "KRAKEN_TOP = 40 ", "KRAKEN_TOP = 30 "),
    "M17 funding_1h runs last in a stage": (
        V,
        '    RestDs("kraken", "funding_1h", "funding-1h", "funding_time_ms,funding_rate_abs,funding_rate_rel", True, kraken_funding, "kraken"),\n'
        '    RestDs("kraken", "klines_1m", "1m", KRAKEN_CANDLE_HEADER + ",volume", True, kraken_candles("trade", True), "kraken"),\n',
        '    RestDs("kraken", "klines_1m", "1m", KRAKEN_CANDLE_HEADER + ",volume", True, kraken_candles("trade", True), "kraken"),\n'),
    "M18 no funding cache (a call per file)": (V, "while len(ctx.kraken_funding) > 2:", "while len(ctx.kraken_funding) > 0:"),
    "M19 an invalid symbol for funding is a failure, not NoData": (V, 'if "symbol" in exc.code.lower():', "if False:"),
    "M20 funding numbers re-serialised (0E-18 lost)": (
        V, '{"symbol": symbol}, "rest", exact=True)', '{"symbol": symbol}, "rest", exact=False)'),
    "M21 the crypto allow-list loses Community": (V, '"Meme", "Community", "Gaming"', '"Meme", "Gaming"'),
    "M22 klines for non-crypto PF_ too": (V, '"klines_1m": first if crypto else None,', '"klines_1m": first,'),
    "M23 liqvol_1m from the listing for every crypto PF_": (
        V, '"liqvol_1m": (first if top else max(first, since)) if crypto else None,', '"liqvol_1m": first if crypto else None,'),
    "M24 open interest from the listing (not 2023-03-07)": (
        V, '"oi_5m": max(first, KRAKEN_OI_FROM) if crypto else None,', '"oi_5m": first if crypto else None,'),
    "M25 the expired list is not read": (
        V, 'for label, expired in (("live", False), ("expired", True)):', 'for label, expired in (("live", False),):'),
    "M26 an expired row overrides a live one": (
        V, '            if prev is None or (prev["status"] == "delisted" and not gone):', "            if True:"),
    "M27 Bybit/OKX stop after the second 403 (Pacer default)": (
        V, "stop_after: int = BAN_STRIKES + 1)", "stop_after: int = BAN_STRIKES)"),
    "M28 the start script does not admit kraken": (S, "bybit|okx|kraken)", "bybit|okx)"),
    "M29 Kraken pace 4 requests/s": (V, '"VENUES_KRAKEN_RPS", "2"', '"VENUES_KRAKEN_RPS", "4"'),
    "M30 no index for PF_USDCUSD": (V, 'KRAKEN_INDEX_EXTRA = ("PF_USDTUSD", "PF_USDCUSD")', 'KRAKEN_INDEX_EXTRA = ("PF_USDTUSD",)'),
    "M31 symbol stems up to 40 characters": (V, 'KRAKEN_SYMBOL_RE = re.compile(r"PF_[A-Z0-9]{1,30}USD")', 'KRAKEN_SYMBOL_RE = re.compile(r"PF_[A-Z0-9]{1,40}USD")'),
    "M32 funding planned from the listing (not 2025-10-15)": (
        V, '"funding_1h": max(first, KRAKEN_FUNDING_FROM),', '"funding_1h": first,'),
    "M33 the first-sync day is not kept": (
        V, '    write_atomic(path, dump_json({"liq1m_from": today, "at": utc_now()}))\n', ""),
    "M34 the 5xx answers are strikes too": (V, "        if status in (403, 429) or any(", "        if status in (403, 429) or status >= 500 or any("),
    "M35 a gzip-labelled refusal that does not decompress is not a strike": (V, "@@GZIP@@", "@@GZIP@@"),
    "M36 the candle walk does not follow more_candles": (V, '        if not data["more_candles"]:\n            break', "        break"),
    "M37 the analytics walk does not follow more": (V, '            if not res["more"]:\n                break', "            break"),
    "M38 the Kraken run is dispatched to OKX": (V, '"kraken": kraken_run}', '"kraken": okx_run}'),
}

GZIP_REFUSAL = (
    "        try:\n            if headers.get(\"content-encoding\", \"\").lower() == \"gzip\":\n"
    "                body = gzip.decompress(body)\n        except (OSError, EOFError, zlib.error) as exc:\n"
    "            if status not in (403, 429):\n"
)


def apply(work: Path, target: str, old: str, new: str) -> str:
    path = work / target
    text = path.read_text(encoding="utf-8")
    if old == "@@GZIP@@":  # only meaningful on a tree with the refusal-before-decompress fix
        if GZIP_REFUSAL not in text:
            return "not applicable (no refusal-before-decompress code)"
        text = text.replace("            if status not in (403, 429):\n", "            if True:\n", 1)
        path.write_text(text, encoding="utf-8", newline="\n")
        return ""
    n = text.count(old)
    if n != 1:
        return f"pattern found {n} times"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    return ""


def run(base: Path, name: str, spec) -> dict:
    target, old, new = spec
    work = Path("/tmp/mut") / re.sub(r"[^A-Za-z0-9]+", "_", name)[:60]
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(base, work, ignore=shutil.ignore_patterns("__pycache__"))
    bad = apply(work, target, old, new)
    if bad:
        return {"mutant": name, "status": "invalid", "detail": bad}
    try:
        res = subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                             cwd=work, capture_output=True, text=True, timeout=900)
        out = res.stderr + res.stdout
        failed = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\S+) \(([^)]+)\)", out, re.M)))
        tail = out.strip().splitlines()[-1] if out.strip() else ""
        status = "killed" if res.returncode else "SURVIVED"
    except subprocess.TimeoutExpired:
        failed, tail, status = [], "timeout", "killed (timeout)"
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"mutant": name, "status": status, "summary": tail, "failing": [f"{c}.{t}" for t, c in failed][:8]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--jobs", type=int, default=6)
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    todo = [(n, s) for n, s in MUTANTS.items() if not only or n.split()[0] in only]
    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(lambda item: run(Path(args.base), *item), todo))
    for r in results:
        print(f"{r['status']:<18} {r['mutant']}  {r.get('summary', r.get('detail', ''))}")
    Path(args.out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    print("survivors:", [r["mutant"] for r in results if r["status"] == "SURVIVED"])


if __name__ == "__main__":
    main()
