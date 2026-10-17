"""Mutation runner for RC-KR1 (kraken_key_check.py). Copies base/ (or the folder given by --base) to one scratch
folder per mutant, applies one exact text replacement to kraken_key_check.py, runs the offline unittest suite and
records whether the suite caught it. No network; writes only under this folder.

    C:/Python314/python.exe -I -B mutate.py [--base base] [--only M01,M02]
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable

MUTANTS = {
    "M01 key check: try SHORT after any failure, not only a 401": (
        "        if status != 401:\n            break\n", ""),
    "M02 a Cloudflare 403 page counts as a key refusal": (
        "(status in (401, 403) and not web_page(ans))", "(status in (401, 403))"),
    "M03 the 'IP restriction is not enforced' branch is gone": (
        "    elif fixed is False:\n        report.problem(f\"Kraken accepted the key from this line",
        "    elif False:\n        report.problem(f\"Kraken accepted the key from this line"),
    "M04 the legacy single CIDR field is ignored beside the list": (
        "        if isinstance(one, str) and one.strip() and one.strip() not in blocks:",
        "        if False:"),
    "M05 the consumer-fee note fires on the normal 0.05 % taker": (
        "taker > CONSUMER_TAKER_PCT", "taker >= 0.05"),
    "M06 clock offset sign flipped": (
        "(server - (before + after) / 2)", "((before + after) / 2 - server)"),
    "M07 nonce ignores Kraken's clock": (
        "int(self._wall() * 1000) + self.offset_ms)", "int(self._wall() * 1000))"),
    "M08 a second nonce refusal is still counted as 'went through'": (
        "            if not is_nonce_error(ans):\n                self.nonce_resigned += 1",
        "            if True:\n                self.nonce_resigned += 1"),
    "M09 'funded' ignores the wallet's collateral value": (
        "funded = (collateral_value or 0) > 0 or any(", "funded = any("),
    "M10 Read Only general passes": (
        "    if general != \"FULL_ACCESS\":", "    if general not in (\"FULL_ACCESS\", \"READ_ONLY\"):"),
    "M11 a wide range beside the exact /32 is silent": (
        "    elif others or wide:", "    elif others:"),
    "M12 a web page is not recognised": (
        "    if text.startswith(\"<\"):", "    if False:"),
    "M13 PnL note dropped": (
        "    report.note(f\"{PNL_NOTE}.\")", "    pass"),
    "M14 the private key text is not scrubbed": (
        "hide=(key, secret_text.strip(), \"\".join(secret_text.split()))", "hide=(key,)"),
    "M15 open orders alone do not give the flat note": (
        "    if pos or ords:\n        report.note(\"the bot starts", "    if pos:\n        report.note(\"the bot starts"),
    "M16 the key check is signed with the SHORT form first": (
        "(\"FULL\", CHECK_FULL), (\"SHORT\", CHECK_SHORT)):\n        status, ans = client.signed_get",
        "(\"SHORT\", CHECK_SHORT), (\"FULL\", CHECK_FULL)):\n        status, ans = client.signed_get"),
    "M17 the trace's ip= line is misread": (
        "return line[3:].strip() == FIXED_IP", "return line[2:].strip() == FIXED_IP"),
    "M18 Withdrawal READ_ONLY passes": (
        "    elif transfer != \"NO_ACCESS\":", "    elif transfer == \"FULL_ACCESS\":"),
    "M19 errors given only as a list of strings are dropped": (
        "        elif isinstance(row, str) and row and row != err:", "        elif False:"),
    "M20 a 0.0.0.0/0 entry beside the exact /32 is only a note": (
        "        if net.prefixlen == 0:\n", "        if False:\n"),
    "M21 a wide range beside the exact /32 is only a note again": (
        "    if wide:\n        report.problem(", "    if wide and not exact:\n        report.problem("),
    "M22 the nonce re-sign does not wait": (
        "            self._pause(1.0)\n", ""),
    "M23 the GetPassWarning is not turned into a stop": (
        "            warnings.simplefilter(\"error\", getpass.GetPassWarning)\n", ""),
    "M25 the egress trace goes to another host than Kraken": (
        "TRACE_URL = HOST + \"/cdn-cgi/trace\"", "TRACE_URL = \"https://1.1.1.1/cdn-cgi/trace\""),
    "M26 the trace carries the API key header": (
        "        status, body = self._send(TRACE_URL, {\"User-Agent\": USER_AGENT}, 10)",
        "        status, body = self._send(TRACE_URL, {\"User-Agent\": USER_AGENT, \"APIKey\": self._key}, 10)"),
    "M24 the account id is printed in full": (
        "report.say(f\"Account: {mask(check.get('accountUid'))}", "report.say(f\"Account: {check.get('accountUid')}"),
}


def run(base: Path, only: set[str]) -> list[dict]:
    results = []
    for number, (name, (old, new)) in enumerate(MUTANTS.items(), 1):
        tag = name.split()[0]
        if only and tag not in only:
            continue
        source = (base / "kraken_key_check.py").read_text(encoding="utf-8")
        count = source.count(old)
        if count != 1:
            results.append({"mutant": name, "status": f"NOT APPLIED (pattern found {count} times)"})
            continue
        work = HERE / "work" / tag
        if work.exists():
            shutil.rmtree(work)
        shutil.copytree(base, work, ignore=shutil.ignore_patterns("__pycache__"))
        (work / "kraken_key_check.py").write_text(source.replace(old, new), encoding="utf-8", newline="\n")
        proc = subprocess.run([PY, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=work,
                              capture_output=True, text=True, timeout=300)
        tail = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else ""
        failing = [line.split(" (")[0].replace("FAIL: ", "").replace("ERROR: ", "")
                   for line in proc.stderr.splitlines() if line.startswith(("FAIL: ", "ERROR: "))]
        results.append({"mutant": name, "status": "CAUGHT" if proc.returncode else "SURVIVED", "summary": tail,
                        "failing_tests": failing[:4]})
        shutil.rmtree(work)
    return results


def main() -> int:
    args = sys.argv[1:]
    base = HERE / (args[args.index("--base") + 1] if "--base" in args else "base")
    only = set(args[args.index("--only") + 1].split(",")) if "--only" in args else set()
    results = run(base, only)
    for row in results:
        print(f"{row['status']:<9} {row['mutant']}  {row.get('summary', '')}  {row.get('failing_tests', '')}")
    (HERE / f"results-{base.name}.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
