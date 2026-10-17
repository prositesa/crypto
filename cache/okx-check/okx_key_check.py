"""OKX key check for the user, run on the router (2026-10-16). READ-ONLY: two signed GET requests, no
order, no transfer, nothing is stored or printed of the key, the secret or the passphrase.

It asks for the key, the secret and the passphrase in hidden prompts (nothing shows while typing),
reads /api/v5/account/config and /api/v5/account/balance, and says in plain words whether the key is
ready for the bot: trading permission ON, withdrawal OFF, the account in Futures mode, the position mode,
the bound IP addresses and the USDT equity. The key is forgotten when the script ends; the program's
encrypted vault takes it later (multi-venue task MV10/MV22).

    /data/recorder/venv/bin/python -I okx_key_check.py
"""

import base64
import datetime as dt
import getpass
import hashlib
import hmac
import json
import sys
import urllib.error
import urllib.request

HOST = "https://www.okx.com"
ACCT_LV = {"1": "Spot mode", "2": "Futures mode", "3": "Multi-currency margin", "4": "Portfolio margin"}


def signed_get(path: str, key: str, secret: str, passphrase: str) -> dict:
    now = dt.datetime.now(dt.UTC)
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    sign = base64.b64encode(hmac.new(secret.encode(), f"{ts}GET{path}".encode(), hashlib.sha256).digest()).decode()
    headers = {
        "OK-ACCESS-KEY": key, "OK-ACCESS-SIGN": sign, "OK-ACCESS-TIMESTAMP": ts,
        "OK-ACCESS-PASSPHRASE": passphrase, "Content-Type": "application/json", "User-Agent": "okx-key-check/1",
    }
    request = urllib.request.Request(HOST + path, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - fixed https host
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        try:
            return json.loads(exc.read())
        except ValueError:
            return {"code": str(exc.code), "msg": f"HTTP {exc.code}"}


def main() -> int:
    print("OKX key check (read-only). Paste each value and press Enter; nothing shows while you type.")
    key = getpass.getpass("API key: ").strip()
    secret = getpass.getpass("Secret key: ").strip()
    passphrase = getpass.getpass("Passphrase: ").strip()
    if not (key and secret and passphrase):
        print("RESULT: stopped, one of the three values is empty.")
        return 2
    config = signed_get("/api/v5/account/config", key, secret, passphrase)
    if config.get("code") != "0":
        print(f"RESULT: OKX refused the key: code {config.get('code')} {config.get('msg')}")
        print("  50111/50113: wrong key or secret; 50105: wrong passphrase; 50110: this IP is not allowed for the key.")
        return 1
    c = (config.get("data") or [{}])[0]
    perm = {p.strip() for p in (c.get("perm") or "").split(",") if p.strip()}
    ok = True
    print("\n--- OKX account and key ---")
    print(f"Permissions: {', '.join(sorted(perm)) or 'unknown'}")
    if "withdraw" in perm:
        ok = False
        print("  PROBLEM: the key can WITHDRAW. Delete it and make a new one without Withdraw.")
    if "trade" not in perm:
        ok = False
        print("  PROBLEM: the key has no TRADE permission. The bot needs Read + Trade.")
    level = str(c.get("acctLv", ""))
    print(f"Account mode: {ACCT_LV.get(level, level or 'unknown')}")
    if level != "2":
        ok = False
        print("  PROBLEM: switch the account to 'Futures mode' in OKX (Settings > Account mode).")
    print(f"Position mode: {c.get('posMode', 'unknown')} (the bot sets one-way 'net_mode' itself while the account is flat)")
    ips = c.get("ip") or ""
    print(f"IP addresses bound to the key: {ips or 'none'}")
    if not ips:
        print("  NOTE: OKX deletes keys without a bound IP after 14 days unused; a static IP from your ISP fixes this.")
    balance = signed_get("/api/v5/account/balance?ccy=USDT", key, secret, passphrase)
    if balance.get("code") == "0":
        b = (balance.get("data") or [{}])[0]
        usdt = next((d for d in b.get("details", []) if d.get("ccy") == "USDT"), {})
        print(f"USDT in the trading account: {usdt.get('eq') or '0'} (total equity {b.get('totalEq') or '0'} USD)")
    else:
        print(f"Balance read refused: code {balance.get('code')} {balance.get('msg')}")
    print("\nRESULT: " + ("READY. The key fits the bot. Keep it; you will enter it once more when the program's"
                         " vault opens (one command)." if ok else "NOT READY: fix the PROBLEM lines above."))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
