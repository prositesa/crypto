"""Kraken Derivatives key check for the user, to run on the router like okx_key_check.py and
binance_key_check.py (DRAFT of the Kraken design, .cache/kr-design, router change RC-KR1; not yet
deployed). READ-ONLY: signed GET requests only, no order, no transfer, no withdrawal, no setting is
changed; nothing of the key or the private key is stored or printed.

It asks for the API key (public) and the private key in hidden prompts, then reads:
  1. GET https://futures.kraken.com/api/auth/v1/api-keys/v3/check  (DOC "Check v3 API key": the
     key's permissions general and transfer, each NO_ACCESS / READ_ONLY / FULL_ACCESS, and the
     allowedCidrBlocks the key may be used from);
  2. GET /derivatives/api/v3/accounts            (the multi-collateral "flex" wallet in USD and the
     futures "cash" wallet);
  3. GET /derivatives/api/v3/pnlpreferences      (the account-wide PnL currency and per-market overrides);
  4. GET /derivatives/api/v3/leveragepreferences (markets with a max leverage = ISOLATED; others CROSS);
  5. GET /derivatives/api/v3/openpositions and /openorders (is the account flat).
and says in plain words whether the key and the account fit the bot: General API Full Access,
Withdrawal API No Access, bound to the fixed IP 84.8.101.215, funds in the multi-collateral wallet,
PnL in USD.

Authent (DOC exchange/guides/futures/rest): base64( HMAC-SHA512( base64decode(private key),
SHA256(postData + nonce + endpointPath) ) ), where endpointPath is the URL path WITHOUT the
"/derivatives" prefix (DOC example "/api/v3/orderbook"). For the auth service path the signed form is
UNVERIFIED: the check signs the full path first and, only if Kraken answers 401, the short form
"/api-keys/v3/check" once; it prints which form worked (that answer settles item U-KR-7 of the plan).

If the key is bound to 84.8.101.215, run this INSIDE the container whose traffic leaves through the
fixed-IP relay; from any other line Kraken refuses the key (that refusal is itself a useful proof).

    /data/recorder/venv/bin/python -I kraken_key_check.py            the check
    /data/recorder/venv/bin/python -I kraken_key_check.py --selftest  offline known-answer test
"""

import base64
import binascii
import datetime as dt
import getpass
import hashlib
import hmac
import json
import sys
import time
import urllib.error
import urllib.request

HOST = "https://futures.kraken.com"
CHECK_PATH = "/api/auth/v1/api-keys/v3/check"
FIXED_IP = "84.8.101.215"
_last_nonce = 0


def nonce() -> str:
    """A strictly increasing nonce in milliseconds (DOC: optional, a good value is the time in ms)."""
    global _last_nonce  # noqa: PLW0603 - one process, one key
    _last_nonce = max(_last_nonce + 1, int(time.time() * 1000))
    return str(_last_nonce)


def authent(post_data: str, nonce_text: str, endpoint_path: str, secret_b64: str) -> str:
    digest = hashlib.sha256((post_data + nonce_text + endpoint_path).encode()).digest()
    mac = hmac.new(base64.b64decode(secret_b64), digest, hashlib.sha512).digest()
    return base64.b64encode(mac).decode()


def sign_challenge(challenge: str, secret_b64: str) -> str:
    """The WebSocket challenge signature (DOC exchange/guides/futures/websockets, "Sign challenge")."""
    mac = hmac.new(base64.b64decode(secret_b64), hashlib.sha256(challenge.encode()).digest(), hashlib.sha512)
    return base64.b64encode(mac.digest()).decode()


def signed_get(url_path: str, signed_path: str, key: str, secret: str) -> tuple[int, dict]:
    n = nonce()
    headers = {"APIKey": key, "Nonce": n, "Authent": authent("", n, signed_path, secret),
               "Accept": "application/json", "User-Agent": "kraken-key-check/1"}
    request = urllib.request.Request(HOST + url_path, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - fixed https host
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read())
        except ValueError:
            return exc.code, {"result": "error", "error": f"HTTP {exc.code}"}
    except (urllib.error.URLError, TimeoutError) as exc:
        return 0, {"result": "error", "error": f"network: {exc}"}


def derivatives_get(path: str, key: str, secret: str) -> tuple[int, dict]:
    return signed_get("/derivatives" + path, path, key, secret)


def mask(text: str) -> str:
    return (text[:4] + "..." + text[-4:]) if isinstance(text, str) and len(text) > 10 else "?"


def selftest() -> int:
    # DOC vector of the WebSocket challenge (exchange/guides/futures/websockets, "Example").
    got = sign_challenge("c100b894-1729-464d-ace1-52dbce11db42",
                         "7zxMEF5p/Z8l2p2U7Ghv6x14Af+Fx+92tPgUdVQ748FOIrEoT9bgT+bTRfXc5pz8na+hL/QdrCVG7bh9KpT0eMTm")
    want = "4JEpF3ix66GA2B+ooK128Ift4XQVtc137N9yeg4Kqsn9PI0Kpzbysl9M1IeCEdjg0zl00wkVqcsnG4bmnlMb3A=="
    ok = got == want
    print(f"WebSocket challenge vector (DOC): {'PASS' if ok else 'FAIL'}")
    # Authent shares the SHA256 -> HMAC-SHA512 -> base64 chain; no official REST vector is published,
    # so only determinism and the input order are checked here.
    a = authent("symbol=PF_XBTUSD", "1415957147987", "/api/v3/orderbook",
                "7zxMEF5p/Z8l2p2U7Ghv6x14Af+Fx+92tPgUdVQ748FOIrEoT9bgT+bTRfXc5pz8na+hL/QdrCVG7bh9KpT0eMTm")
    b = sign_challenge("symbol=PF_XBTUSD1415957147987/api/v3/orderbook",
                       "7zxMEF5p/Z8l2p2U7Ghv6x14Af+Fx+92tPgUdVQ748FOIrEoT9bgT+bTRfXc5pz8na+hL/QdrCVG7bh9KpT0eMTm")
    print(f"Authent = challenge chain over postData+nonce+path: {'PASS' if a == b else 'FAIL'}")
    return 0 if ok and a == b else 1


def main() -> int:
    if sys.argv[1:] == ["--selftest"]:
        return selftest()
    print("Kraken Derivatives key check (read-only). Paste each value and press Enter; nothing shows while you type.")
    key = getpass.getpass("API key (public key): ").strip()
    secret = getpass.getpass("Private key: ").strip()
    if not (key and secret):
        print("RESULT: stopped, a value is empty.")
        return 2
    try:
        base64.b64decode(secret, validate=True)
    except (binascii.Error, ValueError):
        print("RESULT: stopped, the private key is not valid base64 (copy it again, all of it).")
        return 2
    ok = True
    print("\n--- Kraken key ---")
    status, check = signed_get(CHECK_PATH, CHECK_PATH, key, secret)
    form = "full path"
    if status == 401:
        status, check = signed_get(CHECK_PATH, "/api-keys/v3/check", key, secret)
        form = "short path"
    if status != 200 or "permissions" not in check:
        print(f"RESULT: Kraken refused the key: HTTP {status} {check.get('error', '')} {check.get('message', '')}")
        print("  401: wrong key or private key, or this line's IP is not in the key's allowed list"
              f" (a key bound to {FIXED_IP} works only through the relay).")
        return 1
    print(f"(the key check was signed with the {form}; please tell the lead which one)")
    perms = check.get("permissions") or {}
    general, transfer = perms.get("general"), perms.get("transfer")
    print(f"General API: {general}")
    if general != "FULL_ACCESS":
        ok = False
        print("  PROBLEM: the bot needs General API 'Full Access' (it cannot trade with Read Only).")
    print(f"Withdrawal API: {transfer}")
    if transfer != "NO_ACCESS":
        ok = False
        print("  PROBLEM: the key can WITHDRAW or TRANSFER. Delete it and make a new key with Withdrawal API 'No Access'.")
    blocks = [b for b in (check.get("allowedCidrBlocks") or []) if isinstance(b, str)]
    print(f"Allowed IP ranges: {', '.join(blocks) or 'none (any IP)'}")
    if f"{FIXED_IP}/32" not in blocks and FIXED_IP not in blocks:
        ok = False
        print(f"  PROBLEM: bind the key to the fixed IP {FIXED_IP} (IP address restriction ON, that one address).")
    elif len(blocks) > 1:
        print("  NOTE: other ranges are allowed too; only the fixed IP is needed.")
    print(f"Account: {mask(str(check.get('accountUid', '')))}, key created {check.get('createdAt', '?')}")

    print("\n--- Kraken Derivatives account ---")
    status, acc = derivatives_get("/api/v3/accounts", key, secret)
    if status != 200 or acc.get("result") != "success":
        ok = False
        print(f"  PROBLEM: the account read was refused: HTTP {status} {acc.get('error', '')}")
    else:
        server = acc.get("serverTime")
        if isinstance(server, str):
            try:
                skew = (dt.datetime.fromisoformat(server.replace("Z", "+00:00")) - dt.datetime.now(dt.UTC)).total_seconds()
                print(f"Clock: this machine differs from Kraken by about {skew:+.1f} s (signing does not depend on it)")
            except ValueError:
                pass
        accounts = acc.get("accounts") or {}
        flex = accounts.get("flex") or {}
        cash = (accounts.get("cash") or {}).get("balances") or {}
        if flex:
            print(f"Multi-collateral wallet: portfolio value {flex.get('portfolioValue')} USD, available margin "
                  f"{flex.get('availableMargin')} USD")
            for ccy, row in sorted((flex.get("currencies") or {}).items()):
                value, coll = row.get("value"), row.get("collateral")
                haircut = (1 - coll / value) if isinstance(value, (int, float)) and value and isinstance(coll, (int, float)) else None
                hc = f", haircut {haircut:.2%}" if haircut is not None else ""
                print(f"  {ccy.upper()}: {row.get('quantity')} (value {value} USD, usable {coll} USD{hc})")
            if not flex.get("balanceValue"):
                ok = False
                print("  PROBLEM: the multi-collateral wallet is empty. Fund it (USD or USDT) in Kraken Pro.")
        else:
            ok = False
            print("  PROBLEM: no multi-collateral (flex) wallet found; open Kraken Derivatives for this account.")
        held = {k: v for k, v in cash.items() if isinstance(v, (int, float)) and v}
        if held:
            print(f"Futures cash wallet: {held}")
            if not flex.get("balanceValue"):
                print("  NOTE: funds sit in the cash wallet; move them into the multi-collateral wallet in Kraken Pro.")

    status, pnl = derivatives_get("/api/v3/pnlpreferences", key, secret)
    if status == 200 and pnl.get("result") == "success":
        wide = pnl.get("accountWidePnlCurrency")
        others = [p for p in pnl.get("preferences") or [] if p.get("pnlCurrency") != "USD"]
        print(f"PnL currency: {wide}" + (f"; markets not in USD: {[p.get('symbol') for p in others]}" if others else ""))
        if wide != "USD" or others:
            ok = False
            print("  PROBLEM: set the PnL currency to USD (account-wide and on every market) in Kraken Pro.")
    else:
        print(f"PnL currency: not readable (HTTP {status} {pnl.get('error', '')})")

    status, lev = derivatives_get("/api/v3/leveragepreferences", key, secret)
    if status == 200 and lev.get("result") == "success":
        prefs = lev.get("leveragePreferences") or []
        print(f"Markets with a max leverage (isolated): {len(prefs)}"
              " (all others are cross; the bot sets isolated per coin itself before its first trade there)")
    else:
        print(f"Leverage settings: not readable (HTTP {status} {lev.get('error', '')})")

    status, pos = derivatives_get("/api/v3/openpositions", key, secret)
    status2, orders = derivatives_get("/api/v3/openorders", key, secret)
    if status == 200 and status2 == 200:
        n_pos, n_ord = len(pos.get("openPositions") or []), len(orders.get("openOrders") or [])
        print(f"Open positions: {n_pos}, open orders: {n_ord}"
              + ("" if n_pos == n_ord == 0 else " (the bot activates on a flat account; close them or tell the lead)"))

    print("\nRESULT: " + ("READY. The key and the account fit the bot. Keep the key; you connect it once from"
                         " the portal when the program's Kraken part is built." if ok
                         else "NOT READY: fix the PROBLEM lines above, then run this check again."))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
