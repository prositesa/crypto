import json, pathlib
C = "src/trader/sys/preflight/checks.py"
R = "src/trader/sys/preflight/report.py"
KM = '__import__("trader_domain.key_model", fromlist=["x"]).ExchangeKeyModel'
M = [
 dict(id="M18b_status_ignores_wiring_model", file="src/trader/admin/ctl/exchange.py",
      old="    key_model = wiring.key_model()\n", new=f"    key_model = {KM}.SINGLE_KEY_FULL_TRADING\n"),
 dict(id="M21b_exit_code_warn_unverified", file="src/trader/admin/ctl/exit_codes.py",
      old="    if report.unknown or not report.passed:",
      new='    if report.unknown or not report.passed or report.with_status(__import__("trader.sys.preflight.model", fromlist=["x"]).CheckStatus.WARN):'),
 dict(id="M24b_entry_separate", file="src/trader/admin/ctl/entry.py",
      old="        key_model=production_key_model(),", new=f"        key_model={KM}.SEPARATE_READ_TRADE,"),
 dict(id="M27_render_drops_single_key_paragraph", file="src/trader/admin/ctl/render.py",
      old="    if key_model.is_single_key:\n        lines += _wrapped(_KEY_MODEL_SINGLE_KEY)\n", new=""),
 dict(id="M29_render_full_summary_tail_false", file="src/trader/admin/ctl/render.py",
      old="Each one that is on is a WARN.", new="Each one that is on is a PASS."),
 dict(id="M30_futures_fail_detail_other", file=C,
      old='"The permission is not allowed under this key model; change it at the exchange "', new='"X "'),
 dict(id="M33_keygen_futures_line_wrong", file="src/trader/admin/vault/commands.py",
      old=": Enable Reading and Enable Futures only.\"", new=": Enable everything.\""),
 dict(id="M34_docstring_futures_line_wrong", file="src/trader/admin/ctl/exchange.py",
      old="SINGLE_KEY_FUTURES: ONE key with Enable Reading and Enable Futures; Spot and Margin\n    #        trading, Margin and Universal Transfer must be OFF (a FAIL otherwise).",
      new="SINGLE_KEY_FUTURES: ONE key with every permission on; nothing\n    #        is a FAIL."),
 dict(id="M42a_report_transfer_separate", file=R,
      old="checks.check_key_transfer_flags(facts, key_model)", new=f"checks.check_key_transfer_flags(facts, {KM}.SEPARATE_READ_TRADE)"),
 dict(id="M42b_report_scope_full", file=R,
      old="checks.check_key_trading_scope(facts, key_model)", new=f"checks.check_key_trading_scope(facts, {KM}.SINGLE_KEY_FULL_TRADING)"),
 dict(id="M42c_report_futures_full", file=R,
      old="checks.check_key_futures_permission(facts, key_model)", new=f"checks.check_key_futures_permission(facts, {KM}.SINGLE_KEY_FULL_TRADING)"),
 dict(id="M43_suffix_held_on_blank", file=C,
      old="(_HELD, True): \" (held by the user's decision)\",", new="(_HELD, True): \"\","),
 dict(id="M44_key_model_lock_sentence_dropped", file=C,
      old='"The software live lock (RD-Q-03) still refuses every order. A recorded user departure from "', new='"A recorded user departure from "'),
 dict(id="M45_wiring_key_model_const", file="src/trader/admin/ctl/real_wiring.py",
      old="        return self._key_model\n", new=f"        return {KM}.SINGLE_KEY_FULL_TRADING\n"),
 dict(id="M46_production_key_model_ignores_config", file="src/trader/admin/ctl/real_wiring.py",
      old="    return (RegistryDefaults() if config is None else config).get(SEC_EXCHANGE_KEY_MODEL)",
      new="    return RegistryDefaults().get(SEC_EXCHANGE_KEY_MODEL)"),
 dict(id="M47_strict_flag_off_check", file=C,
      old="    strict = _all_must_be_off(key_model, _TRANSFER_FLAGS)\n", new="    strict = False\n"),
]
pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/review-kv/mutants2.json").write_text(json.dumps(M), encoding="utf-8")
print(len(M))
