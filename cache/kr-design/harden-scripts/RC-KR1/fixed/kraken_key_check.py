"""Kraken Derivatives key check for the user, run on the router like okx_key_check.py and binance_key_check.py
(2026-10-16; Kraken plan .cache/kr-design/PLAN.md, router change RC-KR1). READ-ONLY: GET requests only, no order,
no transfer, no withdrawal, no setting is changed; nothing is stored, and nothing of the API key or the private key
is printed (the account id is shown masked, the IIBAN and the key echo are never shown).

Run it ALONE in its own window (it asks for the private key). Run it before connecting the key in the portal;
afterwards it may report one nonce refusal, which is harmless.

It asks for the API key (public) and the private key in hidden prompts, then reads:
  0. two keyless GETs: Kraken's clock (/derivatives/api/v3/tickers/PF_XBTUSD), so the nonce follows Kraken's time
     like the program's own signer, and Kraken's own Cloudflare trace (https://futures.kraken.com/cdn-cgi/trace: the
     address Kraken sees, over the same route as the signed reads), only to say whether this line reaches Kraken
     through the fixed IP 84.8.101.215 (the address itself is never printed);
  1. GET /api/auth/v1/api-keys/v3/check: General API and Withdrawal API (fields "general" and "transfer", each
     NO_ACCESS / READ_ONLY / FULL_ACCESS) and the IP ranges allowed to use the key (allowedCidrBlocks);
  2. GET /derivatives/api/v3/accounts: the futures account and the multi-collateral wallet (balances, collateral);
  3. GET /derivatives/api/v3/pnlpreferences: the PnL currency, account-wide and per market;
  4. GET /derivatives/api/v3/leveragepreferences: markets already set to isolated with a max leverage;
  5. GET /derivatives/api/v3/openpositions and /openorders: is the account flat;
  6. GET /derivatives/api/v3/feeschedules/volumes (+ the keyless list /feeschedules): the fee schedule, if readable.
It says in plain English whether the key and the account fit the bot: General API Full Access, Withdrawal API
No Access, the key bound to the fixed IP 84.8.101.215, the futures account reachable, collateral in USDT or USD only,
the wallet funded. The PnL currency is reported but never blocks (the program sets it to USD once while flat).

Authent (DOC exchange/guides/futures/rest): base64( HMAC-SHA512( base64decode(private key),
SHA256(postData + nonce + endpointPath) ) ), endpointPath = the URL path WITHOUT "/derivatives" (DOC example
"/api/v3/orderbook"). For the auth service path the signed form is UNVERIFIED (plan U-KR-2): the check signs the full
path first and, only if Kraken answers 401, the short form "/api-keys/v3/check" once; it prints which form worked.

    /data/recorder/venv/bin/python -I kraken_key_check.py              the check
    /data/recorder/venv/bin/python -I kraken_key_check.py --selftest   offline test on built-in sample answers
"""

import base64
import binascii
import datetime as dt
import getpass
import hashlib
import hmac
import http.client
import ipaddress
import json
import math
import sys
import time
import urllib.error
import urllib.request
import warnings

HOST = "https://futures.kraken.com"
CHECK_FULL = "/api/auth/v1/api-keys/v3/check"
CHECK_SHORT = "/api-keys/v3/check"
CLOCK_PATH = "/derivatives/api/v3/tickers/PF_XBTUSD"
FEE_LIST_PATH = "/derivatives/api/v3/feeschedules"
TRACE_URL = HOST + "/cdn-cgi/trace"  # Cloudflare's edge in front of Kraken: the client address Kraken sees
FIXED_IP = "84.8.101.215"
USER_AGENT = "kraken-key-check/2"
GOOD_COLLATERAL = ("USD", "USDT")
ACCEPTED_COLLATERAL = ("USDC",)  # KR1 AccountModes admits it; the plan says USDT or USD, so it is a NOTE only
CONSUMER_TAKER_PCT = 0.10  # a first-tier taker above 0.10 % is the 0.25 % consumer "Perps" schedule (KC26)
LEVEL = {"FULL_ACCESS": "Full Access", "READ_ONLY": "Read Only", "NO_ACCESS": "No Access"}
NONCE_NOTE = ("run this before connecting the key in the portal; afterwards it may report one nonce refusal,"
              " which is harmless")
PNL_NOTE = "the program sets it to USD once while the account is flat; or set it yourself in Kraken Pro"
NEW_KEY = ("make a new Kraken Derivatives (Futures) key with General API 'Full Access', Withdrawal API 'No Access'"
           f" and IP restriction ON with exactly {FIXED_IP}")
HEADER = (
    "Kraken Derivatives key check (read-only: GET requests only; no order, no transfer, no setting is changed;",
    "nothing is stored, and nothing of the key is printed).",
    "Run it alone in its own window: it asks for your private key.",
    f"Note: {NONCE_NOTE}.",
    "Paste each value and press Enter; nothing shows while you type.",
)
USAGE = ("usage: kraken_key_check.py              the check (asks for the key in hidden prompts)\n"
         "       kraken_key_check.py --selftest   offline test on built-in sample answers")
WALL = time.time
PAUSE = time.sleep


# ---------------------------------------------------------------- signing and the wire


def authent(post_data: str, nonce_text: str, endpoint_path: str, secret: bytes) -> str:
    """DOC: base64(HMAC-SHA512(secret, SHA256(postData + nonce + endpointPath))); secret = the decoded private key."""
    digest = hashlib.sha256((post_data + nonce_text + endpoint_path).encode()).digest()
    return base64.b64encode(hmac.new(secret, digest, hashlib.sha512).digest()).decode()


def sign_challenge(challenge: str, secret: bytes) -> str:
    """The WebSocket challenge signature (DOC exchange/guides/futures/websockets, "Sign challenge")."""
    mac = hmac.new(secret, hashlib.sha256(challenge.encode()).digest(), hashlib.sha512)
    return base64.b64encode(mac.digest()).decode()


def decode_private_key(text: str) -> bytes | None:
    """The private key is base64; spaces and line breaks from copying are dropped and missing padding is restored."""
    compact = "".join(text.split())
    if not compact:
        return None
    compact += "=" * (-len(compact) % 4)
    try:
        raw = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError):
        return None
    return raw if len(raw) >= 32 else None


def transport(url: str, headers: dict, timeout: float) -> tuple[int, bytes]:
    """One HTTPS GET, never any other method. Returns (status, body); status 0 means no answer arrived."""
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https hosts
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read()
        except (OSError, http.client.HTTPException):
            return exc.code, b""
        finally:
            exc.close()
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as exc:
        return 0, f"network: {getattr(exc, 'reason', exc)}".encode("utf-8", "replace")


def clean(text: object, limit: int = 160) -> str:
    """Server text made safe for a terminal: printable characters only, and short."""
    flat = "".join(ch if ch.isprintable() else " " for ch in str(text)).strip()
    return flat if len(flat) <= limit else flat[: limit - 3] + "..."


def answer_of(status: int, body: bytes) -> dict:
    """Every answer as a dict. JSON objects pass through; anything else becomes {"result": "error", "error": ...}."""
    text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body or "")
    if status == 0:
        return {"result": "error", "error": clean(text) or "network: no answer"}
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, dict):
        return obj
    text = text.strip()
    if text.startswith("<"):
        text = "a web page instead of an API answer (Cloudflare may be blocking this line)"
    return {"result": "error", "error": f"HTTP {status}" + (f": {clean(text)}" if text else "")}


def error_text(ans: dict) -> str:
    """The four Kraken error shapes: {"error"}, {"errors": [{code, message}]}, {"status": "NOT_FOUND"}, plain text;
    plus the auth service's {"error", "message", "suberror"}."""
    parts = []
    err, msg = ans.get("error"), ans.get("message")
    if isinstance(err, str) and err:
        parts.append(err)
    if isinstance(msg, str) and msg and msg != err:
        parts.append(f"({msg})")
    rows = ans.get("errors")
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict):
            parts.append(f"code {row.get('code')}: {row.get('message')}")
        elif isinstance(row, str) and row and row != err:  # DOC ErrorResponse: "errors" is a list of error strings
            parts.append(row)
    if not parts and isinstance(ans.get("status"), str):
        parts.append(ans["status"])
    return clean(" ".join(parts)) or "no error text"


def is_nonce_error(ans: dict) -> bool:
    return ans.get("result") != "success" and "nonce" in error_text(ans).lower()


def success(status: int, ans: dict) -> bool:
    return status == 200 and ans.get("result") == "success"


def web_page(ans: dict) -> bool:
    return "web page" in error_text(ans)


def is_refusal(status: int, ans: dict) -> bool:
    """Kraken said no to the key (a Cloudflare web page with 403 is a block of the line, not a refusal)."""
    return "authenticationError" in error_text(ans) or (status in (401, 403) and not web_page(ans))


def parse_time(text: object) -> float | None:
    if not isinstance(text, str):
        return None
    try:
        when = dt.datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    return when.timestamp()


class Kraken:
    """GETs to futures.kraken.com. The key and the decoded private key live only in this object, in memory."""

    def __init__(self, key: str, secret: bytes, send=None, wall=None, pause=None):
        self._key = key
        self._secret = secret
        self._send = send or transport
        self._wall = wall or WALL
        self._pause = pause or PAUSE
        self._last_nonce = 0
        self.offset_ms = 0
        self.nonce_resigned = 0  # requests whose nonce was refused once and went through when signed again

    def __repr__(self) -> str:
        return "Kraken(<key hidden>)"

    def nonce(self) -> str:
        """Strictly increasing, in milliseconds of Kraken's time (the program's own signer uses the same base)."""
        self._last_nonce = max(self._last_nonce + 1, int(self._wall() * 1000) + self.offset_ms)
        return str(self._last_nonce)

    def public_get(self, path: str) -> tuple[int, dict]:
        status, body = self._send(HOST + path, {"Accept": "application/json", "User-Agent": USER_AGENT}, 20)
        return status, answer_of(status, body)

    def sync_clock(self) -> float | None:
        """Kraken has no time endpoint: serverTime of one small keyless ticker read gives the offset (KC23)."""
        before = self._wall()
        status, ans = self.public_get(CLOCK_PATH)
        after = self._wall()
        server = parse_time(ans.get("serverTime")) if status == 200 else None
        if server is None:
            return None
        self.offset_ms = int(round((server - (before + after) / 2) * 1000))
        return self.offset_ms / 1000

    def line_is_fixed_ip(self) -> bool | None:
        """True or False when Kraken's /cdn-cgi/trace names this line's address; None when it cannot tell. The same
        host as the signed reads, so a router rule that routes futures.kraken.com differently cannot fool it."""
        status, body = self._send(TRACE_URL, {"User-Agent": USER_AGENT}, 10)
        if status != 200:
            return None
        for line in body.decode("utf-8", "replace").splitlines():
            if line.startswith("ip="):
                return line[3:].strip() == FIXED_IP
        return None

    def _signed_once(self, url_path: str, signed_path: str) -> tuple[int, dict]:
        n = self.nonce()
        headers = {"APIKey": self._key, "Nonce": n, "Authent": authent("", n, signed_path, self._secret),
                   "Accept": "application/json", "User-Agent": USER_AGENT}
        status, body = self._send(HOST + url_path, headers, 20)
        return status, answer_of(status, body)

    def signed_get(self, url_path: str, signed_path: str) -> tuple[int, dict]:
        """A signed GET (postData is empty: no query). One nonce refusal is signed again once, a second later."""
        status, ans = self._signed_once(url_path, signed_path)
        if is_nonce_error(ans):
            self._pause(1.0)
            status, ans = self._signed_once(url_path, signed_path)
            if not is_nonce_error(ans):
                self.nonce_resigned += 1
        return status, ans

    def derivatives_get(self, path: str) -> tuple[int, dict]:
        return self.signed_get("/derivatives" + path, path)


# ---------------------------------------------------------------- the report


class Report:
    """Collects PROBLEM lines (each with its fix) and prints through a scrubber that hides the key's values."""

    def __init__(self, out=print, hide=()):
        self._out = out
        self._hide = sorted({h for h in hide if isinstance(h, str) and len(h) >= 8}, key=len, reverse=True)
        self.fixes: list[str] = []

    def say(self, text: str = "") -> None:
        for value in self._hide:
            text = text.replace(value, "[hidden]")
        self._out(text)

    def section(self, title: str) -> None:
        self.say(f"\n--- {title} ---")

    def problem(self, what: str, fix: str) -> None:
        self.fixes.append(fix)
        self.say(f"  PROBLEM: {what}")
        self.say(f"    Fix: {fix}")

    def note(self, text: str) -> None:
        self.say(f"  NOTE: {text}")

    def finish(self) -> int:
        if not self.fixes:
            self.say("\nRESULT: READY. The key and the account fit the bot. Keep the key; you connect it once in the"
                     " portal (its safe-box page) when the program's Kraken part is built.")
            return 0
        steps = list(dict.fromkeys(self.fixes))
        self.say(f"\nRESULT: NOT READY. Fix {'this' if len(steps) == 1 else f'these {len(steps)} things'},"
                 " then run this check again:")
        for number, step in enumerate(steps, 1):
            self.say(f"  {number}. {step}")
        return 1


def num(value: object) -> float | None:
    """A finite number from a JSON number or a decimal string (cash balances are strings); else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        out = float(value)
    elif isinstance(value, str):
        try:
            out = float(value)
        except ValueError:
            return None
    else:
        return None
    return out if math.isfinite(out) else None


def usd(value: float | None) -> str:
    return "?" if value is None else f"{value:,.2f}"


def qty(value: float) -> str:
    return f"{value:,.8f}".rstrip("0").rstrip(".")


def coin(name: object) -> str:
    """Kraken's wallet names: "xbt" / "XBT" is BTC (the one stem/base mismatch, plan 4.1)."""
    text = clean(name, 20).upper()
    return "BTC" if text == "XBT" else text


def mask(text: object) -> str:
    return (text[:4] + "..." + text[-4:]) if isinstance(text, str) and len(text) > 10 else "?"


# ---------------------------------------------------------------- the key


def read_key(client: Kraken) -> tuple[str | None, dict, list]:
    """The key check, full signed path first; the short form only after a 401 (U-KR-2)."""
    tried = []
    for form, signed_path in (("FULL", CHECK_FULL), ("SHORT", CHECK_SHORT)):
        status, ans = client.signed_get(CHECK_FULL, signed_path)
        if status == 200 and isinstance(ans.get("permissions"), dict):
            return form, ans, tried
        tried.append((form, status, ans))
        if status != 401:
            break
    return None, {}, tried


def refused_fix(fixed: bool | None) -> str:
    if fixed is False:
        return ("run the check inside the trader container whose traffic leaves through the relay: this line is not"
                f" the fixed IP {FIXED_IP}, so a key bound to that address is refused here, as it should be")
    text = ("copy the API key and the private key again, in full; it must be a Kraken Derivatives (Futures) key"
            f" (a Spot key does not work here) whose IP restriction holds exactly {FIXED_IP}")
    if fixed is None:
        text += ", and run the check inside the trader container whose traffic leaves through the relay"
    return text


def cidr_blocks(check: dict) -> tuple[list[str], bool]:
    many, one = check.get("allowedCidrBlocks"), check.get("allowedCidrBlock")
    if isinstance(many, list):
        blocks = [b.strip() for b in many if isinstance(b, str) and b.strip()]
        if isinstance(one, str) and one.strip() and one.strip() not in blocks:
            blocks.append(one.strip())
        return blocks, True
    if isinstance(one, str) and one.strip():
        return [one.strip()], True
    return [], False


def judge_ip(report: Report, check: dict, fixed: bool | None) -> None:
    blocks, readable = cidr_blocks(check)
    if not readable:
        report.say("IP restriction: not shown by Kraken")
        report.problem("Kraken did not show which IP addresses may use this key, so the binding to the fixed IP is"
                       " not proven.", f"make sure the key's IP restriction is ON with exactly {FIXED_IP}, then send"
                       " this output to the lead")
        return
    if not blocks:
        report.say("IP restriction: OFF (any address may use the key)")
        report.problem("the key is not bound to the fixed IP; anyone holding it could use it from anywhere.",
                       f"turn the key's IP restriction ON with exactly {FIXED_IP} (if Kraken's key form has no IP"
                       " field, ask Kraken support for an IP-restricted key; never use an unbound key without"
                       " telling the lead)")
        return
    target = ipaddress.ip_address(FIXED_IP)
    exact, wide, others, anywhere = False, [], 0, []
    for block in blocks:
        try:
            net = ipaddress.ip_network(block, strict=False)
        except ValueError:
            others += 1
            continue
        if net.prefixlen == 0:
            anywhere.append(str(net))  # 0.0.0.0/0 or ::/0: every address, whatever else is listed
        elif target in net:
            if net.prefixlen == net.max_prefixlen:
                exact = True
            else:
                wide.append(str(net))
        else:
            others += 1
    if anywhere:
        report.say(f"IP restriction: OFF in effect (the list holds {', '.join(anywhere)}, which allows every address)")
        report.problem("the key is not bound to the fixed IP; anyone holding it could use it from anywhere.",
                       f"set the key's IP restriction to exactly {FIXED_IP} (and remove every other range)")
        return
    shown = ([f"{FIXED_IP}/32"] if exact else []) + wide
    extra = f"{others} other range{'s' if others != 1 else ''} (not shown)" if others else ""
    report.say("IP restriction: ON, " + ", ".join(shown + ([extra] if extra else [])))
    if wide:
        report.problem(f"the key allows a whole range around the fixed IP ({', '.join(wide)}).",
                       f"narrow the key's IP restriction to exactly {FIXED_IP}")
    elif not exact:
        report.problem("the key is bound to other addresses, not to the fixed IP.",
                       f"set the key's IP restriction to exactly {FIXED_IP} (and remove the others)")
    elif others:
        report.note(f"other addresses may use the key too; only {FIXED_IP} is needed, so removing them is safer.")
    elif fixed is False:
        report.problem(f"Kraken accepted the key from this line, which is not {FIXED_IP}, although the key allows only"
                       " that address: the IP restriction is not enforced.",
                       "do not connect this key yet; send this output to the lead")


def judge_key(report: Report, check: dict, form: str, fixed: bool | None) -> None:
    report.say(f"Signed path form that worked: {form} (please pass this line to the lead; it settles U-KR-2)")
    perms = check.get("permissions") if isinstance(check.get("permissions"), dict) else {}
    general, transfer = perms.get("general"), perms.get("transfer")
    report.say(f"General API: {LEVEL.get(general, clean(general) if general else 'not shown')}")
    if general != "FULL_ACCESS":
        report.problem("the bot needs General API 'Full Access' to trade (Read Only or No Access cannot place"
                       " orders).", f"delete this key in Kraken and {NEW_KEY}")
    report.say(f"Withdrawal API (Kraken calls it 'transfer' here): "
               f"{LEVEL.get(transfer, clean(transfer) if transfer else 'not shown')}")
    if transfer not in LEVEL:
        report.problem("Kraken did not show the Withdrawal API level, so 'No Access' is not proven.",
                       "make sure the key's Withdrawal API is 'No Access', then send this output to the lead")
    elif transfer != "NO_ACCESS":
        report.problem("the key can move money out of the account: delete it now.",
                       f"delete this key in Kraken and {NEW_KEY}")
    judge_ip(report, check, fixed)
    report.say(f"Account: {mask(check.get('accountUid'))}; key created {clean(check.get('createdAt') or '?', 40)};"
               " Kraken keys have no expiry date")


# ---------------------------------------------------------------- the account


def read_problem(report: Report, what: str, status: int, ans: dict, fixed: bool | None) -> str:
    """One PROBLEM line for a refused or failed read; returns the fix it gave."""
    err = error_text(ans)
    if is_nonce_error(ans):
        what = f"{what}: Kraken refused the request number (nonce) twice ({err})."
        fix = "this is harmless when the program already uses this key; wait a minute and run the check again"
    elif status == 0:
        what = f"{what}: Kraken could not be reached from this line ({err})."
        fix = "check the router's internet line and the relay, then run the check again"
    elif web_page(ans):
        what = f"{what}: Kraken's web shield (Cloudflare) answered instead of Kraken ({err})."
        fix = "wait ten minutes and run the check again; if it repeats, send this output to the lead"
    elif "accountInactive" in err or "invalidAccount" in err:
        what = f"{what}: the Kraken Derivatives account is not active ({err})."
        fix = ("finish the full verification on kraken.com, then in Kraken Pro open Derivatives (Futures) and accept"
               " its terms")
    elif is_refusal(status, ans):
        what = f"{what}: Kraken refused the key (HTTP {status} {err})."
        fix = refused_fix(fixed)
    else:
        what = f"{what} failed (HTTP {status} {err})."
        fix = "run the check again in a few minutes; if it repeats, send this output to the lead"
    report.problem(what, fix)
    return fix


def balances_of(account: object) -> dict:
    rows = account.get("balances") if isinstance(account, dict) else None
    return rows if isinstance(rows, dict) else {}


def judge_wallet(report: Report, accounts: dict) -> None:
    flex = accounts.get("flex") if isinstance(accounts.get("flex"), dict) else None
    cash = {coin(k): num(v) for k, v in balances_of(accounts.get("cash")).items() if num(v)}
    if cash:
        report.say("Futures cash wallet (the bot does not use it): "
                   + ", ".join(f"{c} {qty(v)}" for c, v in sorted(cash.items())))
    old = sorted(clean(name, 30) for name, acc in accounts.items()
                 if name not in ("cash", "flex") and any(num(v) for v in balances_of(acc).values()))
    if old:
        report.note(f"older single-collateral accounts hold funds ({', '.join(old)}); the bot uses only the"
                    " multi-collateral wallet.")
    if flex is None:
        report.problem("no multi-collateral wallet was found on this account.",
                       "in Kraken Pro open Derivatives (Futures), accept its terms, then transfer USDT from Spot"
                       " to Derivatives (the multi-collateral wallet)")
        return
    held: dict[str, float] = {}
    rows = flex.get("currencies") if isinstance(flex.get("currencies"), dict) else {}
    lines = []
    for name, row in sorted(rows.items()):
        if not isinstance(row, dict):
            continue
        amount = num(row.get("quantity"))
        if not amount:
            continue
        ccy = coin(name)
        held[ccy] = held.get(ccy, 0.0) + amount
        value, collateral = num(row.get("value")), num(row.get("collateral"))
        haircut = f", haircut {1 - collateral / value:.2%}" if value and collateral is not None else ""
        lines.append(f"  {ccy}: {qty(amount)} (worth {usd(value)} USD, usable as margin {usd(collateral)} USD{haircut})")
    collateral_value, equity = num(flex.get("collateralValue")), num(flex.get("marginEquity"))
    report.say(f"Multi-collateral wallet: worth {usd(num(flex.get('balanceValue')))} USD, usable as margin"
               f" {usd(collateral_value)} USD, margin equity {usd(equity)} USD, available"
               f" {usd(num(flex.get('availableMargin')))} USD")
    for line in lines:
        report.say(line)
    if collateral_value is not None and equity is not None:
        report.say(f"  The bot would size from {usd(min(collateral_value, equity))} USD (the smaller of the usable"
                   " margin and the margin equity)")
    bad = [c for c in held if c not in GOOD_COLLATERAL + ACCEPTED_COLLATERAL]
    if bad:
        report.problem(f"the multi-collateral wallet holds {', '.join(bad)}; the bot trades only with USDT or USD"
                       " collateral (other coins block Kraken trading).",
                       f"keep only USDT or USD in the Kraken derivatives wallet: move {', '.join(bad)} back to Spot"
                       " (or sell it) in Kraken Pro")
    if any(c in ACCEPTED_COLLATERAL for c in held):
        report.note("USDC is accepted by the bot, but the plan is USDT or USD; converting it is optional.")
    funded = (collateral_value or 0) > 0 or any(held.get(c, 0) > 0 for c in GOOD_COLLATERAL)
    if not funded:
        fix = "in Kraken Pro transfer USDT from Spot to Derivatives (the multi-collateral wallet); the plan is about 200"
        if cash:
            fix += "; your futures cash wallet has funds: move them into the multi-collateral wallet"
        report.problem("the multi-collateral wallet is empty.", fix)


def judge_pnl(report: Report, status: int, ans: dict) -> None:
    if not success(status, ans):
        report.say(f"PnL currency: not readable now (HTTP {status} {error_text(ans)}); the program reads it again"
                   " when the key is connected")
        return
    wide = ans.get("accountWidePnlCurrency")
    prefs = ans.get("preferences") if isinstance(ans.get("preferences"), list) else []
    others = [p for p in prefs if isinstance(p, dict) and p.get("pnlCurrency") != "USD"]
    if wide == "USD" and not others:
        report.say("PnL currency: USD on every market")
        return
    shown = ", ".join(f"{clean(p.get('symbol'), 30)} {clean(p.get('pnlCurrency'), 10)}" for p in others[:10])
    more = f" and {len(others) - 10} more" if len(others) > 10 else ""
    report.say(f"PnL currency: account-wide {clean(wide, 10) if wide else 'not shown'}"
               + (f"; markets not in USD: {shown}{more}" if others else ""))
    report.note(f"{PNL_NOTE}.")


def judge_leverage(report: Report, status: int, ans: dict) -> None:
    prefs = ans.get("leveragePreferences") if success(status, ans) else None
    if not isinstance(prefs, list):
        report.say(f"Leverage settings: not readable now (HTTP {status} {error_text(ans)})")
        return
    rows = [p for p in prefs if isinstance(p, dict)]
    shown = ", ".join(f"{clean(p.get('symbol'), 30)} {clean(p.get('maxLeverage'), 10)}x" for p in rows[:8])
    shown += ", ..." if len(rows) > 8 else ""
    report.say(f"Markets set to isolated with a max leverage: {len(rows)}" + (f" ({shown})" if rows else ""))
    report.say("  All others are cross; the bot sets isolated per coin itself before its first trade there.")


def judge_flat(report: Report, positions: tuple[int, dict], orders: tuple[int, dict]) -> None:
    pos = positions[1].get("openPositions") if success(*positions) else None
    ords = orders[1].get("openOrders") if success(*orders) else None
    if not isinstance(pos, list) or not isinstance(ords, list):
        report.say("Open positions and orders: not readable now")
        return
    symbols = sorted({clean(p.get("symbol"), 30) for p in pos if isinstance(p, dict)})
    report.say(f"Open positions: {len(pos)}" + (f" ({', '.join(symbols)})" if symbols else "")
               + f", open orders (stops included): {len(ords)}")
    if pos or ords:
        report.note("the bot starts on a flat account (and sets the PnL currency only while flat): close them in"
                    " Kraken Pro, or tell the lead.")


def judge_fees(report: Report, client: Kraken) -> None:
    status, ans = client.derivatives_get("/api/v3/feeschedules/volumes")
    volumes = ans.get("volumesByFeeSchedule") if success(status, ans) else None
    if not isinstance(volumes, dict):
        report.say(f"Fee schedule: not readable (HTTP {status} {error_text(ans)})")
    elif not volumes:
        report.say("Fee schedule: none listed for this account yet")
    else:
        status_list, listing = client.public_get(FEE_LIST_PATH)
        names = {}
        rows = listing.get("feeSchedules") if success(status_list, listing) else None
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and isinstance(row.get("uid"), str):
                tiers = row.get("tiers") if isinstance(row.get("tiers"), list) else []
                first = tiers[0] if tiers and isinstance(tiers[0], dict) else {}
                names[row["uid"]] = (clean(row.get("name") or "?", 50), num(first.get("makerFee")),
                                     num(first.get("takerFee")))
        report.say("Fee schedules on this account's volume list:")
        consumer = False
        for uid, volume in sorted(volumes.items(), key=lambda kv: -(num(kv[1]) or 0))[:10]:
            name, maker, taker = names.get(uid, (f"schedule {mask(uid)}", None, None))
            rates = (f"maker {maker:g} %, taker {taker:g} % at the first tier" if maker is not None
                     and taker is not None else "rates not shown")
            report.say(f"  {name}: {rates}; your 30-day volume {usd(num(volume))} USD")
            consumer |= bool(num(volume)) and taker is not None and taker > CONSUMER_TAKER_PCT
        if consumer:
            report.note("part of your volume is on the 0.25 % consumer schedule (the app's 'Perps' product); the"
                        " bot trades on the futures schedule (maker 0.02 %, taker 0.05 %).")
    report.say("  Kraken says these fee figures no longer show the fees really charged (since 2026-06-22); the bot"
               " learns the real rate from its first fill. Never trade through the app's 'Perps' product"
               " (0.25 % per side).")


# ---------------------------------------------------------------- the whole check


def run_check(client: Kraken, report: Report) -> int:
    report.section("This line")
    offset = client.sync_clock()
    if offset is None:
        report.say("Kraken's clock: not readable (the nonce uses this machine's clock)")
    else:
        report.say(f"Kraken's clock: this machine differs by about {round(offset, 1) + 0.0:+.1f} s (the nonce"
                   " follows Kraken's time, so this does not matter)")
        if abs(offset) > 5:
            report.note("this machine's clock is off; the router's NTP should correct it.")
    fixed = client.line_is_fixed_ip()
    report.say(f"Leaves the internet through the fixed IP {FIXED_IP}: "
               + {True: "yes (the relay)", False: "no (another address, not shown)", None: "could not tell"}[fixed])

    report.section("Kraken key")
    form, check, tried = read_key(client)
    if form:
        judge_key(report, check, form, fixed)
    else:
        for tried_form, status, ans in tried:
            report.say(f"Key check signed with the {tried_form} path form: HTTP {status} {error_text(ans)}")
        report.say("Signed path form that worked: neither")

    report.section("Kraken Derivatives account")
    status, acc = client.derivatives_get("/api/v3/accounts")
    accounts = acc.get("accounts") if success(status, acc) else None
    if not isinstance(accounts, dict):
        if form is None and is_refusal(status, acc):
            report.problem(f"Kraken refused the key (key check: HTTP {tried[-1][1] if tried else '?'}; account read:"
                           f" HTTP {status} {error_text(acc)}).", refused_fix(fixed))
        else:
            fix = read_problem(report, "the futures account read", status, acc, fixed)
            if form is None:
                report.problem("the key's permissions could not be read either.", fix)
        report.say("(the other account reads were skipped)")
        return report.finish()
    report.say("Futures account: reachable")
    if form is None:
        report.problem("the key works for the account, but Kraken's key check did not answer (neither signed path"
                       " form was accepted), so General API, Withdrawal API and the IP restriction are not proven.",
                       "do not connect this key yet; send this output to the lead")
    judge_wallet(report, accounts)
    judge_pnl(report, *client.derivatives_get("/api/v3/pnlpreferences"))
    judge_leverage(report, *client.derivatives_get("/api/v3/leveragepreferences"))
    judge_flat(report, client.derivatives_get("/api/v3/openpositions"), client.derivatives_get("/api/v3/openorders"))

    report.section("Fees")
    judge_fees(report, client)
    if client.nonce_resigned:
        report.say(f"\nKraken refused the nonce of {client.nonce_resigned} request(s) once; each went through when"
                   " signed again (harmless).")
    return report.finish()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--selftest"]:
        return selftest()
    if args:
        print(USAGE)
        return 2
    for line in HEADER:
        print(line)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = "".join(getpass.getpass("API key (public key): ").split())
            secret_text = getpass.getpass("Private key: ")
    except getpass.GetPassWarning:
        print("RESULT: stopped. This window cannot hide what you type; run the check in an interactive terminal"
              " (ssh -t).")
        return 2
    except (EOFError, KeyboardInterrupt):
        print("\nRESULT: stopped.")
        return 2
    if not key or not secret_text.strip():
        print("RESULT: stopped, a value is empty.")
        return 2
    secret = decode_private_key(secret_text)
    if secret is None:
        print("RESULT: stopped, the private key is not valid base64 (copy it again, all of it).")
        return 2
    report = Report(print, hide=(key, secret_text.strip(), "".join(secret_text.split())))
    try:
        return run_check(Kraken(key, secret), report)
    except KeyboardInterrupt:
        print("\nRESULT: stopped.")
        return 2
    except Exception as exc:  # noqa: BLE001 - never a traceback in his window; the type is enough for the lead
        print(f"\nRESULT: stopped by an unexpected answer ({type(exc).__name__}); send this output to the lead.")
        return 2


# ---------------------------------------------------------------- --selftest (offline, built-in sample answers)

SAMPLE_SECRET_B64 = "7zxMEF5p/Z8l2p2U7Ghv6x14Af+Fx+92tPgUdVQ748FOIrEoT9bgT+bTRfXc5pz8na+hL/QdrCVG7bh9KpT0eMTm"  # DOC
SAMPLE_KEY = "SelfTest" + "PublicKey+NotARealKey/0123456789abcdefghijklmnopqrstuvwxyzABCD"
SAMPLE_UID = "5d1e7c2a-0b4f-4e7d-9a35-2c8f1b6e9d40"


def sample_answers() -> dict:
    """Shapes from the official docs (Check v3 API key, Get wallets, PnL and leverage preferences, fee schedules)."""
    return {
        CHECK_FULL: {"apiKey": SAMPLE_KEY, "accountUid": SAMPLE_UID, "iiban": "AA08 N84G CPAR UN7A",
                     "createdAt": "2026-10-16T09:00:00Z", "permissions": {"general": "FULL_ACCESS",
                                                                          "transfer": "NO_ACCESS"},
                     "allowedCidrBlock": None, "allowedCidrBlocks": [f"{FIXED_IP}/32"]},
        "/api/v3/accounts": {"result": "success", "accounts": {
            "cash": {"type": "cashAccount", "balances": {"xbt": "0", "usdt": "0.00000000"}},
            "flex": {"type": "multiCollateralMarginAccount",
                     "currencies": {"USDT": {"quantity": 200.0, "value": 199.728, "collateral": 198.72936,
                                             "available": 200.0}},
                     "balanceValue": 199.728, "portfolioValue": 199.728, "collateralValue": 198.72936,
                     "initialMargin": 0, "initialMarginWithOrders": 0, "maintenanceMargin": 0, "pnl": 0,
                     "unrealizedFunding": 0, "totalUnrealized": 0, "totalUnrealizedAsMargin": 0,
                     "marginEquity": 198.72936, "availableMargin": 198.72936}}},
        "/api/v3/pnlpreferences": {"result": "success", "accountWidePnlCurrency": "USD", "preferences": []},
        "/api/v3/leveragepreferences": {"result": "success", "leveragePreferences": []},
        "/api/v3/openpositions": {"result": "success", "openPositions": []},
        "/api/v3/openorders": {"result": "success", "openOrders": []},
        "/api/v3/feeschedules/volumes": {"result": "success", "volumesByFeeSchedule": {
            "d46c2190-81e3-4370-a333-424f24387829": 0}},
        FEE_LIST_PATH: {"result": "success", "feeSchedules": [
            {"uid": "d46c2190-81e3-4370-a333-424f24387829", "name": "mainfees",
             "tiers": [{"makerFee": 0.02, "takerFee": 0.05, "usdVolume": 0}]}]},
        CLOCK_PATH: {"result": "success", "ticker": {"symbol": "PF_XBTUSD"}},
    }


class SampleKraken:
    """An in-memory futures.kraken.com for --selftest: checks every signature and answers from sample_answers()."""

    def __init__(self, forms=("FULL",), nonce_refusals=0, egress=FIXED_IP):
        self.answers = sample_answers()
        self.forms = set(forms)
        self.nonce_refusals = nonce_refusals
        self.egress = egress
        self.secret = base64.b64decode(SAMPLE_SECRET_B64)
        self.methods_ok = True
        self.nonces: list[int] = []
        self.t = 1792130400.0

    def wall(self) -> float:
        self.t += 0.01
        return self.t

    def pause(self, seconds: float) -> None:
        self.t += seconds

    def send(self, url: str, headers: dict, timeout: float) -> tuple[int, bytes]:
        if url == TRACE_URL:
            return 200, f"fl=1\nip={self.egress}\nts=1\n".encode()
        path = url[len(HOST):]
        stamp = dt.datetime.fromtimestamp(self.t, dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        if "APIKey" not in headers:
            return 200, json.dumps({**self.answers.get(path, {"result": "error", "error": "notFound"}),
                                    "serverTime": stamp}).encode()
        nonce = headers["Nonce"]
        self.nonces.append(int(nonce))
        if path == CHECK_FULL:
            signed = {f: p for f, p in (("FULL", CHECK_FULL), ("SHORT", CHECK_SHORT)) if f in self.forms}
            if not any(headers["Authent"] == authent("", nonce, p, self.secret) for p in signed.values()):
                return 401, b'{"error":"api_key_not_found","message":"API key not found","suberror":null}'
            return 200, json.dumps(self.answers[CHECK_FULL]).encode()
        inner = path.removeprefix("/derivatives")
        if not self.forms or headers["Authent"] != authent("", nonce, inner, self.secret):
            return 200, json.dumps({"result": "error", "error": "authenticationError", "serverTime": stamp}).encode()
        if inner == "/api/v3/accounts" and self.nonce_refusals:
            self.nonce_refusals -= 1
            return 200, json.dumps({"result": "error", "error": "nonceBelowThreshold", "serverTime": stamp}).encode()
        return 200, json.dumps({**self.answers[inner], "serverTime": stamp}).encode()


def _selftest_run(fake: SampleKraken) -> tuple[int, str]:
    lines: list[str] = []
    report = Report(lines.append, hide=(SAMPLE_KEY, SAMPLE_SECRET_B64))
    client = Kraken(SAMPLE_KEY, base64.b64decode(SAMPLE_SECRET_B64), send=fake.send, wall=fake.wall, pause=fake.pause)
    code = run_check(client, report)
    return code, "\n".join(lines)


def selftest() -> int:
    results: list[tuple[str, bool, str]] = []
    secret = base64.b64decode(SAMPLE_SECRET_B64)
    got = sign_challenge("c100b894-1729-464d-ace1-52dbce11db42", secret)
    want = "4JEpF3ix66GA2B+ooK128Ift4XQVtc137N9yeg4Kqsn9PI0Kpzbysl9M1IeCEdjg0zl00wkVqcsnG4bmnlMb3A=="
    results.append(("WebSocket challenge vector (DOC)", got == want, ""))
    chain = authent("symbol=PF_XBTUSD", "1415957147987", "/api/v3/orderbook", secret)
    same = sign_challenge("symbol=PF_XBTUSD1415957147987/api/v3/orderbook", secret)
    results.append(("Authent = the challenge chain over postData + nonce + endpointPath", chain == same, ""))
    results.append(("private key with its padding removed decodes the same",
                    decode_private_key(SAMPLE_SECRET_B64.rstrip("=") + "\n") == secret
                    and decode_private_key("not base64!") is None, ""))

    def case(name: str, fake: SampleKraken, want_code: int, must: tuple = (), must_not: tuple = ()) -> None:
        code, text = _selftest_run(fake)
        ok = (code == want_code and all(m in text for m in must) and not any(m in text for m in must_not)
              and SAMPLE_KEY not in text and SAMPLE_SECRET_B64.rstrip("=") not in text and SAMPLE_UID not in text
              and "AA08" not in text and fake.nonces == sorted(set(fake.nonces)))
        results.append((name, ok, text))

    case("a fitting key and account give READY", SampleKraken(), 0,
         ("Signed path form that worked: FULL", "General API: Full Access", "No Access", "USDT: 200",
          "RESULT: READY", "mainfees: maker 0.02 %, taker 0.05 %"), ("PROBLEM",))
    fake = SampleKraken()
    fake.answers["/api/v3/pnlpreferences"]["preferences"] = [{"symbol": "PF_XBTUSD", "pnlCurrency": "BTC"}]
    case("a PnL currency other than USD is a note, still READY", fake, 0, (PNL_NOTE, "RESULT: READY"), ("PROBLEM",))
    fake = SampleKraken()
    fake.answers[CHECK_FULL]["permissions"] = {"general": "READ_ONLY", "transfer": "FULL_ACCESS"}
    fake.answers[CHECK_FULL]["allowedCidrBlocks"] = []
    fake.answers["/api/v3/accounts"]["accounts"]["flex"]["currencies"]["XBT"] = {
        "quantity": 0.001, "value": 82.0, "collateral": 80.0, "available": 0.001}
    case("wrong permissions, no IP binding and BTC collateral give NOT READY", fake, 1,
         ("RESULT: NOT READY. Fix these 3 things", "General API 'Full Access'", "can move money out",
          "IP restriction: OFF", "holds BTC"), ("RESULT: READY",))
    case("the short signed path form is found and printed", SampleKraken(forms=("SHORT",)), 0,
         ("Signed path form that worked: SHORT", "RESULT: READY"))
    case("a refused key stops with the fix", SampleKraken(forms=()), 1,
         ("Signed path form that worked: neither", "Kraken refused the key", "RESULT: NOT READY"))
    case("one nonce refusal is signed again (harmless)", SampleKraken(nonce_refusals=1), 0,
         ("signed again (harmless)", "RESULT: READY"))
    case("two nonce refusals: NOT READY with the harmless note", SampleKraken(nonce_refusals=2), 1,
         ("nonce", "harmless"))
    case("accepted from another line while bound to the fixed IP only", SampleKraken(egress="192.0.2.7"), 1,
         ("IP restriction is not enforced",), ("192.0.2.7",))

    for name, ok, text in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        if not ok and text:
            print(text)
    failed = sum(1 for _, ok, _ in results if not ok)
    print(f"SELFTEST: {'PASS' if not failed else 'FAIL'} ({len(results) - failed} of {len(results)} checks passed;"
          " no network was used)")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
