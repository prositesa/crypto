"""Binance futures key check for the user, run on the router (2026-10-16). READ-ONLY: signed GET
requests only, no order, no transfer; nothing of the key or the secret is stored or printed.

For a SYSTEM-GENERATED (HMAC) Binance API key: it asks for the API key and the secret key in hidden
prompts, then reads the key's permissions (apiRestrictions), the futures position mode, the multi-assets
mode and the USD-M futures balances, and says in plain words whether the account and key fit the bot:
reading and futures ON, withdrawal OFF (and the other permissions the bot does not need OFF).
The program itself later makes its OWN key pair inside the router (Ed25519, multi-venue/vault tasks); this
check only proves the account is ready.

    /data/recorder/venv/bin/python -I binance_key_check.py
"""

import getpass
import hashlib
import hmac
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SPOT = "https://api.binance.com"
FAPI = "https://fapi.binance.com"


def server_ms() -> int:
    with urllib.request.urlopen(f"{FAPI}/fapi/v1/time", timeout=15) as r:  # noqa: S310 - fixed https host
        return int(json.loads(r.read())["serverTime"])


def signed_get(host: str, path: str, key: str, secret: str, offset_ms: int) -> tuple[int, object]:
    query = urllib.parse.urlencode({"recvWindow": 5000, "timestamp": int(time.time() * 1000) + offset_ms})
    sig = hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(f"{host}{path}?{query}&signature={sig}",
                                     headers={"X-MBX-APIKEY": key, "User-Agent": "binance-key-check/1"})
    try:
        with urllib.request.urlopen(request, timeout=20) as r:  # noqa: S310 - fixed https hosts
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read())
        except ValueError:
            return exc.code, {"code": exc.code, "msg": "no JSON body"}


def main() -> int:
    print("Binance key check (read-only). Paste each value and press Enter; nothing shows while you type.")
    key = getpass.getpass("API key: ").strip()
    secret = getpass.getpass("Secret key: ").strip()
    if not (key and secret):
        print("RESULT: stopped, a value is empty.")
        return 2
    offset = server_ms() - int(time.time() * 1000)
    ok = True
    status, r = signed_get(SPOT, "/sapi/v1/account/apiRestrictions", key, secret, offset)
    if status != 200 or not isinstance(r, dict) or "enableReading" not in r:
        print(f"RESULT: Binance refused the key: {r}")
        print("  -2015: wrong key, IP not allowed, or missing permission; -1022: wrong secret (a self-generated")
        print("  Ed25519/RSA key cannot be checked here: use a system-generated key for this check).")
        return 1
    print("\n--- Binance key permissions ---")
    want_on = {"enableReading": "Reading", "enableFutures": "Futures"}
    want_off = {
        "enableWithdrawals": "Withdrawals", "enableInternalTransfer": "Internal transfer",
        "permitsUniversalTransfer": "Universal transfer", "enableSpotAndMarginTrading": "Spot and margin trading",
        "enableMargin": "Margin", "enableVanillaOptions": "Options", "enableFixApiTrade": "FIX API trading",
        "enablePortfolioMarginTrading": "Portfolio margin",
    }
    for field, name in want_on.items():
        on = r.get(field) is True
        print(f"{name}: {'ON' if on else 'OFF'}")
        if not on:
            ok = False
            print(f"  PROBLEM: turn {name} ON for this key.")
    for field, name in want_off.items():
        if field not in r:
            continue
        on = r.get(field) is True
        print(f"{name}: {'ON' if on else 'OFF'}")
        if on and field == "enableWithdrawals":
            ok = False
            print("  PROBLEM: the key can WITHDRAW. Delete it and make one without withdrawals.")
        elif on:
            print("  NOTE: the bot does not need this; turning it OFF is safer.")
    print(f"Bound to trusted IPs: {'yes' if r.get('ipRestrict') else 'no'}")
    print("\n--- USD-M futures account ---")
    status, dual = signed_get(FAPI, "/fapi/v1/positionSide/dual", key, secret, offset)
    if status == 200 and isinstance(dual, dict):
        hedge = dual.get("dualSidePosition") is True
        print(f"Position mode: {'Hedge (two-way)' if hedge else 'One-way'}")
        if hedge:
            ok = False
            print("  PROBLEM: switch Futures to One-way mode (Futures > settings > Position mode).")
    else:
        ok = False
        print(f"  PROBLEM: futures read refused: {dual} (is Futures enabled on the account and the key?)")
    status, multi = signed_get(FAPI, "/fapi/v1/multiAssetsMargin", key, secret, offset)
    if status == 200 and isinstance(multi, dict):
        on = multi.get("multiAssetsMargin") is True
        print(f"Asset mode: {'Multi-assets' if on else 'Single-asset'}")
        if on:
            ok = False
            print("  PROBLEM: switch Futures to Single-asset mode.")
    status, bal = signed_get(FAPI, "/fapi/v2/balance", key, secret, offset)
    if status == 200 and isinstance(bal, list):
        rows = [b for b in bal if float(b.get("balance") or 0) != 0]
        for b in rows:
            print(f"Balance {b.get('asset')}: {b.get('balance')} (available {b.get('availableBalance')})")
        if not rows:
            print("Balance: 0 in the USD-M futures wallet (transfer USDT into Futures before trading)")
    print("\nRESULT: " + ("READY. The account fits the bot." if ok else "NOT READY: fix the PROBLEM lines above."))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
