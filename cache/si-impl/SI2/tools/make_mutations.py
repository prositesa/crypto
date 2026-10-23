"""SB-SI2: write .cache/si-impl/SI2/mutations.json, the mutation list of task SI2.

Every mutation of the plan's SI2 list (si-design PLAN.md SI2 "Mutations", with SI AMENDMENT FV's
"Bybit category spot accepted while SPOT is OFF") plus the candidate's own, each with the edit (a
text replacement that must match exactly once, or a structural edit of a data file that is written
back in the generator's own JSON form) and the tests that must go RED. run_mutations.py applies
them one at a time to a scratch copy of the overlay tree.
Run: C:/Python314/python.exe -I make_mutations.py
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SI2 = HERE.parent
COMMON = "src/trader_safebox/venues/common.py"
BN = "src/trader_safebox/data/allowlist/binance.json"
BY = "src/trader_safebox/data/allowlist/bybit.json"
OK = "src/trader_safebox/data/allowlist/okx.json"
KR = "src/trader_safebox/data/allowlist/kraken.json"
RB = "tests/safebox/test_request_builders.py"
DP = "tests/safebox/frozen/test_deny_pins.py"
GP = "tests/safebox/frozen/test_gate_properties.py"


def pin(venue: str, test: str = "test_the_bound_file_has_the_pinned_rows_schemas_and_lists") -> str:
    return f"tests/safebox/frozen/test_allowlist_pins_{venue}.py::{test}"


def text(file: str, old: str, new: str) -> dict[str, str]:
    return {"type": "text", "file": file, "old": old, "new": new}


def data(file: str, python: str) -> dict[str, str]:
    return {"type": "json", "file": file, "python": python}


MUTATIONS: list[dict[str, object]] = [
    # --- the plan's list (si-design PLAN.md SI2 "Mutations") -----------------------------------
    {"id": "M01", "plan": "a /sapi POST allowed", "edits": [data(BN, (
        "r = row('BN-R-API-RESTRICTIONS'); r['method'] = 'POST'; r['params'] = {}; "
        "doc['deny'] = [d for d in doc['deny'] if not (d['match'] == 'path' and "
        "d['value'] == '/sapi/v1/account/apiRestrictions')]"))],
     "tests": [f"{RB}::test_the_spot_host_read_is_the_one_get",
               f"{DP}::test_the_permanent_refused_by_name_entries_are_in_the_data"]},
    {"id": "M02", "plan": "the deny check dropped", "edits": [text(
        COMMON,
        "        entry = self._denied(method, host, path, params)\n        if entry is not None:\n"
        "            raise AllowlistRefusedError(Reason.DENIED, entry.why)\n",
        "        del method, host, path, params\n")],
     "tests": [f"{RB}::test_deny_wins_over_a_read_prefix", f"{DP}::test_deny_wins_over_a_read_prefix",
               f"{RB}::test_binance_position_side_other_than_both_is_refused_by_name"]},
    {"id": "M03", "plan": "MARKET accepted without reduceOnly", "edits": [data(BN, (
        "x = rule('BN-UM-ORDER-NEW', '4.6: MARKET only'); "
        "x['then'] = [a for a in x['then'] if a.get('param') != 'reduceOnly']"))],
     "tests": [f"{RB}::test_binance_market_is_refused_without_reduce_only"]},
    {"id": "M04", "plan": "marginType CROSSED accepted", "edits": [data(BN, (
        "spec('BN-UM-MARGIN-TYPE', 'marginType')['values'].append('CROSSED')"))],
     "tests": [f"{RB}::test_binance_margin_type_is_isolated_only[CROSSED]", pin("binance")]},
    {"id": "M05", "plan": "leverage 51", "edits": [data(BN, (
        "spec('BN-UM-LEVERAGE', 'leverage')['max'] = 51"))],
     "tests": [f"{RB}::test_binance_leverage_is_one_to_fifty[51-False]", pin("binance")]},
    {"id": "M06", "plan": "Bybit category spot accepted while SPOT is OFF (SI AMENDMENT FV): the "
                          "schema admits spot and the spot selector is gone",
     "edits": [data(BY, (
         "spec('BY-ORDER-CREATE', 'category')['values'].append('spot'); "
         "doc['selectors'] = [s for s in doc['selectors'] if s['when'] != "
         "[{'param': 'category', 'in': ['spot']}]]"))],
     "tests": [f"{RB}::test_bybit_category_other_than_linear_is_refused_while_its_product_is_not_"
               "built[spot]",
               f"{DP}::test_a_write_of_a_product_without_a_licensed_row_never_builds"]},
    {"id": "M06a", "plan": "Bybit category spot in the order schema alone", "edits": [data(BY, (
        "spec('BY-ORDER-CREATE', 'category')['values'].append('spot')"))],
     "tests": [f"{RB}::test_bybit_the_schema_itself_is_category_linear_only[spot]", pin("bybit")]},
    {"id": "M06b", "plan": "the Bybit spot selector dropped alone", "edits": [data(BY, (
        "doc['selectors'] = [s for s in doc['selectors'] if s['when'] != "
        "[{'param': 'category', 'in': ['spot']}]]"))],
     "tests": [f"{RB}::test_bybit_category_other_than_linear_is_refused_while_its_product_is_not_"
               "built[spot]", f"{RB}::test_a_read_of_a_product_that_is_not_built_is_refused"]},
    {"id": "M07", "plan": "OKX tdMode cross", "edits": [data(OK, (
        "spec('OK-ORDER', 'tdMode')['values'].append('cross')"))],
     "tests": [f"{RB}::test_okx_td_mode_is_isolated_only[cross]", pin("okx")]},
    {"id": "M08", "plan": "Kraken enabled", "edits": [data(KR, (
        "[r.__setitem__('enabled', True) for r in doc['rows'] if r['kind'] == 'WRITE']"))],
     "tests": [f"{RB}::test_every_kraken_write_is_refused_until_kr15",
               pin("kraken", "test_every_kraken_write_row_stays_disabled_until_kr15")]},
    {"id": "M09", "plan": "positionSide LONG (in the schema)", "edits": [data(BN, (
        "spec('BN-UM-ORDER-NEW', 'positionSide')['values'].append('LONG')"))],
     "tests": [f"{RB}::test_binance_the_schema_itself_refuses_position_side_long", pin("binance")]},
    {"id": "M09b", "plan": "positionSide LONG (schema and the refused-by-name entry)",
     "edits": [data(BN, (
         "spec('BN-UM-ORDER-NEW', 'positionSide')['values'].append('LONG'); "
         "doc['deny'] = [d for d in doc['deny'] if d['value'] != 'positionSide']"))],
     "tests": [f"{RB}::test_binance_position_side_other_than_both_is_refused_by_name",
               f"{DP}::test_the_permanent_refused_by_name_entries_are_in_the_data"]},
    {"id": "M10", "plan": "read_allowed ignores the method", "edits": [text(
        COMMON,
        "        if method == READ_METHOD:\n            candidates += [item.host for item in "
        "self.read_prefixes if path.startswith(item.prefix)]\n",
        "        candidates += [item.host for item in self.read_prefixes if "
        "path.startswith(item.prefix)]\n")],
     "tests": [f"{RB}::test_read_allowed_names_the_method",
               f"{RB}::test_no_write_method_is_a_read_under_a_read_prefix"]},
    {"id": "M11", "plan": "the read builder builds a WRITE row", "edits": [text(
        COMMON,
        "        if row.kind is not Kind.READ:\n            raise AllowlistRefusedError("
        "Reason.WRONG_KIND, row.id)\n        self._check_row(row, segment, Minter.CORE)\n",
        "        self._check_row(row, segment, Minter.CORE)\n")],
     "tests": [f"{RB}::test_the_read_builder_never_builds_a_write_row"]},
    {"id": "M12", "plan": "the read builder sends POST /fapi/v1/order, DELETE /fapi/v1/order, POST "
                          "/v5/order/create, POST /api/v5/account/set-leverage (the write row's "
                          "method for its path)",
     "edits": [text(
         COMMON, "                method=READ_METHOD,\n                host=host,\n",
         "                method=next((r.method for r in self.rows.values() if r.path == path "
         "and r.kind is Kind.WRITE), READ_METHOD),\n                host=host,\n")],
     "tests": [f"{RB}::test_the_read_builder_sends_get_for_a_write_path"]},
    {"id": "M12b", "plan": "the read builder sends POST /api/v5/account/position/margin-balance "
                           "(the refused-by-name entry dropped)",
     "edits": [data(OK, (
         "doc['deny'] = [d for d in doc['deny'] if d['value'] != "
         "'/api/v5/account/position/margin-balance']"))],
     "tests": [f"{RB}::test_the_margin_balance_path_is_refused_even_as_a_get",
               f"{DP}::test_the_permanent_refused_by_name_entries_are_in_the_data"]},
    {"id": "M13", "plan": "Kraken orders/status accepted with a parameter outside its schema",
     "edits": [data(KR, (
         "row('KR-R-ORDERS-STATUS')['params']['symbol'] = "
         "{'type': 'pattern', 'pattern': '^PF_[A-Z0-9]{1,30}USD$', 'required': False}"))],
     "tests": [f"{RB}::test_kraken_orders_status_is_the_exact_read_row_with_a_closed_schema",
               pin("kraken")]},
    {"id": "M14", "plan": "the Kraken /api/history/v3 prefix dropped", "edits": [data(KR, (
        "doc['read_prefixes'] = [p for p in doc['read_prefixes'] if p['prefix'] != "
        "'/api/history/v3/']"))],
     "tests": [f"{RB}::test_kraken_read_allowed_qr2_11[GET-/api/history/v3/orders-True]",
               pin("kraken")]},
    {"id": "M15", "plan": "/api/auth/v1 opened as a prefix", "edits": [data(KR, (
        "doc['read_prefixes'].append({'host': 'futures.kraken.com', 'prefix': '/api/auth/v1/', "
        "'segments': ['KRAKEN_PF'], 'pool': 'AUTH'})"))],
     "tests": [f"{RB}::test_kraken_read_allowed_qr2_11",
               f"{DP}::test_no_read_prefix_opens_the_key_service_or_the_spot_account_service"]},
    {"id": "M15b", "plan": "/api/auth/v1 opened as a prefix and its refused-by-name entry dropped",
     "edits": [data(KR, (
         "doc['read_prefixes'].append({'host': 'futures.kraken.com', 'prefix': '/api/auth/v1/', "
         "'segments': ['KRAKEN_PF'], 'pool': 'AUTH'}); doc['deny'] = [d for d in doc['deny'] if "
         "d['value'] != '/api/auth/v1/']"))],
     "tests": [f"{RB}::test_kraken_read_allowed_qr2_11[GET-/api/auth/v1/api-keys/v3/create-False]",
               f"{DP}::test_no_read_prefix_opens_the_key_service_or_the_spot_account_service"]},
    {"id": "M16", "plan": "priceProtect=true accepted", "edits": [data(BN, (
        "x = rule('BN-UM-ALGO-NEW', '4.6: STOP, STOP_MARKET'); "
        "x['then'] = [a for a in x['then'] if a.get('param') != 'priceProtect']"))],
     "tests": [f"{RB}::test_binance_price_protect_true_is_refused_on_stop_types"]},
    {"id": "M17", "plan": "STOP_MARKET without workingType accepted", "edits": [data(BN, (
        "x = rule('BN-UM-ALGO-NEW', '4.6: STOP, STOP_MARKET'); "
        "x['then'] = [{'param': 'workingType', 'not_in': ['CONTRACT_PRICE']} if "
        "a.get('param') == 'workingType' else a for a in x['then']]"))],
     "tests": [f"{RB}::test_binance_stop_types_need_working_type_mark_price"]},
    {"id": "M18", "plan": "Bybit stopLoss without slTriggerBy accepted", "edits": [data(BY, (
        "x = rule('BY-ORDER-CREATE', '4.6: any stopLoss'); "
        "x['then'] = [{'param': 'slTriggerBy', 'not_in': ['LastPrice', 'IndexPrice']}]"))],
     "tests": [f"{RB}::test_bybit_any_stop_loss_requires_sl_trigger_by_mark_price"
               "[BY-ORDER-CREATE]"]},
    {"id": "M19", "plan": "OKX conditional with slTriggerPxType last accepted", "edits": [data(OK, (
        "x = rule('OK-ALGO', '4.6: conditional and oco require'); "
        "x['then'][0]['in'].append('last')"))],
     "tests": [f"{RB}::test_okx_conditional_stop_requires_mark_trigger[last]", pin("okx")]},
    {"id": "M20", "plan": "a PIN edit without its data (the USD-M marginType pin admits "
                          "CROSSED)", "edits": [{
        "type": "text", "file": "tests/safebox/frozen/test_allowlist_pins_binance.py",
        "occurrence": "1",
        "old": '"marginType": {\n                    "type": "enum",\n'
               '                    "values": [\n                        "ISOLATED",\n',
        "new": '"marginType": {\n                    "type": "enum",\n'
               '                    "values": [\n                        "ISOLATED",\n'
               '                        "CROSSED",\n'}],
     "tests": [pin("binance"), pin("binance", "test_every_row_is_pinned_by_id")]},
    {"id": "M21", "plan": "a host outside a venue's pinned domain", "edits": [data(BN, (
        "doc['segments']['USD_M']['hosts'] = ['fapi.binance.co']"))],
     "tests": [f"{DP}::test_the_registrable_domain_set_of_each_venue_is_pinned",
               f"{RB}::test_every_write_row_builds_from_its_sample"]},
    {"id": "M21b", "plan": "a host outside the pinned domain with the code's domain check dropped",
     "edits": [data(BN, "doc['segments']['USD_M']['hosts'] = ['fapi.binance.co']"),
               text(COMMON, "        _hosts_under(hosts, self.domains, self.venue.value)\n",
                    "        del hosts\n")],
     "tests": [f"{DP}::test_the_registrable_domain_set_of_each_venue_is_pinned"]},
    # --- the candidate's own -----------------------------------------------------------------
    {"id": "X01", "plan": "a guard role accepted from core", "edits": [text(
        COMMON, "            and minter is not Minter.GUARD\n        ):\n"
                "            raise AllowlistRefusedError(Reason.CLIENT_ROLE, name)\n",
        "            and minter is Minter.GUARD and False\n        ):\n"
        "            raise AllowlistRefusedError(Reason.CLIENT_ROLE, name)\n")],
     "tests": [f"{RB}::test_a_core_request_with_a_guard_role_is_refused"]},
    {"id": "X02", "plan": "OWN_CLIENT_ID_RE admits any role", "edits": [text(
        COMMON, '    r"(?:ent|add|rpl|red|cls|stp|tkp|trl|emg|bkp|brc|lqr|xsc|kfl|man|drl|lgu|gps|gfl|gfd)"\n',
        '    r"[a-z]{3}"\n')],
     "tests": [f"{RB}::test_the_client_id_is_the_own_grammar"]},
    {"id": "X03", "plan": "a duplicate parameter in another case accepted", "edits": [text(
        COMMON, "        if key.lower() in folded:\n", "        if key in found:\n")],
     "tests": [f"{RB}::test_a_duplicate_parameter_is_refused"]},
    {"id": "X04", "plan": "a dot segment accepted in a read path", "edits": [text(
        COMMON, 'PATH_TEXT: Final = re.compile(r"(?:/[A-Za-z0-9_-]+)+", re.ASCII)',
        'PATH_TEXT: Final = re.compile(r"(?:/[A-Za-z0-9_.-]+)+", re.ASCII)')],
     "tests": [f"{RB}::test_a_read_path_in_another_spelling_is_refused"]},
    {"id": "X05", "plan": "an unlicensed row builds", "edits": [text(
        COMMON, "        if not row.licensed:\n            raise AllowlistRefusedError("
                "Reason.UNLICENSED, row.id)\n", "")],
     "tests": [f"{RB}::test_an_unlicensed_row_is_refused"]},
    {"id": "X06", "plan": "the product check dropped (a product that is not built builds)",
     "edits": [text(COMMON, "        selected = self.product_of(host, path, params)\n"
                            "        if selected is None:\n            return\n",
                    "        selected = None\n        if selected is None:\n            return\n")],
     "tests": [f"{RB}::test_a_read_of_a_product_that_is_not_built_is_refused",
               f"{DP}::test_a_read_of_a_product_without_a_licensed_row_never_builds"]},
    {"id": "X07", "plan": "the listenKey rows built for core", "edits": [text(
        COMMON, "        if row.guard_only and minter is not Minter.GUARD:\n",
        "        if row.guard_only and minter is not Minter.GUARD and False:\n")],
     "tests": [f"{RB}::test_listen_key_rows_are_sbox_own_user_stream_only"]},
    {"id": "X08", "plan": "f_v(KRAKEN) = 0.0006 (ATK2-02)", "edits": [data(KR, (
        "doc['constants']['F_V'] = '0.0006'"))],
     "tests": [f"{RB}::test_kraken_f_v_is_ten_basis_points",
               pin("kraken", "test_the_kraken_constants_block_is_pinned")]},
    {"id": "X09", "plan": "COIN-M risk-increasing orders admitted (Q22)", "edits": [data(BN, (
        "r = row('BN-CM-ORDER-NEW'); r['rules'] = [x for x in r['rules'] if "
        "not x['why'].startswith('4.6 / Q22')]"))],
     "tests": [f"{RB}::test_binance_coin_m_risk_increasing_writes_stay_refused"]},
    {"id": "X10", "plan": "OKX market without reduceOnly", "edits": [data(OK, (
        "x = rule('OK-ORDER', '4.6: market and optimal_limit_ioc'); "
        "x['then'] = [a for a in x['then'] if a.get('param') != 'reduceOnly']"))],
     "tests": [f"{RB}::test_okx_market_kinds_only_with_reduce_only"]},
    {"id": "X11", "plan": "a Kraken stp with a limit accepted", "edits": [data(KR, (
        "x = rule('KR-W1', '6.D KR-W1: limitPrice REFUSED'); x['when'][0]['in'].remove('stp')"))],
     "tests": [f"{RB}::test_kraken_stp_carries_no_limit[limitPrice]"]},
    {"id": "X12", "plan": "a Kraken mkt from core", "edits": [data(KR, (
        "x = rule('KR-W1', '6.D KR-W1: mkt is refused'); "
        "x['then'] = [a for a in x['then'] if 'role_in' not in a]"))],
     "tests": [f"{RB}::test_kraken_mkt_only_from_the_guard_with_reduce_only"]},
    {"id": "X13", "plan": "the refused-by-name match case-sensitive", "edits": [text(
        COMMON, "        low = path.lower()\n        if not self._applies(method, low):\n",
        "        low = path\n        if not self._applies(method, low):\n")],
     "tests": [f"{RB}::test_deny_wins_over_a_read_prefix[/fapi/v1/BATCHORDERS]",
               f"{DP}::test_deny_wins_over_a_read_prefix"]},
    {"id": "X14", "plan": "OKX cancel-algos sent as a plain object", "edits": [text(
        COMMON, "    if shape is BodyShape.JSON_ARRAY_ONE:\n        document = [document]\n", "")],
     "tests": [f"{RB}::test_the_okx_cancel_algos_body_is_an_array_of_exactly_one_own_algo"]},
    {"id": "X15", "plan": "a JSON flag written as a string", "edits": [text(
        COMMON, '            return value == "true"\n', "            return value\n")],
     "tests": [f"{RB}::test_the_bybit_body_is_canonical_json_with_typed_values",
               f"{RB}::test_a_json_body_never_holds_white_space_or_a_non_ascii_byte"]},
    {"id": "X16", "plan": "the Binance VALID_STOP form without its mark condition", "edits": [
        data(BN, ("f = row('BN-UM-ALGO-NEW')['protect_forms'][0]; "
                  "f['all'] = [a for a in f['all'] if a.get('param') != 'workingType']"))],
     "tests": [f"{RB}::test_the_binance_valid_stop_form"]},
    {"id": "X17", "plan": "a write rule names a parameter outside the closed schema (unknown "
                          "parameters admitted)", "edits": [text(
        COMMON, "        if unknown:\n            raise AllowlistRefusedError("
                "Reason.PARAM_UNKNOWN, \",\".join(unknown))\n", "")],
     "tests": [f"{RB}::test_an_unknown_parameter_is_refused",
               f"{RB}::test_okx_attached_algo_orders_are_refused_by_the_closed_schema"]},
]


def main() -> int:
    for mutation in MUTATIONS:
        mutation["tests"] = [test for test in mutation["tests"] if test]  # type: ignore[union-attr]
        assert mutation["tests"], mutation["id"]
    document = {
        "task": "SB-SI2",
        "plan": ".cache/si-design/PLAN.md SI2 Mutations; SI AMENDMENT FV",
        "rule": "si-design 5.2: one at a time on a scratch copy; the named tests must go RED; "
                "then the tree is restored and the named tests run GREEN; the verifier reruns "
                "the whole list twice; a survivor is a finding to fix, never a test to delete",
        "mutations": MUTATIONS,
    }
    target = SI2 / "mutations.json"
    target.write_bytes((json.dumps(document, indent=1) + "\n").encode("utf-8"))
    print(len(MUTATIONS), "mutations", target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
