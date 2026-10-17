"""kraken_key_check.py (RC-KR1, rebuilt to .cache/kr-design/PLAN.md 6.4 "RC-KR1 changes 1-10" after the round-2
completion of 2026-10-17) through the fake futures.kraken.com: signing, GET-only wire, the read order and signed path
forms per service (change 4), prompt and parse safety (change 5), the check key and the exact-set IP rule (change 3),
the PnL note (change 1), the header (change 2), the Unified Wallet WebSocket read (change 6), the line check over IPv4
and IPv6 (change 7), the account platform diagnostic (change 8), the one fee line (change 9), the PASTE-BACK block
(change 10), refusals and their fixes, the wallet, flatness, nonces, scrubbing and the built-in --selftest. Nothing
secret may ever reach stdout or stderr (CheckCase checks every run)."""

import base64
import contextlib
import hashlib
import io
import json
import re
import subprocess
import sys
import urllib.error
import warnings
from pathlib import Path
from unittest import mock

import kraken_key_check as kc
from tests.fakes import (ACCOUNT_UID, ACCOUNTS, BOOKING_UID, CHECK, CHECK_SHORT, FEE_PATHS, FIXED, HISTORY,
                         HISTORY_PATH, HISTORY_QUERY, HISTORY_SHORT, HOME_IP, HOME_V6, HOST, IIBAN, INSTRUMENTS, KEY,
                         LEVERAGE, LOG_ID, ORDERS, PNL, POSITIONS, SECRET_B64, SECRET_RAW, TICKER, TRACE, TRACE_PATH,
                         WS_CHALLENGE, CheckCase, expected_authent, expected_challenge_signature)

SCRIPT_PATH = Path(kc.__file__)
SCRIPT = SCRIPT_PATH.read_text(encoding="utf-8")
REAL_TRANSPORT = kc.transport  # CheckCase patches kc.transport with the fake
REAL_WS_CONNECT = kc.ws_connect
REAL_INTERACTIVE = kc.interactive
READY_TEXT = ("READY. The account and the IP binding fit the bot. Delete this key in Kraken now. Make the trading key"
              " (General API Full Access, Withdrawal API No Access, IP 84.8.101.215 alone) only when the safe-box page"
              " says Kraken is ready to connect, and paste it straight into that page.")
REMOVE_FIX = "remove the other addresses; the key's IP restriction must hold 84.8.101.215 alone"
UNBOUND_FIX = ("turn the key's IP restriction ON with 84.8.101.215 alone; if Kraken's form has no IP field, ask Kraken"
               " support (Q-KR12); there is no unbound option; delete this key now")
EDGE = "Kraken's network edge refused this IP for a while; the key is not at fault; try again in 10 minutes"
U_KR_2 = "key and IP accepted; the key-check endpoint's signing form is unknown, tell the lead (U-KR-2)"
FEE_LINE = "Kraken says its old fee figures are no longer accurate; the first drill fill (D6) shows the real fee"
IPV6_LINE = "this line reaches Kraken over IPv6; a key bound to 84.8.101.215 will be refused there"
UW_CONFIRM = ("confirm in Kraken Pro, Settings > Account > Trading platform, that it is off; the program checks it"
              " again at connect")
UW_ARABIC = ("الحساب على المحفظة الموحدة (Unified Wallet): أغلق كل مراكز وأوامر العقود، ثم أوقفها من الإعدادات > الحساب"
             " > منصة التداول، ثم حوّل الرصيد يدوياً إلى محفظة العقود متعددة الضمانات")
PAYWARD_ONLY = ("PF_EURUSD", "PF_GBPUSD", "PF_CHFUSD", "PF_ANTHROPICXUSD", "PF_OPENAIXUSD", "PF_OURAXUSD",
                "PF_MOONSHOTXUSD")


class Signing(CheckCase):
    def test_doc_websocket_challenge_vector(self):
        secret = base64.b64decode(kc.SAMPLE_SECRET_B64)
        self.assertEqual(kc.sign_challenge("c100b894-1729-464d-ace1-52dbce11db42", secret),
                         "4JEpF3ix66GA2B+ooK128Ift4XQVtc137N9yeg4Kqsn9PI0Kpzbysl9M1IeCEdjg0zl00wkVqcsnG4bmnlMb3A==")

    def test_authent_is_the_doc_recipe(self):
        self.assertEqual(kc.authent("symbol=PF_XBTUSD", "1415957147987", "/api/v3/orderbook", SECRET_RAW),
                         expected_authent("1415957147987", "/api/v3/orderbook", post_data="symbol=PF_XBTUSD"))

    def test_derivatives_reads_sign_the_path_without_derivatives(self):
        code, _ = self.run_main()
        self.assertEqual(code, 0)
        derivatives = [(u, h) for u, h in self.kraken.signed_calls() if "/derivatives/" in u]
        self.assertEqual(len(derivatives), 6)  # accounts, pnl, leverage, positions, orders, trading/instruments
        for url, headers in derivatives:
            path = url[len(HOST):]
            self.assertEqual(headers["Authent"], expected_authent(headers["Nonce"], path.removeprefix("/derivatives")))
            self.assertNotEqual(headers["Authent"], expected_authent(headers["Nonce"], path))
            self.assertEqual(headers["APIKey"], KEY)

    def test_private_key_survives_copy_whitespace_and_lost_padding(self):
        pasted = "  " + SECRET_B64.rstrip("=")[:40] + "\n" + SECRET_B64.rstrip("=")[40:] + " "
        code, text = self.run_main(secret=pasted)
        self.assertEqual(code, 0, text)

    def test_decode_private_key_refuses_what_is_not_a_private_key(self):
        for bad in ("", "   ", "abc", "!!!!not-base64!!!!", base64.b64encode(b"short").decode(), "A" * 85):
            self.assertIsNone(kc.decode_private_key(bad), bad)
        self.assertEqual(kc.decode_private_key(SECRET_B64), SECRET_RAW)


class Wire(CheckCase):
    def test_transport_sends_a_get_without_body(self):
        seen = {}

        class Response:
            status = 200

            def read(self):
                return b'{"result":"success"}'

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def fake_urlopen(request, timeout):
            seen["method"], seen["data"], seen["timeout"] = request.get_method(), request.data, timeout
            return Response()

        with mock.patch.object(kc.urllib.request, "urlopen", fake_urlopen):
            status, body = REAL_TRANSPORT(HOST + "/derivatives/api/v3/accounts", {"APIKey": "x"}, 20)
        self.assertEqual((status, body), (200, b'{"result":"success"}'))
        self.assertEqual((seen["method"], seen["data"], seen["timeout"]), ("GET", None, 20))

    def test_transport_turns_http_and_network_errors_into_answers(self):
        def http_error(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"x"}'))

        def no_route(request, timeout):
            raise urllib.error.URLError("[Errno 113] No route to host")

        def timed_out(request, timeout):
            raise TimeoutError("timed out")

        with mock.patch.object(kc.urllib.request, "urlopen", http_error):
            self.assertEqual(REAL_TRANSPORT(HOST + "/x", {}, 5), (401, b'{"error":"x"}'))
        with mock.patch.object(kc.urllib.request, "urlopen", no_route):
            status, body = REAL_TRANSPORT(HOST + "/x", {}, 5)
            self.assertEqual(status, 0)
            self.assertIn(b"network: [Errno 113] No route to host", body)
        with mock.patch.object(kc.urllib.request, "urlopen", timed_out):
            self.assertEqual(REAL_TRANSPORT(HOST + "/x", {}, 5)[0], 0)

    def test_every_request_is_a_get_to_kraken_or_the_trace_and_few(self):
        code, _ = self.run_main()
        self.assertEqual(code, 0)
        for url, _headers in self.kraken.calls:
            self.assertTrue(url.startswith(HOST + "/"), url)  # Kraken's host only, the trace included
        trace_calls = [h for u, h in self.kraken.calls if u == TRACE]
        self.assertEqual(len(trace_calls), 1)
        self.assertFalse({"APIKey", "Authent", "Nonce"} & set(trace_calls[0]))
        # accounts, check, pnl, leverage, positions, orders, account-log, trading/instruments
        self.assertEqual(len(self.kraken.signed_calls()), 8)
        self.assertEqual(sorted(self.kraken.paths_called()),
                         sorted([TICKER, TRACE_PATH, ACCOUNTS, CHECK, PNL, LEVERAGE, POSITIONS, ORDERS, HISTORY,
                                 INSTRUMENTS]))
        self.assertEqual(self.kraken.ws_sessions, 1)

    def test_the_source_has_one_urlopen_and_no_write_method(self):
        self.assertEqual(SCRIPT.count("urlopen("), 1)
        self.assertEqual(re.findall(r'method\s*=\s*"([A-Z]+)"', SCRIPT), ["GET"])
        for word in ("sendorder", "cancelorder", "editorder", "withdrawal", "transfer?", "pnlpreferences?",
                     "leveragepreferences?"):
            self.assertNotIn(f'"/api/v3/{word}', SCRIPT)
        self.assertNotIn("open(", SCRIPT.replace("urlopen(", ""))  # nothing is written or stored
        self.assertNotIn('"PUT"', SCRIPT)
        self.assertNotIn('"POST"', SCRIPT)

    def test_nothing_is_stored(self):
        with mock.patch("builtins.open", side_effect=AssertionError("a file was opened")):
            code, _ = self.run_main()
        self.assertEqual(code, 0)

    def test_error_shapes(self):
        self.assertEqual(kc.error_text({"result": "error", "error": "invalidArgument: symbol"}),
                         "invalidArgument: symbol")
        self.assertEqual(kc.error_text({"status": "NOT_FOUND", "result": "error",
                                        "errors": [{"code": 0, "message": "404 NOT_FOUND"}]}),
                         "code 0: 404 NOT_FOUND")
        self.assertEqual(kc.error_text({"status": "NOT_FOUND"}), "NOT_FOUND")
        self.assertEqual(kc.error_text({"error": "api_key_not_found", "message": "API key not found",
                                        "suberror": None}), "api_key_not_found (API key not found)")
        self.assertEqual(kc.error_text({}), "no error text")
        self.assertEqual(kc.error_text({"result": "error", "errors": ["nonceBelowThreshold"]}), "nonceBelowThreshold")
        self.assertEqual(kc.error_text({"result": "error", "error": "apiLimitExceeded",
                                        "errors": ["apiLimitExceeded"]}), "apiLimitExceeded")
        self.assertTrue(kc.is_nonce_error({"result": "error", "errors": ["nonceDuplicate"]}))


class ParseSafety(CheckCase):
    """Change 5: a non-JSON or non-object body becomes {"result": "error", "error": "HTTP <status>, not JSON"}."""

    def test_non_json_and_non_object_bodies_are_one_error_shape(self):
        for status, body in ((400, b"Invalid resolution"), (200, b"[1, 2]"), (200, b'"text"'), (502, b""),
                             (200, b"null"), (503, b"<html><body>Attention</body></html>"), (200, b"\xff\xfe")):
            ans = kc.answer_of(status, body)
            self.assertEqual(ans["result"], "error", body)
            self.assertEqual(ans["error"], f"HTTP {status}, not JSON", body)

    def test_a_json_object_passes_through_and_no_answer_is_a_network_error(self):
        self.assertEqual(kc.answer_of(200, b'{"result":"success","x":1}'), {"result": "success", "x": 1})
        self.assertEqual(kc.answer_of(0, b"network: down"), {"result": "error", "error": "network: down"})
        self.assertEqual(kc.answer_of(0, b""), {"result": "error", "error": "network: no answer"})

    def test_a_server_text_body_is_never_echoed(self):
        self.kraken.queue[ACCOUNTS] = [(500, b"Internal oops " + KEY.encode())]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("HTTP 500, not JSON", text)
        self.assertNotIn("Internal oops", text)

    def test_an_odd_body_on_every_read_never_crashes(self):
        for path in (CHECK, PNL, LEVERAGE, POSITIONS, ORDERS, HISTORY, INSTRUMENTS):
            self.kraken.queue[path] = [(200, b"[]")]
        code, text = self.run_main()
        self.assertIn(code, (0, 1))
        self.assertIn("RESULT:", text)
        self.assertIn(kc.PASTE_HEAD, text)


class Ready(CheckCase):
    def test_a_fitting_check_key_and_account_are_ready(self):
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        for want in ("auth: FULL", "history: FULL", "General API: Read Only",
                     "Withdrawal API (Kraken calls it 'transfer' here): No Access",
                     f"IP restriction: ON, {FIXED}/32 alone", "Account: 8f3c...5a6b", "Futures account: reachable",
                     "usable as margin 198.73 USD", "USDT: 200 (worth 199.73 USD", "haircut 0.50%",
                     "The bot would size from 198.73 USD", "PnL currency: USD on every market",
                     "Open positions: 0, open orders (stops included): 0", "Unified Wallet: off (top level)",
                     f"Leaves the internet through the fixed IP {FIXED}: yes (the relay)", "RESULT: " + READY_TEXT):
            self.assertIn(want, text)
        self.assertEqual(self.problems(text), [])
        self.assertEqual(self.prompts, ["API key (public key): ", "Private key: "])
        self.assertEqual(self.stderr, "")

    def test_the_header_keeps_run_alone_and_drops_the_nonce_note(self):
        _, text = self.run_main()
        head = text.split("--- This line ---")[0]
        self.assertIn("Run it alone in its own window", head)
        self.assertIn("read-only", head)
        self.assertIn("check key", head)
        for gone in ("nonce refusal", "before connecting the key in the portal", "harmless"):
            self.assertNotIn(gone, head)
            self.assertNotIn(gone, kc.__doc__)
        self.assertFalse(hasattr(kc, "NONCE_NOTE"))
        self.assertIn("alone in its own window", kc.__doc__.lower())

    def test_the_ready_text_never_says_keep(self):
        self.assertEqual(kc.READY_LINE, READY_TEXT)
        self.assertNotIn("Keep", kc.READY_LINE)
        for general in ("READ_ONLY", "FULL_ACCESS"):
            self.kraken.answers[CHECK]["permissions"]["general"] = general
            code, text = self.run_main()
            self.assertEqual(code, 0, text)
            self.assertIn("RESULT: " + READY_TEXT, text)
            self.assertNotIn("Keep", text)
        self.assertNotIn("Keep the key", SCRIPT)


class ReadOrder(CheckCase):
    """Change 4: accounts first; v3/check FULL, SHORT, then no Nonce header; account-log FULL then SHORT."""

    def check_calls(self):
        return [h for u, h in self.kraken.signed_calls() if u == HOST + CHECK]

    def history_calls(self):
        return [h for u, h in self.kraken.signed_calls() if u == HOST + HISTORY]

    def test_the_accounts_read_is_the_first_signed_request(self):
        self.run_main()
        signed = [u for u, _ in self.kraken.signed_calls()]
        self.assertEqual(signed[0], HOST + ACCOUNTS)
        self.assertEqual(signed[1], HOST + CHECK)

    def test_full_form_success_tries_nothing_else(self):
        self.run_main()
        calls = self.check_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["Authent"], expected_authent(calls[0]["Nonce"], CHECK))

    def test_short_form_is_tried_after_a_401_and_printed(self):
        self.kraken.forms = {"SHORT"}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        calls = self.check_calls()
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1]["Authent"], expected_authent(calls[1]["Nonce"], CHECK_SHORT))
        self.assertIn("auth: SHORT", text)
        self.assertIn("auth SHORT", self.paste_value(text, "signed path forms"))

    def test_the_third_form_has_no_nonce_header(self):
        self.kraken.forms = {"NONONCE"}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        calls = self.check_calls()
        self.assertEqual(len(calls), 3)
        self.assertIn("Nonce", calls[0])
        self.assertIn("Nonce", calls[1])
        self.assertNotIn("Nonce", calls[2])
        self.assertEqual(calls[2]["Authent"], expected_authent("", CHECK))
        self.assertIn("auth: NONONCE", text)

    def test_every_check_form_401_with_accounts_200_is_the_u_kr_2_line(self):
        self.kraken.forms = set()
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.check_calls()), 3)
        self.assertIn("auth: none", text)
        self.assertIn(U_KR_2, text)
        self.assertEqual(len(self.problems(text)), 1)
        self.assertIn(U_KR_2, self.problems(text)[0])
        self.assertNotIn("Kraken refused the key", text)  # not a key problem
        self.assertIn("Futures account: reachable", text)
        self.assertEqual(self.paste_value(text, "RESULT"), "NOT READY (1 problem)")

    def test_a_failure_other_than_401_does_not_try_another_form(self):
        for status, body in ((500, b"Server Error"), (200, {"error": "odd", "message": "no", "suberror": None})):
            self.kraken.calls.clear()
            self.kraken.queue[CHECK] = [(status, body)]
            code, text = self.run_main()
            self.assertEqual(code, 1)
            self.assertEqual(len(self.check_calls()), 1, status)
            self.assertIn("auth: none", text)
            self.assertNotIn(U_KR_2, text)
            self.assertIn("not proven", text)

    def test_an_answer_without_permissions_is_not_a_pass(self):
        del self.kraken.answers[CHECK]["permissions"]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("auth: none", text)

    def test_history_full_form_is_signed_over_the_query(self):
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        calls = self.history_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["Authent"], expected_authent(calls[0]["Nonce"], HISTORY_PATH, HISTORY_QUERY))
        self.assertEqual(self.paste_value(text, "signed path forms"), "auth FULL; history FULL")

    def test_history_short_form_after_a_refusal(self):
        self.kraken.history_forms = {"SHORT"}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        calls = self.history_calls()
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1]["Authent"], expected_authent(calls[1]["Nonce"], HISTORY_SHORT, HISTORY_QUERY))
        self.assertIn("history: SHORT", text)
        self.assertEqual(self.paste_value(text, "signed path forms"), "auth FULL; history SHORT")

    def test_history_none_never_blocks(self):
        self.kraken.history_forms = set()
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.history_calls()), 2)
        self.assertIn("history: none", text)
        self.assertEqual(self.paste_value(text, "signed path forms"), "auth FULL; history none")
        self.assertEqual(self.paste_value(text, "account-log info / margin_account"), "not read")

    def test_history_other_failure_tries_no_second_form(self):
        self.kraken.queue[HISTORY] = [(500, b"oops")]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.history_calls()), 1)
        self.assertIn("history: none", text)

    def test_account_log_rows_print_info_and_margin_account_only(self):
        logs = self.kraken.answers[HISTORY_PATH]["logs"]
        logs.append({**logs[0], "id": LOG_ID + 1, "info": "futures trade", "margin_account": "f-xbt:usd",
                     "realized_pnl": 12.345, "fee": 0.6789})
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("info: cross-exchange transfer; margin_account: flex", text)
        self.assertIn("info: futures trade; margin_account: f-xbt:usd", text)
        self.assertEqual(self.paste_value(text, "account-log info / margin_account"),
                         "cross-exchange transfer / flex; futures trade / f-xbt:usd")
        section = text.split("--- Account log", 1)[1].split("---", 2)[1]
        for value in (str(LOG_ID), str(LOG_ID + 1), BOOKING_UID, "12.345", "0.6789", "200", "usdt", "USDT"):
            self.assertNotIn(value, section)

    def test_account_log_with_no_rows_and_odd_rows(self):
        self.kraken.answers[HISTORY_PATH]["logs"] = []
        _, text = self.run_main()
        self.assertEqual(self.paste_value(text, "account-log info / margin_account"), "none")
        self.kraken.answers[HISTORY_PATH]["logs"] = ["x", {"info": None}, {}]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.paste_value(text, "account-log info / margin_account"), "? / ?; ? / ?")

    def test_at_most_25_account_log_rows(self):
        row = self.kraken.answers[HISTORY_PATH]["logs"][0]
        self.kraken.answers[HISTORY_PATH]["logs"] = [dict(row, info=f"info{i}") for i in range(30)]
        _, text = self.run_main()
        value = self.paste_value(text, "account-log info / margin_account")
        self.assertEqual(value.count(" / "), 25)
        self.assertIn("info24 /", value)
        self.assertNotIn("info25", value)


class Refusal(CheckCase):
    def test_refused_on_another_line_says_run_it_through_the_relay(self):
        self.kraken.key_valid, self.kraken.egress = False, HOME_IP
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("this line is not the fixed IP", text)
        self.assertIn("HTTP 401 api_key_not_found (API key not found)", text)
        self.assertEqual(len(self.fixes(text)), 1)
        self.assertTrue(self.fixes(text)[0].startswith("run the check inside the trader container"))
        self.assertNotIn(PNL, self.kraken.paths_called())  # stopped after the account and key reads
        self.assertEqual(self.kraken.ws_sessions, 0)
        self.assertIn(kc.PASTE_HEAD, text)
        self.assertEqual(self.paste_value(text, "IP binding"), "not shown; line check: other IPv4")

    def test_refused_on_the_fixed_line_says_copy_the_key_again(self):
        self.kraken.key_valid = False
        code, text = self.run_main()
        self.assertEqual(code, 1)
        fix = self.fixes(text)[0]
        self.assertTrue(fix.startswith("copy the API key and the private key again"), fix)
        self.assertNotIn("run the check inside", fix)
        self.assertIn("84.8.101.215 alone", fix)

    def test_refused_when_the_line_is_unknown_gives_both_hints(self):
        self.kraken.key_valid, self.kraken.egress = False, None
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("could not tell", text)
        self.assertIn("copy the API key", self.fixes(text)[0])
        self.assertIn("run the check inside the trader container", self.fixes(text)[0])

    def test_a_wrong_private_key_is_refused(self):
        other = base64.b64encode(bytes(64)).decode()
        code, text = self.run_main(secret=other)
        self.assertEqual(code, 1)
        self.assertIn("Kraken refused the key", text)

    def test_no_network_is_not_ready_without_a_traceback(self):
        self.kraken.down = True
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("Kraken could not be reached from this line", text)
        self.assertIn("Kraken's clock: not readable", text)
        self.assertEqual(len(self.fixes(text)), 1)

    def test_403_and_429_are_the_network_edge_not_the_key(self):
        page = b"<!DOCTYPE html><html><title>Attention Required!</title></html>"
        for status, body in ((403, page), (429, page), (403, {"error": "forbidden"}), (429, b"error code: 1015")):
            self.kraken.queue[ACCOUNTS] = [(status, body)]
            code, text = self.run_main()
            self.assertEqual(code, 1, status)
            self.assertIn(EDGE, text)
            self.assertNotIn("Kraken refused the key", text)
            self.assertEqual(len(self.fixes(text)), 1, text)

    def test_403_on_the_key_check_alone_is_the_edge_line(self):
        self.kraken.queue[CHECK] = [(403, {"error": "forbidden", "message": "no", "suberror": None})]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertEqual(len([h for u, h in self.kraken.signed_calls() if u == HOST + CHECK]), 1)
        self.assertIn(EDGE, text)
        self.assertNotIn(U_KR_2, text)

    def test_403_on_both_reads_is_one_edge_step(self):
        page = b"<!DOCTYPE html><html><title>Attention Required!</title></html>"
        self.kraken.queue[CHECK] = [(403, page)]
        self.kraken.queue[ACCOUNTS] = [(403, page)]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn(EDGE, text)
        self.assertNotIn("Kraken refused the key", text)
        self.assertEqual(len(self.fixes(text)), 1)

    def test_403_that_says_authentication_error_is_still_the_edge(self):
        body = {"result": "error", "error": "authenticationError"}
        self.kraken.queue[CHECK] = [(403, body)]
        self.kraken.queue[ACCOUNTS] = [(403, body)]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn(EDGE, text)
        self.assertNotIn("Kraken refused the key", text)

    def test_refused_on_an_ipv6_line_says_run_it_through_the_relay(self):
        self.kraken.key_valid, self.kraken.egress = False, HOME_V6
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn(IPV6_LINE, text)
        self.assertTrue(any(f.startswith("run the check inside the trader container") for f in self.fixes(text)))

    def test_a_cloudflare_page_with_another_status_is_the_web_shield(self):
        self.kraken.queue[ACCOUNTS] = [(503, b"<!DOCTYPE html><html><title>Just a moment</title></html>")]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("web shield (Cloudflare)", text)
        self.assertTrue(self.fixes(text)[0].startswith("wait ten minutes"), self.fixes(text))

    def test_an_inactive_account_says_open_derivatives(self):
        self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": "accountInactive"})]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("open Derivatives (Futures) and accept its terms", self.fixes(text)[0])


class Permissions(CheckCase):
    """Change 3: General API Read Only or Full Access passes; No Access fails; Withdrawal API must be No Access."""

    def perms(self, general, transfer):
        self.kraken.answers[CHECK]["permissions"] = {"general": general, "transfer": transfer}
        return self.run_main()

    def test_read_only_passes_and_no_access_fails(self):
        code, text = self.perms("READ_ONLY", "NO_ACCESS")
        self.assertEqual(code, 0, text)
        self.assertIn("General API: Read Only", text)
        self.assertIn("NOTE: this is a check key; the trading key is made at connect time.", text)
        code, text = self.perms("NO_ACCESS", "NO_ACCESS")
        self.assertEqual(code, 1)
        self.assertIn("General API: No Access", text)
        self.assertIn("General API", self.problems(text)[0])
        self.assertEqual(self.fixes(text), [f"delete this key in Kraken and {kc.NEW_KEY}"])

    def test_full_access_passes_without_the_check_key_note(self):
        code, text = self.perms("FULL_ACCESS", "NO_ACCESS")
        self.assertEqual(code, 0, text)
        self.assertIn("General API: Full Access", text)
        self.assertNotIn("this is a check key", text)
        self.assertIn("Delete this key in Kraken now", text)

    def test_new_key_names_the_check_key_settings(self):
        self.assertIn("General API 'Read Only'", kc.NEW_KEY)
        self.assertIn("Withdrawal API 'No Access'", kc.NEW_KEY)
        self.assertIn("84.8.101.215 alone", kc.NEW_KEY)
        self.assertIn("check key", kc.NEW_KEY)
        self.assertNotIn("Full Access", kc.NEW_KEY)

    def test_withdrawal_must_be_no_access(self):
        for level in ("READ_ONLY", "FULL_ACCESS"):
            code, text = self.perms("READ_ONLY", level)
            self.assertEqual(code, 1)
            self.assertIn("can move money out of the account: delete it now", text)

    def test_both_wrong_give_one_fix_step(self):
        code, text = self.perms("NO_ACCESS", "FULL_ACCESS")
        self.assertEqual(code, 1)
        self.assertEqual(len(self.problems(text)), 2)
        self.assertEqual(len(self.fixes(text)), 1)
        self.assertEqual(self.paste_value(text, "RESULT"), "NOT READY (2 problems)")

    def test_an_unknown_or_missing_level_is_never_a_pass(self):
        code, text = self.perms("SUPER_ACCESS", None)
        self.assertEqual(code, 1)
        self.assertIn("General API: SUPER_ACCESS", text)
        self.assertIn("Withdrawal API (Kraken calls it 'transfer' here): not shown", text)
        self.assertIn("'No Access' is not proven", text)
        self.assertEqual(self.paste_value(text, "key levels"), "General API SUPER_ACCESS; Withdrawal API not shown")
        code, text = self.perms(None, "NO_ACCESS")
        self.assertEqual(code, 1)
        self.assertIn("General API: not shown", text)


class IpRestriction(CheckCase):
    """Change 3: READY only when allowedCidrBlocks is exactly {84.8.101.215/32} and the legacy field null or same."""

    def blocks(self, blocks, *, legacy=None, drop_list=False):
        check = self.kraken.answers[CHECK]
        check["allowedCidrBlocks"] = blocks
        check["allowedCidrBlock"] = legacy
        if drop_list:
            del check["allowedCidrBlocks"]
        return self.run_main()

    def verdict(self, text):
        return self.paste_value(text, "IP binding").split(";")[0]

    def test_exactly_the_fixed_ip_passes_with_or_without_the_suffix(self):
        for blocks, legacy in (([f"{FIXED}/32"], None), ([FIXED], None), ([f" {FIXED}/32 "], None),
                               ([f"{FIXED}/32"], f"{FIXED}/32"), ([f"{FIXED}/32"], FIXED),
                               ([f"{FIXED}/32", FIXED], None)):
            code, text = self.blocks(blocks, legacy=legacy)
            self.assertEqual(code, 0, (blocks, legacy, text))
            self.assertEqual(self.verdict(text), "exact")

    def test_the_legacy_single_field_is_read_when_the_list_is_missing(self):
        code, text = self.blocks(None, legacy=f"{FIXED}/32", drop_list=True)
        self.assertEqual(code, 1, text)
        self.assertEqual(self.verdict(text), "not shown")

    def test_an_empty_list_with_the_legacy_fixed_ip_is_not_ready(self):
        code, text = self.blocks([], legacy=f"{FIXED}/32")
        self.assertEqual(code, 1, text)
        self.assertNotEqual(self.verdict(text), "exact")

    def test_no_restriction_is_unbound(self):
        code, text = self.blocks([])
        self.assertEqual(code, 1)
        self.assertIn("IP restriction: OFF", text)
        self.assertEqual(self.fixes(text), [UNBOUND_FIX])
        self.assertEqual(self.verdict(text), "unbound")

    def test_an_unreadable_restriction_is_not_shown(self):
        for blocks in (None, "84.8.101.215/32", 7):
            code, text = self.blocks(blocks, drop_list=blocks is None)
            self.assertEqual(code, 1, blocks)
            self.assertIn("IP restriction: not shown by Kraken", text)
            self.assertEqual(self.verdict(text), "not shown")

    def test_a_wide_range_around_the_fixed_ip_is_not_ready(self):
        code, text = self.blocks(["84.8.101.0/24"])
        self.assertEqual(code, 1)
        self.assertEqual(self.fixes(text), [REMOVE_FIX])
        self.assertEqual(self.verdict(text), "other ranges")

    def test_other_addresses_only_are_not_ready_and_not_printed(self):
        code, text = self.blocks([f"{HOME_IP}/32"])
        self.assertEqual(code, 1)
        self.assertIn("1 other range (not shown)", text)
        self.assertEqual(self.fixes(text), [REMOVE_FIX])

    def test_a_wide_range_beside_the_exact_ip_is_not_ready(self):
        for wide in ("84.8.0.0/16", "128.0.0.0/1"):
            code, text = self.blocks([f"{FIXED}/32", wide])
            self.assertEqual(code, 1, wide)
            self.assertIn(f"IP restriction: ON, {FIXED}/32 and 1 other range (not shown)", text)
            self.assertEqual(self.fixes(text), [REMOVE_FIX])

    def test_an_every_address_range_is_off_even_beside_the_exact_ip(self):
        for blocks in ([f"{FIXED}/32", "0.0.0.0/0"], ["0.0.0.0/0", "::/0"], [f"{FIXED}/32", "::/0"]):
            code, text = self.blocks(blocks)
            self.assertEqual(code, 1, blocks)
            self.assertIn("IP restriction: OFF in effect", text)
            self.assertIn("anyone holding it could use it from anywhere", self.problems(text)[0])
            self.assertEqual(self.fixes(text), [REMOVE_FIX])
            self.assertEqual(self.verdict(text), "other ranges")

    def test_the_legacy_single_field_is_joined_to_the_list(self):
        code, text = self.blocks([f"{FIXED}/32"], legacy=f"{HOME_IP}/32")
        self.assertEqual(code, 1, text)
        self.assertIn(f"IP restriction: ON, {FIXED}/32 and 1 other range (not shown)", text)
        self.assertEqual(self.fixes(text), [REMOVE_FIX])
        code, text = self.blocks([f"{HOME_IP}/32"], legacy=f"{FIXED}/32")
        self.assertEqual(code, 1, text)
        self.assertIn(f"IP restriction: ON, {FIXED}/32 and 1 other range (not shown)", text)

    def test_an_unparsable_legacy_value_is_not_ready(self):
        code, text = self.blocks([f"{FIXED}/32"], legacy="not-a-cidr")
        self.assertEqual(code, 1, text)
        self.assertEqual(self.verdict(text), "other ranges")

    def test_extra_ranges_beside_the_fixed_ip_are_not_ready(self):
        code, text = self.blocks([f"{FIXED}/32", f"{HOME_IP}/32", "not-a-cidr", "2001:db8::/32"])
        self.assertEqual(code, 1, text)
        self.assertIn("3 other ranges (not shown)", text)
        self.assertNotIn("other addresses may use the key too", text)
        self.assertEqual(self.fixes(text), [REMOVE_FIX])
        self.assertNotIn("other addresses may use the key too", SCRIPT)

    def test_one_ipv6_block_or_one_unparsable_entry_alone_beside_the_fixed_ip(self):
        for extra in ("2001:db8::/32", "garbage", 17, f"{HOME_V6}/128"):
            code, text = self.blocks([f"{FIXED}/32", extra])
            self.assertEqual(code, 1, extra)
            self.assertEqual(self.fixes(text), [REMOVE_FIX], extra)

    def test_accepted_from_another_line_while_bound_only_to_the_fixed_ip(self):
        self.kraken.egress = HOME_IP
        code, text = self.blocks([f"{FIXED}/32"])
        self.assertEqual(code, 1)
        self.assertIn("the IP restriction is not enforced", text)

    def test_accepted_from_another_line_that_the_key_also_allows_is_fine(self):
        # name kept from the built suite; the exact-set rule now makes the extra range NOT READY
        self.kraken.egress = HOME_IP
        code, text = self.blocks([f"{FIXED}/32", f"{HOME_IP}/32"])
        self.assertEqual(code, 1, text)
        self.assertIn(REMOVE_FIX, self.fixes(text))


class LineCheck(CheckCase):
    """Change 7: Kraken's own trace; an IPv6 answer is NOT READY; the address is never printed."""

    def test_the_fixed_ipv4_line(self):
        _, text = self.run_main()
        self.assertEqual(self.paste_value(text, "IP binding"), "exact; line check: fixed IPv4")

    def test_an_ipv6_answer_is_not_ready(self):
        for egress in (HOME_V6, f"::ffff:{HOME_IP}"):
            self.kraken.egress = egress
            code, text = self.run_main()
            self.assertEqual(code, 1, text)
            self.assertIn(IPV6_LINE, text)
            self.assertIn(IPV6_LINE, self.problems(text)[0])
            self.assertTrue(self.paste_value(text, "IP binding").endswith("line check: IPv6"))

    def test_another_ipv4_line_is_named_but_never_printed(self):
        self.kraken.egress = HOME_IP
        self.kraken.key_valid = False
        _, text = self.run_main()
        self.assertIn("this line is not the fixed IP", text)
        self.assertTrue(self.paste_value(text, "IP binding").endswith("line check: other IPv4"))

    def test_no_trace_or_an_odd_trace_is_unknown(self):
        for body_ip in (None, "not-an-ip"):
            self.kraken.egress = body_ip
            code, text = self.run_main()
            self.assertEqual(code, 0, text)
            self.assertIn("could not tell", text)
            self.assertTrue(self.paste_value(text, "IP binding").endswith("line check: unknown"))

    def test_a_trace_without_an_ip_line_is_unknown(self):
        def send(url, headers, timeout):
            if url == TRACE:
                return 200, b"fl=1\nh=futures.kraken.com\n"
            return self.kraken.send(url, headers, timeout)

        with mock.patch.object(kc, "transport", send):
            code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("could not tell", text)

    def test_the_trace_is_on_krakens_host(self):
        self.assertEqual(kc.TRACE_URL, "https://futures.kraken.com/cdn-cgi/trace")


class UnifiedWallet(CheckCase):
    """Change 6: one private WS session: challenge, one balances subscribe, the snapshot, closed."""

    def test_off_at_the_top_level(self):
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Unified Wallet: off (top level)", text)
        self.assertEqual(self.paste_value(text, "Unified Wallet"), "off (top level)")

    def test_the_session_sends_the_challenge_and_one_signed_subscribe_then_closes(self):
        self.run_main()
        self.assertEqual(self.kraken.ws_sessions, 1)
        self.assertEqual(self.kraken.ws_closed, 1)
        frames = [json.loads(f) for f in self.kraken.ws_frames]
        self.assertEqual(frames, [
            {"event": "challenge", "api_key": KEY},
            {"event": "subscribe", "feed": "balances", "api_key": KEY, "original_challenge": WS_CHALLENGE,
             "signed_challenge": expected_challenge_signature(WS_CHALLENGE)}])

    def test_on_at_either_place_is_not_ready_with_the_kr19_fix(self):
        for unified, where in (({"top": True}, "top level"), ({"flex": True}, "flex_futures"),
                               ({"top": False, "flex": True}, "flex_futures"),
                               ({"top": True, "flex": True}, "top level, flex_futures")):
            self.kraken.unified = unified
            code, text = self.run_main()
            self.assertEqual(code, 1, unified)
            self.assertIn(f"Unified Wallet: on ({where})", text)
            self.assertEqual(self.paste_value(text, "Unified Wallet"), f"on ({where})")
            self.assertIn(UW_ARABIC, self.fixes(text)[0])

    def test_off_inside_flex_futures(self):
        self.kraken.unified = {"flex": False}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.paste_value(text, "Unified Wallet"), "off (flex_futures)")

    def test_absent_is_not_shown_with_the_confirm_line_and_never_blocks(self):
        for unified in ({}, {"top": "yes"}, {"top": None}):
            self.kraken.unified = unified
            code, text = self.run_main()
            self.assertEqual(code, 0, text)
            self.assertIn("Unified Wallet: not shown", text)
            self.assertIn(UW_CONFIRM, text)
            self.assertEqual(self.paste_value(text, "Unified Wallet"), "not shown")

    def test_no_session_or_a_refusal_is_not_shown(self):
        self.kraken.ws_down = True
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Unified Wallet: not shown (no WebSocket session: ConnectionRefusedError)", text)
        self.assertIn(UW_CONFIRM, text)
        self.kraken.ws_down = False
        for script, why in (([[{"event": "error", "message": "Invalid API key"}]], "Invalid API key"),
                            ([[]], "the session ended before the challenge"),
                            ([[{"event": "challenge", "message": WS_CHALLENGE}],
                              [{"event": "subscribed_failed", "message": "bad sig"}]], "bad sig"),
                            ([[{"event": "challenge", "message": WS_CHALLENGE}], []],
                             "the session ended before the balances snapshot"),
                            ([[{"event": "challenge", "message": WS_CHALLENGE}],
                              [{"feed": "heartbeat"}] * 30], "no balances snapshot arrived"),
                            ([[{"event": "info"}] * 30], "no challenge arrived")):
            self.kraken.ws_script = [list(m) for m in script]
            self.kraken.ws_closed = 0
            code, text = self.run_main()
            self.assertEqual(code, 0, (script, text))
            self.assertIn(f"Unified Wallet: not shown ({why})", text)
            self.assertEqual(self.kraken.ws_closed, 1, why)

    def test_odd_frames_are_skipped(self):
        self.kraken.ws_script = [["not json", "[1]", {"event": "challenge", "message": WS_CHALLENGE}],
                                 ["{bad", {"feed": "balances_snapshot", "unified_balances": False}]]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Unified Wallet: off (top level)", text)

    def test_no_balance_figure_of_the_snapshot_is_printed(self):
        _, text = self.run_main()
        section = text.split("--- Unified Wallet ---", 1)[1].split("---", 1)[0]
        for value in ("1234.5", "1,234.5", "199.7", "198.7", "200"):
            self.assertNotIn(value, section)

    def test_a_session_error_in_the_middle_still_closes(self):
        class Broken:
            closed = 0

            def send_text(self, text):
                raise BrokenPipeError("[Errno 32] Broken pipe")

            def recv_text(self):
                return None

            def close(self):
                Broken.closed += 1

        with mock.patch.object(kc, "ws_connect", Broken):
            code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("not shown (no WebSocket session: BrokenPipeError)", text)
        self.assertEqual(Broken.closed, 1)


class FakeSocket:
    """A byte pipe for WsLink: what the server sends is preloaded; what the client sends is recorded."""

    def __init__(self, incoming: bytes = b"", chunk: int = 3):
        self.incoming = incoming
        self.sent = b""
        self.chunk = chunk
        self.closed = False

    def recv(self, size):
        out, self.incoming = self.incoming[:min(size, self.chunk)], self.incoming[min(size, self.chunk):]
        return out

    def sendall(self, data):
        self.sent += data

    def close(self):
        self.closed = True


def server_frame(opcode: int, payload: bytes, fin: bool = True) -> bytes:
    head = bytes([(0x80 if fin else 0) | opcode])
    n = len(payload)
    if n < 126:
        head += bytes([n])
    elif n < 65536:
        head += bytes([126]) + n.to_bytes(2, "big")
    else:
        head += bytes([127]) + n.to_bytes(8, "big")
    return head + payload


def unmask_client_frames(data: bytes) -> list[tuple[int, bytes]]:
    frames = []
    while data:
        b0, b1 = data[0], data[1]
        assert b1 & 0x80, "client frames must be masked"
        n, pos = b1 & 0x7F, 2
        if n == 126:
            n, pos = int.from_bytes(data[2:4], "big"), 4
        elif n == 127:
            n, pos = int.from_bytes(data[2:10], "big"), 10
        mask, pos = data[pos:pos + 4], pos + 4
        assert len(data) - pos >= n, "the length field is larger than the frame"
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(data[pos:pos + n]))
        frames.append((b0, payload))
        data = data[pos + n:]
    return frames


class WebSocketWire(CheckCase):
    """The stdlib WebSocket client: the upgrade, masked client frames, server frames of every length."""

    def test_client_frames_are_masked_text_of_every_length(self):
        for size in (5, 125, 126, 300, 65535, 65536, 70000):
            sock = FakeSocket()
            kc.WsLink(sock).send_text("x" * size)
            ((b0, payload),) = unmask_client_frames(sock.sent)
            self.assertEqual(b0, 0x81, size)
            self.assertEqual(payload, b"x" * size, size)

    def test_server_frames_of_every_length_and_fragments(self):
        data = (server_frame(0x9, b"ping") + server_frame(0x1, b"a" * 5) + server_frame(0x1, b"b" * 200)
                + server_frame(0x1, b"c" * 70000) + server_frame(0x1, b"he", fin=False) + server_frame(0xA, b"")
                + server_frame(0x0, b"llo") + server_frame(0x2, "é".encode()) + server_frame(0x8, b""))
        link = kc.WsLink(FakeSocket(data, chunk=4096))
        self.assertEqual(link.recv_text(), "a" * 5)
        self.assertEqual(link.recv_text(), "b" * 200)
        self.assertEqual(link.recv_text(), "c" * 70000)
        self.assertEqual(link.recv_text(), "hello")
        self.assertEqual(link.recv_text(), "é")
        self.assertIsNone(link.recv_text())

    def test_a_ping_gets_no_answer_frame(self):
        sock = FakeSocket(server_frame(0x9, b"p") + server_frame(0x1, b"{}"))
        self.assertEqual(kc.WsLink(sock).recv_text(), "{}")
        self.assertEqual(sock.sent, b"")

    def test_a_masked_server_frame_is_unmasked(self):
        mask, payload = b"\x01\x02\x03\x04", b"masked!"
        frame = bytes([0x81, 0x80 | len(payload)]) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.assertEqual(kc.WsLink(FakeSocket(frame)).recv_text(), "masked!")

    def test_a_closed_socket_or_a_huge_frame_or_an_odd_opcode_raises(self):
        with self.assertRaises(ConnectionError):
            kc.WsLink(FakeSocket(b"\x81")).recv_text()
        with self.assertRaises(ValueError):
            kc.WsLink(FakeSocket(bytes([0x81, 127]) + (kc.WS_MAX_BYTES + 1).to_bytes(8, "big"))).recv_text()
        with self.assertRaises(ValueError):
            kc.WsLink(FakeSocket(server_frame(0x3, b"x"))).recv_text()
        many = server_frame(0x1, b"a" * 60000, fin=False) * (kc.WS_MAX_BYTES // 60000 + 2)
        with self.assertRaises(ValueError):
            kc.WsLink(FakeSocket(many, chunk=1 << 20)).recv_text()

    def test_close_sends_a_close_frame_and_closes_the_socket(self):
        sock = FakeSocket()
        kc.WsLink(sock).close()
        ((b0, payload),) = unmask_client_frames(sock.sent)
        self.assertEqual((b0, payload), (0x88, b""))
        self.assertTrue(sock.closed)

        class Dead(FakeSocket):
            def sendall(self, data):
                raise OSError("gone")

        dead = Dead()
        kc.WsLink(dead).close()
        self.assertTrue(dead.closed)

    def upgrade(self, reply_for):
        """Runs the real ws_connect against a fake TLS socket whose reply is built from the client's request."""
        seen = {}

        class Sock(FakeSocket):
            def sendall(self, data):
                super().sendall(data)
                request = data.decode()
                seen["request"] = request
                key = re.search(r"Sec-WebSocket-Key: (\S+)\r\n", request).group(1)
                self.incoming += reply_for(key)

        sock = Sock()

        class Context:
            def wrap_socket(self, raw, server_hostname):
                seen["sni"] = server_hostname
                return sock

        def create_connection(address, timeout):
            seen["address"], seen["timeout"] = address, timeout
            return FakeSocket()

        with mock.patch.object(kc.socket, "create_connection", create_connection), \
                mock.patch.object(kc.ssl, "create_default_context", Context):
            link = REAL_WS_CONNECT()
        return link, seen, sock

    @staticmethod
    def accept_of(key):
        return base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode())
                                .digest()).decode()

    def test_the_upgrade_goes_to_kraken_ws_v1_and_checks_the_accept(self):
        def reply(key):
            return ("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                    f"Sec-WebSocket-Accept: {self.accept_of(key)}\r\n\r\n").encode() + server_frame(0x1, b'{"a":1}')

        link, seen, _ = self.upgrade(reply)
        self.assertEqual(seen["address"], ("futures.kraken.com", 443))
        self.assertEqual(seen["sni"], "futures.kraken.com")
        self.assertTrue(seen["request"].startswith("GET /ws/v1 HTTP/1.1\r\nHost: futures.kraken.com\r\n"))
        self.assertIn("Upgrade: websocket\r\n", seen["request"])
        self.assertIn("Sec-WebSocket-Version: 13\r\n", seen["request"])
        self.assertNotIn(KEY, seen["request"])
        self.assertEqual(link.recv_text(), '{"a":1}')  # bytes after the head are kept

    def test_a_refused_upgrade_or_a_wrong_accept_raises(self):
        for reply, error in ((lambda key: b"HTTP/1.1 403 Forbidden\r\n\r\n", ValueError),
                             (lambda key: b"HTTP/1.1 101 Switching Protocols\r\nSec-WebSocket-Accept: wrong\r\n\r\n",
                              ValueError),
                             (lambda key: b"HTTP/1.1 101 Switching Protocols\r\n" + b"X: y\r\n" * 4000, ValueError),
                             (lambda key: (b"HTTP/1.1 101 Switching Protocols\r\n" + b"X: y\r\n" * 4000
                                           + b"\r\n"), ValueError),
                             (lambda key: b"HTTP/1.1 101", ConnectionError),
                             (lambda key: b"", ConnectionError)):
            with self.assertRaises(error):
                self.upgrade(reply)

    def test_a_status_other_than_101_is_refused_even_with_a_valid_accept(self):
        for status in ("HTTP/1.1 200 OK", "HTTP/1.1 301 Moved", "garbage"):
            def reply(key, status=status):
                return f"{status}\r\nSec-WebSocket-Accept: {self.accept_of(key)}\r\n\r\n".encode()

            with self.assertRaises(ValueError):
                self.upgrade(reply)

    def test_client_frame_length_fields_are_exact(self):
        for size in (126, 300, 4096, 70000):
            sock = FakeSocket()
            kc.WsLink(sock).send_text("y" * size)
            self.assertEqual(len(sock.sent), 2 + (2 if size < 65536 else 8) + 4 + size)
            field = sock.sent[2:4] if size < 65536 else sock.sent[2:10]
            self.assertEqual(int.from_bytes(field, "big"), size)

    def test_an_upgrade_header_without_a_colon_or_odd_case_is_read(self):
        def reply(key):
            return ("HTTP/1.1 101 Switching Protocols\r\nnonsense line\r\n"
                    f"SEC-WEBSOCKET-ACCEPT:   {self.accept_of(key)}  \r\n\r\n").encode()

        link, _, _ = self.upgrade(reply)
        self.assertIsInstance(link, kc.WsLink)


class Pnl(CheckCase):
    """Change 1: per-market PnL currency; a NOTE, never NOT READY."""

    NOTE = ("Kraken sets the PnL currency per market; the program sets USD on each market it trades, before its first"
            " trade there; or set it yourself in Kraken Pro")

    def test_a_market_not_in_usd_is_a_note_and_never_blocks(self):
        self.kraken.answers[PNL]["preferences"] = [{"symbol": "PF_XBTUSD", "pnlCurrency": "BTC"},
                                                   {"symbol": "PF_ETHUSD", "pnlCurrency": "USD"}]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("PnL currency: account-wide USD; markets not in USD: PF_XBTUSD BTC", text)
        self.assertEqual(kc.PNL_NOTE, self.NOTE)
        self.assertIn(f"NOTE: {self.NOTE}.", text)
        self.assertEqual(self.paste_value(text, "PnL currency account-wide"), "USD")

    def test_an_account_wide_currency_other_than_usd_is_a_note(self):
        self.kraken.answers[PNL]["accountWidePnlCurrency"] = "EUR"
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("PnL currency: account-wide EUR", text)
        self.assertIn(f"NOTE: {self.NOTE}.", text)
        self.assertNotIn("PROBLEM", text)
        self.assertEqual(self.paste_value(text, "PnL currency account-wide"), "not USD")

    def test_an_unreadable_pnl_currency_does_not_block(self):
        self.kraken.queue[PNL] = [(200, {"result": "error", "error": "Unavailable"})]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("PnL currency: not readable now (HTTP 200 Unavailable)", text)
        self.assertEqual(self.paste_value(text, "PnL currency account-wide"), "not shown")

    def test_the_old_account_wide_promise_is_gone(self):
        for gone in ("sets it to USD once while the account is flat", "once while flat",
                     "sets the PnL currency only while flat"):
            self.assertNotIn(gone, SCRIPT)
        self.kraken.answers[POSITIONS]["openPositions"] = [{"symbol": "PF_XBTUSD"}]
        self.kraken.answers[PNL]["accountWidePnlCurrency"] = "EUR"
        _, text = self.run_main()
        self.assertNotIn("while flat", text)
        self.assertNotIn("while the account is flat", text)


class Platform(CheckCase):
    """Change 8: trading/instruments key names, the row count and the payward-only diagnostic; no value."""

    def test_key_names_count_and_payward_diagnostic(self):
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("trading/instruments top-level keys: instruments, result, serverTime", text)
        self.assertIn("PF_XBTUSD row keys: contractSize, marginLevels, maxPositionSize, symbol, tickSize, tradeable,"
                      " type", text)
        self.assertIn("rows: 3", text)
        self.assertIn("markets permitted only to payward_digital_solutions present: no", text)
        self.assertEqual(self.paste_value(text, "trading/instruments"),
                         "top keys [instruments, result, serverTime]; PF_XBTUSD row keys [contractSize, marginLevels,"
                         " maxPositionSize, symbol, tickSize, tradeable, type]; rows 3; payward-only markets present:"
                         " no")
        section = text.split("--- Account platform", 1)[1].split("---", 2)[1]
        for value in ("1000000", "flexible_futures", "0.02", "True", "PF_ETHUSD"):
            self.assertNotIn(value, section)

    def test_payward_only_markets_are_counted(self):
        rows = self.kraken.answers[INSTRUMENTS]["instruments"]
        rows += [{"symbol": "PF_EURUSD"}, {"symbol": "pf_openaixusd"}, {"symbol": "PF_EURUSD"}]
        _, text = self.run_main()
        self.assertIn("present: yes (2 of 7)", text)
        self.assertEqual(sorted(kc.PAYWARD_ONLY), sorted(PAYWARD_ONLY))
        for symbol in PAYWARD_ONLY:
            self.kraken.answers[INSTRUMENTS]["instruments"] = [{"symbol": symbol}]
            _, text = self.run_main()
            self.assertIn("present: yes (1 of 7)", text, symbol)

    def test_rows_under_another_key_and_no_xbt_row(self):
        self.kraken.answers[INSTRUMENTS] = {"result": "success", "data": [{"symbol": "PF_ETHUSD", "x": 1}],
                                            "count": 1}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("rows: 1", text)
        self.assertIn("PF_XBTUSD row: not found", text)

    def test_unreadable_never_blocks(self):
        self.kraken.queue[INSTRUMENTS] = [(200, {"result": "error", "error": "authenticationError"})]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("trading/instruments: not readable (HTTP 200 authenticationError)", text)
        self.assertEqual(self.paste_value(text, "trading/instruments"), "not readable (HTTP 200)")
        self.kraken.queue[INSTRUMENTS] = [(200, {"result": "success"})]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("rows: 0", text)


class Fees(CheckCase):
    """Change 9: no fee-schedule read; one line."""

    def test_the_one_fee_line_and_no_feeschedules_request(self):
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertEqual(kc.FEE_LINE, FEE_LINE)
        section = text.split("--- Fees ---", 1)[1].split(kc.PASTE_HEAD, 1)[0].split("RESULT:", 1)[0]
        self.assertEqual([line.strip() for line in section.splitlines() if line.strip()], [FEE_LINE])
        for path in self.kraken.paths_called():
            self.assertNotIn("feeschedules", path)
        for path in FEE_PATHS:
            self.assertNotIn(path.removeprefix("/derivatives"), SCRIPT)
        self.assertFalse(hasattr(kc, "judge_fees"))


class Wallet(CheckCase):
    def flex(self):
        return self.kraken.answers[ACCOUNTS]["accounts"]["flex"]

    def test_btc_collateral_blocks_and_xbt_is_named_btc(self):
        self.flex()["currencies"]["XBT"] = {"quantity": 0.001, "value": 82.0, "collateral": 80.0, "available": 0.001}
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("BTC: 0.001 (worth 82.00 USD", text)
        self.assertIn("holds BTC", self.problems(text)[0])
        self.assertIn("keep only USDT or USD in the Kraken derivatives wallet", self.fixes(text)[0])

    def test_a_zero_row_of_another_coin_does_not_block(self):
        self.flex()["currencies"]["XBT"] = {"quantity": 0.0, "value": 0.0, "collateral": 0.0, "available": 0.0}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertNotIn("BTC:", text)

    def test_usd_alone_is_ready_and_usdc_is_a_note(self):
        self.flex()["currencies"] = {"USD": {"quantity": 200, "value": 200, "collateral": 200, "available": 200}}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("USD: 200 (worth 200.00 USD, usable as margin 200.00 USD, haircut 0.00%)", text)
        self.flex()["currencies"]["USDC"] = {"quantity": 5, "value": 5, "collateral": 4.9, "available": 5}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("NOTE: USDC is accepted by the bot", text)

    def test_an_empty_wallet_is_a_problem_and_cash_wallet_funds_are_named(self):
        flex = self.flex()
        flex["currencies"] = {}
        for field in ("balanceValue", "portfolioValue", "collateralValue", "marginEquity", "availableMargin"):
            flex[field] = 0
        self.kraken.answers[ACCOUNTS]["accounts"]["cash"]["balances"] = {"usdt": "150.50000000", "xbt": "0"}
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("Futures cash wallet (the bot does not use it): USDT 150.5", text)
        self.assertIn("the multi-collateral wallet is empty", self.problems(text)[0])
        self.assertIn("your futures cash wallet has funds", self.fixes(text)[0])
        self.assertNotIn("150.5", "\n".join(self.paste_back(text)))

    def test_no_flex_wallet_is_a_problem(self):
        del self.kraken.answers[ACCOUNTS]["accounts"]["flex"]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("no multi-collateral wallet", text)

    def test_sizing_uses_the_smaller_of_collateral_and_equity(self):
        self.flex()["marginEquity"] = 150.0
        code, text = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("The bot would size from 150.00 USD", text)

    def test_older_single_collateral_accounts_with_funds_are_a_note(self):
        self.kraken.answers[ACCOUNTS]["accounts"]["fi_xbtusd"] = {
            "type": "marginAccount", "currency": "xbt", "balances": {"FI_XBTUSD_171215": "50000", "xbt": "0.1"},
            "auxiliary": {"usd": 0, "pv": 1, "pnl": 0, "af": 1, "funding": 0},
            "marginRequirements": {"im": 0, "mm": 0, "lt": 0, "tt": 0},
            "triggerEstimates": {"im": 0, "mm": 0, "lt": 0, "tt": 0}}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("older single-collateral accounts hold funds (fi_xbtusd)", text)

    def test_odd_shapes_do_not_crash(self):
        accounts = self.kraken.answers[ACCOUNTS]["accounts"]
        accounts["cash"] = {"type": "cashAccount", "balances": ["usdt", "1"]}
        accounts["flex"]["currencies"] = ["USDT"]
        accounts["weird"] = "text"
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Multi-collateral wallet: worth 199.73 USD", text)


class FlatAndLeverage(CheckCase):
    def test_open_positions_and_orders_are_a_note(self):
        self.kraken.answers[POSITIONS]["openPositions"] = [{"side": "long", "symbol": "PF_XBTUSD", "size": 0.0006}]
        self.kraken.answers[ORDERS]["openOrders"] = [{"order_id": "a"}, {"order_id": "b"}]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Open positions: 1 (PF_XBTUSD), open orders (stops included): 2", text)
        self.assertIn("the bot starts on a flat account", text)

    def test_open_orders_alone_are_a_note(self):
        self.kraken.answers[ORDERS]["openOrders"] = [{"order_id": "a", "orderType": "stop"}]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Open positions: 0, open orders (stops included): 1", text)
        self.assertIn("the bot starts on a flat account", text)

    def test_unreadable_positions_are_a_line(self):
        self.kraken.queue[ORDERS] = [(500, b"Server Error")]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Open positions and orders: not readable now", text)

    def test_leverage_preferences_are_listed(self):
        self.kraken.answers[LEVERAGE]["leveragePreferences"] = [{"symbol": "PF_XBTUSD", "maxLeverage": 5}]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Markets set to isolated with a max leverage: 1 (PF_XBTUSD 5x)", text)


class Nonce(CheckCase):
    def test_nonces_strictly_increase(self):
        self.run_main()
        nonces = self.kraken.nonces
        self.assertEqual(len(nonces), 8)
        self.assertEqual(nonces, sorted(set(nonces)))

    def test_nonces_strictly_increase_on_a_frozen_or_backward_clock(self):
        for step in (0.0, -2.0):
            self.kraken.nonces.clear()
            self.kraken.step = step
            code, text = self.run_main()
            self.assertEqual(code, 0, text)
            self.assertEqual(self.kraken.nonces, sorted(set(self.kraken.nonces)), step)

    def test_the_nonce_follows_krakens_time(self):
        self.kraken.server_ahead_ms = 7000
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("this machine differs by about +7.0 s", text)
        self.assertIn("NOTE: this machine's clock is off", text)
        first = self.kraken.nonces[0]
        url, headers = self.kraken.signed_calls()[0]
        self.assertAlmostEqual(first, int(self.clock.t * 1000), delta=10_000)
        self.assertGreater(first, int(1792130400.0 * 1000) + 6_000)
        self.assertEqual(int(headers["Nonce"]), first)

    def test_a_clock_behind_kraken_moves_the_nonce_back(self):
        self.kraken.server_ahead_ms = -3000
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("about -3.0 s", text)
        self.assertLess(self.kraken.nonces[0], int(1792130400.0 * 1000))

    def test_an_unreadable_clock_falls_back_to_this_machine(self):
        self.kraken.queue[TICKER] = [(500, b"")]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Kraken's clock: not readable", text)

    def test_one_nonce_refusal_is_signed_again(self):
        self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": "nonceBelowThreshold"})]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.clock.slept, [1.0])
        self.assertIn("Kraken refused the nonce of 1 request(s) once; each went through when signed again", text)
        accounts_calls = [h for u, h in self.kraken.signed_calls() if u == HOST + ACCOUNTS]
        self.assertEqual(len(accounts_calls), 2)
        self.assertGreater(int(accounts_calls[1]["Nonce"]), int(accounts_calls[0]["Nonce"]) + 900)

    def test_two_nonce_refusals_are_not_ready(self):
        self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": "nonceBelowThreshold"}),
                                       (200, {"result": "error", "error": "nonceDuplicate"})]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("refused the request number (nonce) twice", text)
        self.assertIn("wait a minute and run the check again", self.fixes(text)[0])
        self.assertNotIn("the program already uses this key", text)
        self.assertEqual(self.clock.slept, [1.0])

    def test_two_refusals_on_a_later_read_are_not_reported_as_went_through(self):
        self.kraken.queue[PNL] = [(200, {"result": "error", "error": "nonceBelowThreshold"}),
                                  (200, {"result": "error", "error": "nonceDuplicate"})]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)  # the PnL read never blocks
        self.assertIn("PnL currency: not readable now (HTTP 200 nonceDuplicate)", text)
        self.assertNotIn("went through when signed again", text)

    def test_a_nonce_refusal_on_the_key_check_is_signed_again(self):
        self.kraken.queue[CHECK] = [(401, {"error": "invalid_nonce", "message": "nonce too low", "suberror": None})]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("auth: FULL", text)


class Prompts(CheckCase):
    def test_not_a_terminal_stops_before_any_prompt(self):
        with mock.patch.object(kc, "interactive", lambda: False):
            code, text = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("run this in an interactive SSH window (ssh -t); nothing was asked", text)
        self.assertEqual(self.prompts, [])
        self.assertEqual(self.kraken.calls, [])

    def test_interactive_needs_both_terminals(self):
        class Stream:
            def __init__(self, tty):
                self.tty = tty

            def isatty(self):
                return self.tty

        for stdin, stdout, want in ((True, True, True), (True, False, False), (False, True, False),
                                    (False, False, False)):
            with mock.patch.object(kc.sys, "stdin", Stream(stdin)), mock.patch.object(kc.sys, "stdout", Stream(stdout)):
                self.assertIs(REAL_INTERACTIVE(), want, (stdin, stdout))
        with mock.patch.object(kc.sys, "stdin", None):
            self.assertFalse(REAL_INTERACTIVE())

    def test_a_pipe_on_stdin_exits_2_without_echo(self):
        """The real script in a child process, the canary key and secret on a pipe: exit 2, nothing echoed."""
        proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT_PATH)], input=f"{KEY}\n{SECRET_B64}\n",
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("run this in an interactive SSH window (ssh -t); nothing was asked", proc.stdout)
        self.assert_nothing_secret(proc.stdout + proc.stderr)
        self.assertNotIn("API key (public key):", proc.stdout + proc.stderr)

    def test_empty_values_stop_before_any_request(self):
        for key, secret in (("", SECRET_B64), (KEY, "  ")):
            code, text = self.run_main(key=key, secret=secret)
            self.assertEqual(code, 2)
            self.assertIn("RESULT: stopped, a value is empty.", text)
        self.assertEqual(self.kraken.calls, [])

    def test_a_private_key_that_is_not_base64_stops(self):
        code, text = self.run_main(secret="this is not the private key!")
        self.assertEqual(code, 2)
        self.assertIn("not valid base64", text)
        self.assertEqual(self.kraken.calls, [])

    def test_a_window_that_cannot_hide_input_stops_before_the_private_key(self):
        asked = []

        def echoing_getpass(prompt="Password: ", stream=None, **_):
            asked.append(prompt)
            warnings.warn("Can not control echo on the terminal.", kc.getpass.GetPassWarning, stacklevel=2)
            return "typed"

        code, text = self.run_main(getpass_fn=echoing_getpass)
        self.assertEqual(code, 2)
        self.assertIn("cannot hide what you type", text)
        self.assertEqual(asked, ["API key (public key): "])
        self.assertEqual(self.kraken.calls, [])

    def test_end_of_input_and_ctrl_c_stop(self):
        def eof(prompt="Password: ", stream=None, **_):
            raise EOFError

        code, text = self.run_main(getpass_fn=eof)
        self.assertEqual((code, "RESULT: stopped." in text), (2, True))

        def interrupted(url, headers, timeout):
            raise KeyboardInterrupt

        with mock.patch.object(kc, "transport", interrupted):
            code, text = self.run_main()
        self.assertEqual((code, "RESULT: stopped." in text), (2, True))

    def test_an_unexpected_error_prints_its_type_only(self):
        def broken(url, headers, timeout):
            raise RuntimeError(f"boom {KEY}")

        with mock.patch.object(kc, "transport", broken):
            code, text = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("stopped by an unexpected answer (RuntimeError)", text)

    def test_an_unknown_argument_prints_the_usage(self):
        code, text = self.run_main(argv=["--key", "x"])
        self.assertEqual(code, 2)
        self.assertIn("--selftest", text)
        self.assertEqual(self.prompts, [])


class PasteBack(CheckCase):
    """Change 10: the block at the end; never a key, a secret, a signature, a nonce, an amount, an id or address."""

    LABELS = ["RESULT", "signed path forms", "key levels", "IP binding", "private key length", "Unified Wallet",
              "PnL currency account-wide", "trading/instruments", "account-log info / margin_account"]

    def test_the_block_ends_the_output_with_one_line_per_item(self):
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertEqual(kc.PASTE_HEAD, "PASTE-BACK (no secret; send only these lines to the lead)")
        self.assertTrue(text.rstrip().endswith(kc.PASTE_END), text[-300:])
        lines = self.paste_back(text)
        self.assertEqual([line.split(": ", 1)[0] for line in lines], self.LABELS)
        self.assertEqual(lines, [
            "RESULT: READY (0 problems)",
            "signed path forms: auth FULL; history FULL",
            "key levels: General API Read Only; Withdrawal API No Access",
            "IP binding: exact; line check: fixed IPv4",
            "private key length: 64 bytes",
            "Unified Wallet: off (top level)",
            "PnL currency account-wide: USD",
            "trading/instruments: top keys [instruments, result, serverTime]; PF_XBTUSD row keys [contractSize,"
            " marginLevels, maxPositionSize, symbol, tickSize, tradeable, type]; rows 3; payward-only markets"
            " present: no",
            "account-log info / margin_account: cross-exchange transfer / flex"])
        self.assertLess(text.index("RESULT: READY."), text.index(kc.PASTE_HEAD))

    def test_the_block_never_holds_secret_amount_id_address_nonce_or_signature(self):
        self.kraken.egress = HOME_IP
        self.kraken.answers[CHECK]["allowedCidrBlocks"] = [f"{FIXED}/32", f"{HOME_IP}/32"]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        block = "\n".join([kc.PASTE_HEAD] + self.paste_back(text))
        nonces = [str(n) for n in self.kraken.nonces]
        signatures = [h["Authent"] for _, h in self.kraken.signed_calls()]
        for value in [KEY, KEY[:12], KEY[-12:], SECRET_B64, SECRET_B64[:12], SECRET_B64.rstrip("=")[-12:],
                      ACCOUNT_UID, ACCOUNT_UID[:8], "8f3c", IIBAN, HOME_IP, FIXED, str(LOG_ID), BOOKING_UID,
                      WS_CHALLENGE, "199.7", "198.7", "200", "1234", "82090", *nonces,
                      *[s[:12] for s in signatures]]:
            self.assertNotIn(value, block)
        self.assertEqual(self.paste_value(text, "IP binding"), "other ranges; line check: other IPv4")

    def test_canary_key_and_secret_never_reach_stdout_or_stderr(self):
        """A fake key and secret fed through the prompts, echoed back by every service: neither appears anywhere."""
        canary_key = "CANARY" + "pubKEY+0000111122223333444455556666777788889999aaaabbbbcccc"
        canary_raw = hashlib.sha512(b"canary private key").digest()
        canary_secret = base64.b64encode(canary_raw).decode()
        echo = f"echo {canary_key} {canary_secret}"
        self.kraken.queue[TICKER] = [(200, {"result": "success", "error": echo})]
        self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": echo})]
        self.kraken.queue[CHECK] = [(401, {"error": echo, "message": canary_secret})] * 3
        self.kraken.queue[HISTORY] = [(401, {"result": "error", "error": echo})] * 2
        self.kraken.ws_script = [[{"event": "error", "message": echo}]]
        out, err = io.StringIO(), io.StringIO()
        answers = [canary_key, canary_secret]
        with mock.patch.object(kc.getpass, "getpass", lambda prompt="", stream=None: answers.pop(0)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = kc.main([])
        everything = out.getvalue() + err.getvalue()
        self.assertEqual(code, 1, everything)
        self.assertIn(kc.PASTE_HEAD, everything)
        for value in (canary_key, canary_secret, canary_secret.rstrip("="), canary_key[:20], canary_secret[:20]):
            self.assertNotIn(value, everything)
        self.assertEqual(err.getvalue(), "")
        self.assertIn("[hidden]", everything)

    def test_canary_survives_a_full_good_run_with_echoes_on_every_line_of_the_block(self):
        self.kraken.answers[HISTORY_PATH]["logs"][0]["info"] = f"info {KEY}"
        self.kraken.answers[INSTRUMENTS]["instruments"][0][f"k{SECRET_B64}"] = 1
        code, text = self.run_main()  # run_main asserts nothing secret in stdout and stderr
        self.assertEqual(code, 0, text)
        self.assertIn("info [hidden] / flex", text)

    def test_the_key_length_is_a_number_of_bytes(self):
        raw = hashlib.sha512(b"x").digest() + b"\x01\x02"  # 66 bytes, the DOC example length
        with mock.patch.object(self.kraken, "key_valid", False):
            _, text = self.run_main(secret=base64.b64encode(raw).decode())
        self.assertEqual(self.paste_value(text, "private key length"), "66 bytes")

    def test_a_stop_after_a_failed_account_read_still_ends_with_the_block(self):
        self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": "accountInactive"})]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertEqual(self.paste_value(text, "RESULT"), "NOT READY (1 problem)")
        self.assertEqual(self.paste_value(text, "Unified Wallet"), "not read")
        self.assertEqual(self.paste_value(text, "trading/instruments"), "not read")
        self.assertEqual(self.paste_value(text, "PnL currency account-wide"), "not read")
        self.assertEqual(self.paste_value(text, "signed path forms"), "auth FULL; history not read")

    def test_server_text_in_the_block_is_cleaned(self):
        self.kraken.answers[HISTORY_PATH]["logs"][0]["info"] = "x\x1b[2Jy\nz"
        _, text = self.run_main()
        self.assertNotIn("\x1b", text)
        self.assertEqual(self.paste_value(text, "account-log info / margin_account"), "x [2Jy z / flex")


class Scrub(CheckCase):
    def test_a_key_echoed_by_the_server_is_hidden(self):
        self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": f"invalidArgument: {KEY}"})]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("invalidArgument: [hidden]", text)

    def test_a_private_key_echoed_by_the_server_is_hidden(self):
        for echoed in (SECRET_B64, SECRET_B64[:40] + "\n" + SECRET_B64[40:]):
            self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": f"invalidArgument: {SECRET_B64}"})]
            code, text = self.run_main(secret=echoed)
            self.assertEqual(code, 1)
            self.assertIn("invalidArgument: [hidden]", text)

    def test_terminal_control_characters_from_the_server_are_removed(self):
        self.kraken.answers[CHECK]["createdAt"] = "2026-10-16\x1b[2J\x07T08:55:12Z"
        _, text = self.run_main()
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\x07", text)

    def test_the_client_never_shows_its_key_in_repr(self):
        client = kc.Kraken(KEY, SECRET_RAW)
        self.assertNotIn(KEY, repr(client))
        self.assertNotIn(SECRET_B64, repr(client))

    def test_the_key_echo_and_the_iiban_are_never_printed(self):
        _, text = self.run_main()  # assert_nothing_secret covers KEY, IIBAN and the full account id
        self.assertIn("Account: 8f3c...5a6b", text)


class SelfTest(CheckCase):
    def run_selftest(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = kc.main(["--selftest"])
        return code, out.getvalue()

    def test_selftest_passes_without_any_network(self):
        def no_network(*args, **kwargs):
            raise AssertionError("the selftest used the network")

        with mock.patch.object(kc, "transport", no_network), mock.patch.object(kc, "ws_connect", no_network), \
                mock.patch.object(kc.urllib.request, "urlopen", no_network), \
                mock.patch.object(kc.socket, "create_connection", no_network), \
                mock.patch.object(kc, "interactive", lambda: False):
            code, text = self.run_selftest()
        self.assertEqual(code, 0, text)
        last = text.rstrip().splitlines()[-1]
        self.assertEqual(last, "SELFTEST: PASS (22 of 22 checks passed; no network was used)")
        self.assertEqual(self.kraken.calls, [])
        self.assertNotIn(kc.SAMPLE_KEY, text)
        self.assertNotIn("FAIL", text)

    def test_selftest_names_the_new_judgments(self):
        _, text = self.run_selftest()
        for name in ("a READ_ONLY check key passes", "General API NO_ACCESS fails",
                     "[FIXED/32, HOME/32] is NOT READY", "[FIXED/32, ::/0] is NOT READY",
                     "an IPv6 line is NOT READY", "Unified Wallet on is NOT READY",
                     "every v3/check form refused with accounts 200 is the U-KR-2 line",
                     "the history SHORT form is found and printed", "HTTP 403 is the network edge"):
            self.assertIn(f"PASS  {name}", text)

    def test_selftest_fails_when_signing_breaks(self):
        def wrong(post_data, nonce_text, endpoint_path, secret):
            return base64.b64encode(b"x" * 64).decode()

        with mock.patch.object(kc, "authent", wrong):
            code, text = self.run_selftest()
        self.assertEqual(code, 1)
        self.assertIn("FAIL", text)
        self.assertNotIn(kc.SAMPLE_KEY, text)
        self.assertTrue(text.rstrip().splitlines()[-1].startswith("SELFTEST: FAIL ("))

    def test_selftest_fails_when_pnl_blocks_again(self):
        original = kc.judge_pnl

        def strict(report, status, ans):
            original(report, status, ans)
            if ans.get("preferences"):
                report.problem("PnL not USD", "set it")

        with mock.patch.object(kc, "judge_pnl", strict):
            code, text = self.run_selftest()
        self.assertEqual(code, 1)
        self.assertIn("FAIL  a PnL currency other than USD is a note, still READY", text)

    def test_selftest_fails_when_read_only_blocks_again(self):
        with mock.patch.object(kc, "GENERAL_OK", ("FULL_ACCESS",)):
            code, text = self.run_selftest()
        self.assertEqual(code, 1)
        self.assertIn("FAIL  a READ_ONLY check key passes", text)

    def test_selftest_fails_when_extra_ranges_pass_again(self):
        with mock.patch.object(kc, "ip_verdict", lambda check: ("exact", "84.8.101.215/32 alone", "")):
            code, text = self.run_selftest()
        self.assertEqual(code, 1)
        self.assertIn("FAIL  [FIXED/32, HOME/32] is NOT READY", text)
        self.assertIn("FAIL  [FIXED/32, ::/0] is NOT READY", text)

    def test_selftest_fails_when_keep_returns(self):
        with mock.patch.object(kc, "READY_LINE", "READY. Keep the key."):
            code, text = self.run_selftest()
        self.assertEqual(code, 1)
