"""Mutation runner for the rebuilt RC-KR1 (kraken_key_check.py, PLAN.md 6.4 "RC-KR1 changes 1-10"). Copies rev/ (or the
folder given by --base) to one scratch folder per mutant under mut/, applies one exact text replacement to
kraken_key_check.py, runs the offline unittest suite and records whether the suite caught it. No network; writes only
under this folder. Tags: A change 1, B change 2, C change 3, D change 4, E change 5, F change 6, G change 7, H change 8,
I change 9, J change 10, K built behaviour kept from the round-1 list (mutate.py).

    C:/Python314/python.exe -I -B mutate2.py [--base rev] [--only A01,C02]
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable

MUTANTS = {
    # change 1: the PnL lines
    "A01 PNL_NOTE loses the per-market sentence": (
        '"Kraken sets the PnL currency per market; the program sets USD on each market it trades, before its first"',
        '"the program sets USD on each market it trades, before its first"'),
    "A02 a non-USD PnL currency becomes a problem": (
        '    report.note(f"{PNL_NOTE}.")', '    report.problem(f"{PNL_NOTE}.", "set USD")'),
    "A03 any account-wide currency is reported as USD": (
        '"USD" if wide == "USD" else "not USD"', '"USD" if wide else "not USD"'),
    # change 2: the header
    "B01 the old nonce note is back in the header": (
        '    "Run it alone in its own window: it asks for your private key.",\n',
        '    "Run it alone in its own window: it asks for your private key.",\n'
        '    "Note: run this before connecting the key in the portal; afterwards it may report one nonce refusal,'
        ' which is harmless.",\n'),
    "B02 'run alone in its own window' is dropped": (
        '    "Run it alone in its own window: it asks for your private key.",\n', ''),
    # change 3: the check key and the IP binding
    "C01 a READ_ONLY key fails again": (
        'GENERAL_OK = ("FULL_ACCESS", "READ_ONLY")', 'GENERAL_OK = ("FULL_ACCESS",)'),
    "C02 a NO_ACCESS key passes": (
        'GENERAL_OK = ("FULL_ACCESS", "READ_ONLY")', 'GENERAL_OK = ("FULL_ACCESS", "READ_ONLY", "NO_ACCESS")'),
    "C03 the check-key note is dropped": (
        '        report.note(f"{CHECK_KEY_NOTE}.")', '        pass'),
    "C04 the READY line says 'Keep the key'": (
        '"READY. The account and the IP binding fit the bot. Delete this key in Kraken now. Make the trading key"',
        '"READY. The account and the IP binding fit the bot. Keep the key. Make the trading key"'),
    "C05 extra ranges are only a note again": (
        '    elif verdict == "other ranges":\n        report.problem(what, REMOVE_FIX)',
        '    elif verdict == "other ranges":\n        report.note(what)'),
    "C06 the fixed /32 beside other ranges counts as exact": (
        '    if nets == {fixed} and not bad:', '    if fixed in nets and not bad:'),
    "C07 unparsable entries are ignored": (
        '    if nets == {fixed} and not bad:', '    if nets == {fixed}:'),
    "C08 the legacy single field is ignored": (
        '    for entry in entries + ([legacy] if legacy is not None else []):', '    for entry in entries:'),
    "C09 an empty list with the legacy fixed IP passes": (
        '    if not entries:\n        return ("not shown"', '    if False:\n        return ("not shown"'),
    "C10 an every-address range is not recognised": (
        '    anywhere = sorted(str(n) for n in nets if n.prefixlen == 0)', '    anywhere = []'),
    "C11 an unbound key gets the remove fix": (
        '        report.problem(what, UNBOUND_FIX)', '        report.problem(what, REMOVE_FIX)'),
    "C12 a missing list falls back to the legacy field": (
        '    if not isinstance(many, list):\n        return ("not shown"',
        '    if not isinstance(many, list) and legacy is None:\n        return ("not shown"'),
    "C13 the 'IP restriction is not enforced' branch is gone": (
        '        if line in ("other", "ipv6"):\n            report.problem(f"Kraken accepted',
        '        if False:\n            report.problem(f"Kraken accepted'),
    "C14 NEW_KEY asks for a Full Access key": (
        '"make a new Kraken Derivatives (Futures) check key with General API \'Read Only\', Withdrawal API \'No Access\'"',
        '"make a new Kraken Derivatives (Futures) key with General API \'Full Access\', Withdrawal API \'No Access\'"'),
    "C15 Withdrawal READ_ONLY passes": (
        '    elif transfer != "NO_ACCESS":', '    elif transfer == "FULL_ACCESS":'),
    "C16 the unbound fix loses Q-KR12 and 'no unbound option'": (
        '" support (Q-KR12); there is no unbound option; delete this key now")', '" support")'),
    # change 4: read order and signed path forms
    "D01 the key check is read before the accounts": (
        '    report.section("Kraken Derivatives account")\n',
        '    read_key(client)\n    report.section("Kraken Derivatives account")\n'),
    "D02 the next check form is tried after any failure": (
        '        tried.append((form, status, ans))\n        if status != 401:\n            break\n',
        '        tried.append((form, status, ans))\n'),
    "D03 no third (no Nonce) form": (
        '("SHORT", CHECK_SHORT, True),\n                                          ("NONONCE", CHECK_FULL, False)):',
        '("SHORT", CHECK_SHORT, True)):'),
    "D04 the third form carries a Nonce header": (
        '("NONONCE", CHECK_FULL, False)', '("NONONCE", CHECK_FULL, True)'),
    "D05 the no-Nonce form still signs a nonce": (
        '        if with_nonce:\n            n = self.nonce()\n            headers["Nonce"] = n',
        '        n = self.nonce()\n        if with_nonce:\n            headers["Nonce"] = n'),
    "D06 every check form 401 is reported as a key refusal": (
        '            report.problem(f"{U_KR_2_LINE}.", SEND_LEAD)',
        '            report.problem("Kraken refused the key.", refused_fix(line))'),
    "D07 the SHORT check form signs the FULL path": (
        '("SHORT", CHECK_SHORT, True)', '("SHORT", CHECK_FULL, True)'),
    "D08 the history SHORT form signs the FULL path": (
        '(("FULL", HISTORY_FULL), ("SHORT", HISTORY_SHORT))', '(("FULL", HISTORY_FULL), ("SHORT", HISTORY_FULL))'),
    "D09 the history query is not signed as postData": (
        'client.signed_get(f"{HISTORY_FULL}?{HISTORY_QUERY}", signed_path, HISTORY_QUERY)',
        'client.signed_get(f"{HISTORY_FULL}?{HISTORY_QUERY}", signed_path)'),
    "D10 the history SHORT form is tried after any failure": (
        '        if not is_refusal(status, ans):\n            break', '        if False:\n            break'),
    "D11 account-log prints an amount instead of margin_account": (
        'clean(row.get("margin_account") or "?", 40)', 'clean(row.get("new_balance") or "?", 40)'),
    "D12 more than 25 account-log rows are printed": (
        'if isinstance(row, dict) and len(pairs) < 25:', 'if isinstance(row, dict):'),
    "D13 the account-log query sorts ascending": (
        'HISTORY_QUERY = "sort=desc&count=25"', 'HISTORY_QUERY = "sort=asc&count=25"'),
    "D14 the per-service form line is not printed": (
        '    report.say(f"history: {form or \'none\'} (the signed path form', '    (f"history: {form or \'none\'} (the signed path form'),
    # change 5: prompt and parse safety
    "E01 no terminal check before the prompts": (
        '    if not interactive():\n        print(TTY_LINE)\n        return 2\n', ''),
    "E02 the terminal check looks at stdin only": (
        'sys.stdin.isatty() and sys.stdout.isatty()', 'sys.stdin.isatty()'),
    "E03 the GetPassWarning is not turned into a stop": (
        '            warnings.simplefilter("error", getpass.GetPassWarning)\n', ''),
    "E04 a non-JSON body echoes its text": (
        '    out = {"result": "error", "error": f"HTTP {status}, not JSON"}',
        '    out = {"result": "error", "error": f"HTTP {status}: {clean(text)}"}'),
    "E05 HTTP 403 is not the network edge": (
        '    return status in (403, 429)', '    return status == 429'),
    "E06 HTTP 429 is not the network edge": (
        '    return status in (403, 429)', '    return status == 403'),
    "E07 a web page is not marked": (
        '    if text.lstrip().startswith("<"):\n        out["web_page"] = True',
        '    if False:\n        out["web_page"] = True'),
    "E08 a 403 that says authenticationError counts as a refusal": (
        'if form is None and is_refusal(status, acc) and not edge_refusal(status):',
        'if form is None and is_refusal(status, acc):'),
    "E09 the edge line text is changed": (
        'EDGE_LINE = "Kraken\'s network edge refused this IP for a while; the key is not at fault; try again in 10 minutes"',
        'EDGE_LINE = "Kraken refused the key"'),
    # change 6: the Unified Wallet
    "F01 unified_balances inside flex_futures is ignored": (
        '("flex_futures", flex.get("unified_balances") if isinstance(flex, dict) else None))',
        '("flex_futures", None))'),
    "F02 any truthy unified_balances counts as on": (
        'on = [name for name, value in places if value is True]', 'on = [name for name, value in places if value]'),
    "F03 Unified Wallet on is not a problem": (
        '        report.problem("the account is on Kraken\'s Unified Wallet; the bot refuses Kraken entries on it.",'
        ' UW_FIX)', '        pass'),
    "F04 the 'not shown' confirm line is dropped": (
        '        report.say(f"  {UW_CONFIRM}")', '        pass'),
    "F05 the challenge is signed wrongly": (
        '"signed_challenge": sign_challenge(challenge, self._secret)}',
        '"signed_challenge": sign_challenge(challenge + "x", self._secret)}'),
    "F06 the session is never closed": (
        '            if link is not None:\n                link.close()', '            pass'),
    "F07 an error event before the challenge is not reported": (
        '("error", "challenge_failure", "alert")', '("challenge_failure",)'),
    "F08 client frames are not masked": (
        '        head = bytes([0x80 | opcode, 0x80 | size])', '        head = bytes([0x80 | opcode, size])'),
    "F09 a ping is returned as a message": (
        '            if opcode in (0x9, 0xA):\n                continue', '            if opcode == 0xA:\n                continue'),
    "F10 the upgrade's Sec-WebSocket-Accept is not checked": (
        '    if fields.get("sec-websocket-accept") != want:', '    if False:'),
    "F11 the frame size limit is gone": (
        '            if size > WS_MAX_BYTES:\n                raise', '            if False:\n                raise'),
    "F12 the message size limit is gone": (
        '            if total > WS_MAX_BYTES:', '            if False:'),
    "F13 no close frame is sent": (
        '            self._sock.sendall(ws_frame(0x8, b"", os.urandom(4)))', '            pass'),
    "F14 the 16-bit length is little-endian": (
        '        head = bytes([0x80 | opcode, 0x80 | 126]) + size.to_bytes(2, "big")',
        '        head = bytes([0x80 | opcode, 0x80 | 126]) + size.to_bytes(2, "little")'),
    "F15 the WebSocket path is wrong": (
        'WS_PATH = "/ws/v1"', 'WS_PATH = "/ws/v2"'),
    "F16 the upgrade head limit is gone": (
        '            if len(self._buf) > WS_MAX_HEAD:\n                raise', '            if False:\n                raise'),
    "F17 the upgrade status is not checked": (
        '    if len(status) < 2 or status[1] != "101":', '    if False:'),
    "F18 the TLS name is not Kraken's": (
        'wrap_socket(raw, server_hostname=WS_HOST)', 'wrap_socket(raw, server_hostname=None)'),
    # change 7: the line check
    "G01 an IPv6 answer counts as another IPv4": (
        '                if address.version == 6:\n                    return "ipv6"',
        '                if False:\n                    return "ipv6"'),
    "G02 an IPv6 line is not a problem": (
        '        report.problem(f"{IPV6_LINE}.", "make this container',
        '        (lambda *a: None)(f"{IPV6_LINE}.", "make this container'),
    "G03 the trace's ip= line is misread": (
        'address = ipaddress.ip_address(line[3:].strip())', 'address = ipaddress.ip_address(line[2:].strip())'),
    "G04 the trace goes to another host than Kraken": (
        'TRACE_URL = HOST + "/cdn-cgi/trace"', 'TRACE_URL = "https://1.1.1.1/cdn-cgi/trace"'),
    "G05 a refused key on an IPv6 line gets the copy-again fix": (
        '    if line in ("other", "ipv6"):\n        return ("run the check inside',
        '    if line == "other":\n        return ("run the check inside'),
    "G06 the trace carries the API key header": (
        '        status, body = self._send(TRACE_URL, {"User-Agent": USER_AGENT}, 10)',
        '        status, body = self._send(TRACE_URL, {"User-Agent": USER_AGENT, "APIKey": self._key}, 10)'),
    # change 8: the account platform
    "H01 one payward-only market name is wrong": (
        '"PF_MOONSHOTXUSD")', '"PF_MOONSHOTUSD")'),
    "H02 the PF_XBTUSD row values are printed": (
        'keys = ", ".join(sorted(clean(k, 120) for k in xbt))',
        'keys = ", ".join(sorted(f"{clean(k, 120)}={clean(v, 20)}" for k, v in xbt.items()))'),
    "H03 symbols are compared case-sensitively": (
        'symbols = {str(r.get("symbol", "")).upper() for r in rows}', 'symbols = {str(r.get("symbol", "")) for r in rows}'),
    "H04 rows under another key are not found": (
        '        rows = next((v for v in ans.values() if isinstance(v, list) and any(isinstance(r, dict) for r in v)), [])',
        '        rows = []'),
    "H05 an unreadable instruments read blocks": (
        '        report.fact("instruments", f"not readable (HTTP {status})")',
        '        report.problem("instruments not readable", "x")'),
    "H06 the instruments read is not signed": (
        'judge_instruments(report, *client.derivatives_get(INSTRUMENTS_PATH))',
        'judge_instruments(report, *client.public_get("/derivatives" + INSTRUMENTS_PATH))'),
    # change 9: the fee lines
    "I01 the fee line text is changed": (
        'FEE_LINE = "Kraken says its old fee figures are no longer accurate; the first drill fill (D6) shows the real fee"',
        'FEE_LINE = "Kraken says its old fee figures are accurate"'),
    "I02 the fee line is not printed": (
        '    report.say(FEE_LINE)', '    pass'),
    "I03 a fee-schedule read is back": (
        '    report.say(FEE_LINE)', '    client.derivatives_get("/api/v3/feeschedules/volumes")\n    report.say(FEE_LINE)'),
    # change 10: PASTE-BACK
    "J01 the PASTE-BACK head is changed": (
        'PASTE_HEAD = "PASTE-BACK (no secret; send only these lines to the lead)"', 'PASTE_HEAD = "PASTE-BACK"'),
    "J02 PASTE-BACK only on READY": (
        '        self.paste_back()\n        return code', '        if code == 0:\n            self.paste_back()\n        return code'),
    "J03 the problem count counts distinct fixes": (
        'f"RESULT: {verdict} ({count} problem', 'f"RESULT: {verdict} ({len(set(self.fixes))} problem'),
    "J04 the key length is the API key's length": (
        'report.fact("secret_len", str(client.secret_length))', 'report.fact("secret_len", str(len(client._key)))'),
    "J05 the masked account id enters the block": (
        '    report.fact("general", level_name(general))',
        '    report.fact("general", level_name(general) + " " + mask(check.get("accountUid")))'),
    "J06 server text is shortened before it is scrubbed": (
        'for ch in scrub(str(text))).strip()', 'for ch in str(text)).strip()'),
    "J07 the private key text is not scrubbed": (
        'hide=(key, secret_text.strip(), compact, compact.rstrip("=")))', 'hide=(key,))'),
    "J08 the scrub list is not shared with clean()": (
        '        _HIDDEN[:] = self._hide', '        pass'),
    "J09 the line check is missing from the block": (
        'f"IP binding: {f[\'ip\']}; line check: {f[\'line\']}"', 'f"IP binding: {f[\'ip\']}"'),
    "J10 the block has no end line": (
        '        self.say(PASTE_END)', '        pass'),
    "J11 the unified verdict loses its path": (
        '    shown = f"{verdict} ({where})" if where else verdict', '    shown = verdict'),
    # built behaviour kept (round-1 list)
    "K01 clock offset sign flipped": (
        "(server - (before + after) / 2)", "((before + after) / 2 - server)"),
    "K02 nonce ignores Kraken's clock": (
        "int(self._wall() * 1000) + self.offset_ms)", "int(self._wall() * 1000))"),
    "K03 a second nonce refusal is still counted as 'went through'": (
        "            if not is_nonce_error(ans):\n                self.nonce_resigned += 1",
        "            if True:\n                self.nonce_resigned += 1"),
    "K04 'funded' ignores the wallet's collateral value": (
        "funded = (collateral_value or 0) > 0 or any(", "funded = any("),
    "K05 open orders alone do not give the flat note": (
        "    if pos or ords:\n        report.note(\"the bot starts", "    if pos:\n        report.note(\"the bot starts"),
    "K06 errors given only as a list of strings are dropped": (
        "        elif isinstance(row, str) and row and row != err:", "        elif False:"),
    "K07 the nonce re-sign does not wait": (
        "            self._pause(1.0)\n", ""),
    "K08 the account id is printed in full": (
        "report.say(f\"Account: {mask(check.get('accountUid'))}", "report.say(f\"Account: {check.get('accountUid')}"),
    "K09 BTC collateral passes": (
        "    bad = [c for c in held if c not in GOOD_COLLATERAL + ACCEPTED_COLLATERAL]", "    bad = []"),
    "K10 the key check is signed with the SHORT form first": (
        '(("FULL", CHECK_FULL, True), ("SHORT", CHECK_SHORT, True),',
        '(("SHORT", CHECK_SHORT, True), ("FULL", CHECK_FULL, True),'),
}


def run(base: Path, only: set[str]) -> list[dict]:
    results = []
    for name, (old, new) in MUTANTS.items():
        tag = name.split()[0]
        if only and tag not in only:
            continue
        source = (base / "kraken_key_check.py").read_text(encoding="utf-8")
        count = source.count(old)
        if count != 1:
            results.append({"mutant": name, "status": f"NOT APPLIED (pattern found {count} times)"})
            continue
        work = HERE / "mut" / tag
        if work.exists():
            shutil.rmtree(work)
        shutil.copytree(base, work, ignore=shutil.ignore_patterns("__pycache__"))
        (work / "kraken_key_check.py").write_text(source.replace(old, new), encoding="utf-8", newline="\n")
        proc = subprocess.run([PY, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=work,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        tail = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else ""
        failing = [line.split(" (")[0].replace("FAIL: ", "").replace("ERROR: ", "")
                   for line in proc.stderr.splitlines() if line.startswith(("FAIL: ", "ERROR: "))]
        results.append({"mutant": name, "status": "CAUGHT" if proc.returncode else "SURVIVED", "summary": tail,
                        "failing_tests": failing[:4]})
        shutil.rmtree(work)
    return results


def main() -> int:
    args = sys.argv[1:]
    base = HERE / (args[args.index("--base") + 1] if "--base" in args else "rev")
    only = set(args[args.index("--only") + 1].split(",")) if "--only" in args else set()
    results = run(base, only)
    for row in results:
        print(f"{row['status']:<9} {row['mutant']}  {row.get('summary', '')}  {row.get('failing_tests', '')}")
    caught = sum(1 for r in results if r["status"] == "CAUGHT")
    print(f"{caught} of {len(results)} caught")
    if not only:
        (HERE / f"results-{base.name}.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    shutil.rmtree(HERE / "mut", ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
