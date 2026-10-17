"""kraken_key_check.py (RC-KR1) through the fake futures.kraken.com: signing, GET-only wire, the two 6.4 changes
(PnL never blocks; the nonce note and "run alone"), the signed path form, refusals and their fixes, permissions, the
IP restriction, the wallet and its collateral, the PnL currency, flatness, fees, nonces, prompts, scrubbing and the
built-in --selftest. Nothing secret may ever reach the output (CheckCase checks every run)."""

import base64
import contextlib
import io
import re
import urllib.error
import warnings
from pathlib import Path
from unittest import mock

import kraken_key_check as kc
from tests.fakes import (ACCOUNTS, CHECK, CONSUMER_FEES, FEE_LIST, FEE_VOLUMES, FIXED, HOME_IP, HOST, KEY,
                         LEVERAGE, MAIN_FEES, ORDERS, PNL, POSITIONS, SECRET_B64, SECRET_RAW, TICKER, TRACE,
                         TRACE_PATH, CheckCase, expected_authent)

SCRIPT = Path(kc.__file__).read_text(encoding="utf-8")
REAL_TRANSPORT = kc.transport  # CheckCase patches kc.transport with the fake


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
        self.assertEqual(len(derivatives), 6)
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
            seen["url"] = request.full_url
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
        self.assertEqual(len(self.kraken.signed_calls()), 7)  # check + accounts, pnl, leverage, positions, orders, fees
        self.assertEqual(sorted(self.kraken.paths_called()),
                         sorted([TICKER, TRACE_PATH, CHECK, ACCOUNTS, PNL, LEVERAGE, POSITIONS, ORDERS, FEE_VOLUMES,
                                 FEE_LIST]))

    def test_the_source_has_one_urlopen_and_no_write_method(self):
        self.assertEqual(SCRIPT.count("urlopen("), 1)
        self.assertEqual(re.findall(r'method\s*=\s*"([A-Z]+)"', SCRIPT), ["GET"])
        for word in ("sendorder", "cancelorder", "editorder", "withdrawal", "transfer?"):
            self.assertNotIn(f'"/api/v3/{word}', SCRIPT)
        self.assertNotIn("open(", SCRIPT.replace("urlopen(", ""))  # nothing is written or stored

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
        self.assertEqual(kc.error_text(kc.answer_of(400, b"Invalid resolution")), "HTTP 400: Invalid resolution")
        self.assertIn("web page", kc.error_text(kc.answer_of(403, b"<html><body>Attention</body></html>")))
        self.assertEqual(kc.answer_of(200, b"[1, 2]")["result"], "error")
        self.assertEqual(kc.error_text({}), "no error text")
        # DOC ErrorResponse: "errors" may be a list of plain error strings beside (or instead of) "error"
        self.assertEqual(kc.error_text({"result": "error", "errors": ["nonceBelowThreshold"]}), "nonceBelowThreshold")
        self.assertEqual(kc.error_text({"result": "error", "error": "apiLimitExceeded",
                                        "errors": ["apiLimitExceeded"]}), "apiLimitExceeded")
        self.assertTrue(kc.is_nonce_error({"result": "error", "errors": ["nonceDuplicate"]}))


class Ready(CheckCase):
    def test_a_fitting_key_and_account_are_ready(self):
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        for want in ("Signed path form that worked: FULL", "General API: Full Access",
                     "Withdrawal API (Kraken calls it 'transfer' here): No Access", f"IP restriction: ON, {FIXED}/32",
                     "Account: 8f3c...5a6b", "Futures account: reachable",
                     "usable as margin 198.73 USD", "USDT: 200 (worth 199.73 USD", "haircut 0.50%",
                     "The bot would size from 198.73 USD", "PnL currency: USD on every market",
                     "Open positions: 0, open orders (stops included): 0",
                     "mainfees: maker 0.02 %, taker 0.05 % at the first tier",
                     f"Leaves the internet through the fixed IP {FIXED}: yes (the relay)", "RESULT: READY"):
            self.assertIn(want, text)
        self.assertEqual(self.problems(text), [])
        self.assertEqual(self.prompts, ["API key (public key): ", "Private key: "])

    def test_the_header_carries_both_6_4_notes_before_the_prompts(self):
        _, text = self.run_main()
        head = text.split("--- This line ---")[0]
        self.assertIn("Run it alone in its own window", head)
        self.assertIn("run this before connecting the key in the portal; afterwards it may report one nonce refusal,"
                      " which is harmless", head)
        self.assertIn("read-only", head)


class PathForm(CheckCase):
    def check_calls(self):
        return [h for u, h in self.kraken.signed_calls() if u == HOST + CHECK]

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
        self.assertEqual(calls[1]["Authent"], expected_authent(calls[1]["Nonce"], "/api-keys/v3/check"))
        self.assertIn("Signed path form that worked: SHORT", text)

    def test_neither_form_but_the_account_works_is_not_ready(self):
        self.kraken.forms = set()
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("Signed path form that worked: neither", text)
        self.assertIn("Kraken's key check did not answer", text)
        self.assertIn("Futures account: reachable", text)

    def test_a_failure_other_than_401_does_not_try_the_short_form(self):
        for status, body in ((500, b"Server Error"), (403, {"error": "forbidden", "message": "no", "suberror": None})):
            self.kraken.calls.clear()
            self.kraken.queue[CHECK] = [(status, body)]
            code, text = self.run_main()
            self.assertEqual(code, 1)
            self.assertEqual(len(self.check_calls()), 1, status)
            self.assertIn("Signed path form that worked: neither", text)

    def test_an_answer_without_permissions_is_not_a_pass(self):
        del self.kraken.answers[CHECK]["permissions"]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("Signed path form that worked: neither", text)


class Refusal(CheckCase):
    def test_refused_on_another_line_says_run_it_through_the_relay(self):
        self.kraken.key_valid, self.kraken.egress = False, HOME_IP
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("no (another address, not shown)", text)
        self.assertIn("HTTP 401 api_key_not_found (API key not found)", text)
        self.assertEqual(len(self.fixes(text)), 1)
        self.assertTrue(self.fixes(text)[0].startswith("run the check inside the trader container"))
        self.assertNotIn(PNL, self.kraken.paths_called())  # stopped after the account read

    def test_refused_on_the_fixed_line_says_copy_the_key_again(self):
        self.kraken.key_valid = False
        code, text = self.run_main()
        self.assertEqual(code, 1)
        fix = self.fixes(text)[0]
        self.assertTrue(fix.startswith("copy the API key and the private key again"), fix)
        self.assertNotIn("run the check inside", fix)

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

    def test_a_cloudflare_page_is_a_block_not_a_key_refusal(self):
        self.kraken.queue[ACCOUNTS] = [(403, b"<!DOCTYPE html><html><title>Attention Required!</title></html>")]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("web shield (Cloudflare)", text)
        self.assertNotIn("Kraken refused the key", text)

    def test_a_cloudflare_page_on_both_reads_is_a_block_not_a_key_refusal(self):
        page = b"<!DOCTYPE html><html><title>Attention Required!</title></html>"
        self.kraken.queue[CHECK] = [(403, page)]
        self.kraken.queue[ACCOUNTS] = [(403, page)]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("web shield (Cloudflare)", text)
        self.assertNotIn("Kraken refused the key", text)
        self.assertEqual(len(self.fixes(text)), 1)
        self.assertTrue(self.fixes(text)[0].startswith("wait ten minutes"), self.fixes(text))

    def test_an_inactive_account_says_open_derivatives(self):
        self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": "accountInactive"})]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("open Derivatives (Futures) and accept its terms", self.fixes(text)[0])


class Permissions(CheckCase):
    def perms(self, general, transfer):
        self.kraken.answers[CHECK]["permissions"] = {"general": general, "transfer": transfer}
        return self.run_main()

    def test_general_must_be_full_access(self):
        for level, shown in (("READ_ONLY", "Read Only"), ("NO_ACCESS", "No Access")):
            code, text = self.perms(level, "NO_ACCESS")
            self.assertEqual(code, 1)
            self.assertIn(f"General API: {shown}", text)
            self.assertIn("General API 'Full Access'", self.problems(text)[0])
            self.assertEqual(self.fixes(text), [f"delete this key in Kraken and {kc.NEW_KEY}"])

    def test_withdrawal_must_be_no_access(self):
        for level in ("READ_ONLY", "FULL_ACCESS"):
            code, text = self.perms("FULL_ACCESS", level)
            self.assertEqual(code, 1)
            self.assertIn("can move money out of the account: delete it now", text)

    def test_both_wrong_give_one_fix_step(self):
        code, text = self.perms("READ_ONLY", "FULL_ACCESS")
        self.assertEqual(code, 1)
        self.assertEqual(len(self.problems(text)), 2)
        self.assertEqual(len(self.fixes(text)), 1)

    def test_an_unknown_or_missing_level_is_never_a_pass(self):
        code, text = self.perms("SUPER_ACCESS", None)
        self.assertEqual(code, 1)
        self.assertIn("General API: SUPER_ACCESS", text)
        self.assertIn("Withdrawal API (Kraken calls it 'transfer' here): not shown", text)
        self.assertIn("'No Access' is not proven", text)


class IpRestriction(CheckCase):
    def blocks(self, blocks, *, legacy=None, drop_list=False):
        check = self.kraken.answers[CHECK]
        check["allowedCidrBlocks"] = blocks
        check["allowedCidrBlock"] = legacy
        if drop_list:
            del check["allowedCidrBlocks"]
        return self.run_main()

    def test_exactly_the_fixed_ip_passes_with_or_without_the_suffix(self):
        for block in (f"{FIXED}/32", FIXED):
            code, text = self.blocks([block])
            self.assertEqual(code, 0, text)

    def test_the_legacy_single_field_is_read_when_the_list_is_missing(self):
        code, text = self.blocks(None, legacy=f"{FIXED}/32", drop_list=True)
        self.assertEqual(code, 0, text)

    def test_no_restriction_is_a_problem(self):
        code, text = self.blocks([])
        self.assertEqual(code, 1)
        self.assertIn("IP restriction: OFF", text)
        self.assertIn("ask Kraken support for an IP-restricted key", self.fixes(text)[0])

    def test_an_unreadable_restriction_is_a_problem(self):
        code, text = self.blocks(None, drop_list=True)
        self.assertEqual(code, 1)
        self.assertIn("IP restriction: not shown by Kraken", text)

    def test_a_wide_range_around_the_fixed_ip_is_a_problem(self):
        code, text = self.blocks(["84.8.101.0/24"])
        self.assertEqual(code, 1)
        self.assertIn("84.8.101.0/24", text)
        self.assertIn(f"narrow the key's IP restriction to exactly {FIXED}", self.fixes(text))

    def test_other_addresses_only_is_a_problem_and_they_are_not_printed(self):
        code, text = self.blocks([f"{HOME_IP}/32"])
        self.assertEqual(code, 1)
        self.assertIn("1 other range (not shown)", text)
        self.assertIn("bound to other addresses", self.problems(text)[0])

    def test_a_wide_range_beside_the_exact_ip_is_still_a_problem(self):
        code, text = self.blocks([f"{FIXED}/32", "84.8.0.0/16"])
        self.assertEqual(code, 1)
        self.assertIn(f"IP restriction: ON, {FIXED}/32, 84.8.0.0/16", text)
        self.assertEqual(self.fixes(text), [f"narrow the key's IP restriction to exactly {FIXED}"])

    def test_an_every_address_range_is_off_even_beside_the_exact_ip(self):
        for blocks in ([f"{FIXED}/32", "0.0.0.0/0"], ["0.0.0.0/0", "::/0"], [f"{FIXED}/32", "::/0"]):
            code, text = self.blocks(blocks)
            self.assertEqual(code, 1, blocks)
            self.assertIn("IP restriction: OFF in effect", text)
            self.assertIn("anyone holding it could use it from anywhere", self.problems(text)[0])
            self.assertNotIn("NOTE: other addresses", text)

    def test_the_legacy_single_field_is_joined_to_the_list(self):
        code, text = self.blocks([f"{HOME_IP}/32"], legacy=f"{FIXED}/32")
        self.assertEqual(code, 0, text)
        self.assertIn(f"IP restriction: ON, {FIXED}/32, 1 other range (not shown)", text)

    def test_extra_ranges_beside_the_fixed_ip_are_a_note(self):
        code, text = self.blocks([f"{FIXED}/32", f"{HOME_IP}/32", "not-a-cidr", "2001:db8::/32"])
        self.assertEqual(code, 0, text)
        self.assertIn("3 other ranges (not shown)", text)
        self.assertIn("NOTE: other addresses may use the key too", text)

    def test_accepted_from_another_line_while_bound_only_to_the_fixed_ip(self):
        self.kraken.egress = HOME_IP
        code, text = self.blocks([f"{FIXED}/32"])
        self.assertEqual(code, 1)
        self.assertIn("the IP restriction is not enforced", text)

    def test_accepted_from_another_line_that_the_key_also_allows_is_fine(self):
        self.kraken.egress = HOME_IP
        code, text = self.blocks([f"{FIXED}/32", f"{HOME_IP}/32"])
        self.assertEqual(code, 0, text)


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


class Pnl(CheckCase):
    def test_a_market_not_in_usd_is_a_note_and_never_blocks(self):
        self.kraken.answers[PNL]["preferences"] = [{"symbol": "PF_XBTUSD", "pnlCurrency": "BTC"},
                                                   {"symbol": "PF_ETHUSD", "pnlCurrency": "USD"}]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("PnL currency: account-wide USD; markets not in USD: PF_XBTUSD BTC", text)
        self.assertIn(f"NOTE: {kc.PNL_NOTE}.", text)
        self.assertEqual(kc.PNL_NOTE,
                         "the program sets it to USD once while the account is flat; or set it yourself in Kraken Pro")

    def test_an_account_wide_currency_other_than_usd_is_a_note(self):
        self.kraken.answers[PNL]["accountWidePnlCurrency"] = "EUR"
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("PnL currency: account-wide EUR", text)
        self.assertNotIn("PROBLEM", text)

    def test_an_unreadable_pnl_currency_does_not_block(self):
        self.kraken.queue[PNL] = [(200, {"result": "error", "error": "Unavailable"})]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("PnL currency: not readable now (HTTP 200 Unavailable)", text)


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


class Fees(CheckCase):
    def test_volume_on_the_consumer_schedule_is_a_note(self):
        self.kraken.answers[FEE_VOLUMES]["volumesByFeeSchedule"] = {MAIN_FEES: 0, CONSUMER_FEES: 1234.5}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Consumer MTF Linear Fees: maker 0.25 %, taker 0.25 % at the first tier; your 30-day volume"
                      " 1,234.50 USD", text)
        self.assertIn("NOTE: part of your volume is on the 0.25 % consumer schedule", text)

    def test_volume_on_the_futures_schedule_gives_no_consumer_note(self):
        self.kraken.answers[FEE_VOLUMES]["volumesByFeeSchedule"] = {MAIN_FEES: 25000.0}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("mainfees: maker 0.02 %, taker 0.05 % at the first tier; your 30-day volume 25,000.00 USD", text)
        self.assertNotIn("part of your volume", text)

    def test_a_listed_consumer_schedule_without_volume_is_quiet(self):
        self.kraken.answers[FEE_VOLUMES]["volumesByFeeSchedule"] = {MAIN_FEES: 0, CONSUMER_FEES: 0}
        _, text = self.run_main()
        self.assertNotIn("part of your volume", text)

    def test_unreadable_or_empty_fee_reads_never_block(self):
        self.kraken.queue[FEE_VOLUMES] = [(200, {"result": "error", "error": "Unavailable"})]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Fee schedule: not readable", text)
        self.kraken.answers[FEE_VOLUMES]["volumesByFeeSchedule"] = {}
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("Fee schedule: none listed for this account yet", text)
        self.assertNotIn(FEE_LIST, self.kraken.paths_called()[-3:])

    def test_unknown_schedule_and_missing_list_still_print(self):
        self.kraken.answers[FEE_VOLUMES]["volumesByFeeSchedule"] = {"ffffffff-0000-0000-0000-000000000000": 10}
        self.kraken.queue[FEE_LIST] = [(503, b"")]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertIn("schedule ffff...0000: rates not shown", text)

    def test_the_perps_advice_is_always_printed(self):
        _, text = self.run_main()
        self.assertIn("Never trade through the app's 'Perps' product (0.25 % per side)", text)


class Nonce(CheckCase):
    def test_nonces_strictly_increase(self):
        self.run_main()
        nonces = self.kraken.nonces
        self.assertEqual(len(nonces), 7)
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

    def test_one_nonce_refusal_is_signed_again_and_harmless(self):
        self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": "nonceBelowThreshold"})]
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.clock.slept, [1.0])
        self.assertIn("Kraken refused the nonce of 1 request(s) once; each went through when signed again"
                      " (harmless)", text)
        accounts_calls = [h for u, h in self.kraken.signed_calls() if u == HOST + ACCOUNTS]
        self.assertEqual(len(accounts_calls), 2)
        self.assertGreater(int(accounts_calls[1]["Nonce"]), int(accounts_calls[0]["Nonce"]) + 900)

    def test_two_nonce_refusals_are_not_ready_with_the_harmless_fix(self):
        self.kraken.queue[ACCOUNTS] = [(200, {"result": "error", "error": "nonceBelowThreshold"}),
                                       (200, {"result": "error", "error": "nonceDuplicate"})]
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("refused the request number (nonce) twice", text)
        self.assertIn("harmless", self.fixes(text)[0])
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
        self.assertIn("Signed path form that worked: FULL", text)


class Prompts(CheckCase):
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
    def test_selftest_passes_without_any_network(self):
        def no_network(*args, **kwargs):
            raise AssertionError("the selftest used the network")

        out = io.StringIO()
        with mock.patch.object(kc, "transport", no_network), \
                mock.patch.object(kc.urllib.request, "urlopen", no_network), contextlib.redirect_stdout(out):
            code = kc.main(["--selftest"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("SELFTEST: PASS (11 of 11 checks passed; no network was used)", out.getvalue())
        self.assertEqual(self.kraken.calls, [])

    def test_selftest_fails_when_signing_breaks(self):
        def wrong(post_data, nonce_text, endpoint_path, secret):
            return base64.b64encode(b"x" * 64).decode()

        out = io.StringIO()
        with mock.patch.object(kc, "authent", wrong), contextlib.redirect_stdout(out):
            code = kc.main(["--selftest"])
        self.assertEqual(code, 1)
        self.assertIn("FAIL", out.getvalue())
        self.assertNotIn(kc.SAMPLE_KEY, out.getvalue())

    def test_selftest_fails_when_pnl_blocks_again(self):
        original = kc.judge_pnl

        def strict(report, status, ans):
            original(report, status, ans)
            if ans.get("preferences"):
                report.problem("PnL not USD", "set it")

        out = io.StringIO()
        with mock.patch.object(kc, "judge_pnl", strict), contextlib.redirect_stdout(out):
            code = kc.main(["--selftest"])
        self.assertEqual(code, 1)
        self.assertIn("FAIL  a PnL currency other than USD is a note, still READY", out.getvalue())
