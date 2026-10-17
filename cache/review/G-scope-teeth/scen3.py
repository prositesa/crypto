SCOPE = "tests/architecture/rules/scope.py"
PYP = "pyproject.toml"
FAST = ["tests/unit/boundary/test_scope_rule.py", "tests/architecture/test_tripwires.py"]
CONTR = ["tests/architecture/test_import_contracts.py"]

L1 = '    r"(?i)listen_?key|userdatastream|user_data_stream|/private\\b|ws-fapi"\n'
L2 = (
    '    r"|\\border\\.(place|modify|cancel|status)\\b|\\balgoorder\\.|account\\.position'
    '|\\bsession\\.logon"\n'
)
STR_FULL = L1 + L2


def str_mut(name, new_l1, new_l2):
    return dict(name=name, targets=FAST, edits=[("sub", SCOPE, STR_FULL, new_l1 + new_l2)])


IDENT_KINDS = [
    ("FunctionDef", '    (ast.FunctionDef, ("name",)),\n'),
    ("AsyncFunctionDef", '    (ast.AsyncFunctionDef, ("name",)),\n'),
    ("ClassDef", '    (ast.ClassDef, ("name",)),\n'),
    ("Name", '    (ast.Name, ("id",)),\n'),
    ("Attribute", '    (ast.Attribute, ("attr",)),\n'),
    ("arg", '    (ast.arg, ("arg",)),\n'),
    ("keyword", '    (ast.keyword, ("arg",)),\n'),
    ("alias", '    (ast.alias, ("name", "asname")),\n'),
    ("ImportFrom", '    (ast.ImportFrom, ("module",)),\n'),
    ("ExceptHandler", '    (ast.ExceptHandler, ("name",)),\n'),
    ("MatchAs", '    (ast.MatchAs, ("name",)),\n'),
    ("MatchStar", '    (ast.MatchStar, ("name",)),\n'),
    ("MatchMapping", '    (ast.MatchMapping, ("rest",)),\n'),
    ("TypeVar", '    (ast.TypeVar, ("name",)),\n'),
    ("ParamSpec", '    (ast.ParamSpec, ("name",)),\n'),
    ("TypeVarTuple", '    (ast.TypeVarTuple, ("name",)),\n'),
]

FWS = '"trader.adapters.base.transport.ws_transport"'

SCENARIOS = [
    str_mut("M01 drop alt listen_?key", '    r"(?i)userdatastream|user_data_stream|/private\\b|ws-fapi"\n', L2),
    str_mut("M02 drop alt userdatastream", '    r"(?i)listen_?key|user_data_stream|/private\\b|ws-fapi"\n', L2),
    str_mut("M03 drop alt user_data_stream", '    r"(?i)listen_?key|userdatastream|/private\\b|ws-fapi"\n', L2),
    str_mut("M04 drop alt /private", '    r"(?i)listen_?key|userdatastream|user_data_stream|ws-fapi"\n', L2),
    str_mut("M05 drop alt ws-fapi", '    r"(?i)listen_?key|userdatastream|user_data_stream|/private\\b"\n', L2),
    str_mut("M06 drop order.place", L1, L2.replace("place|", "")),
    str_mut("M07 drop order.modify", L1, L2.replace("modify|", "")),
    str_mut("M08 drop order.cancel", L1, L2.replace("cancel|", "")),
    str_mut("M09 drop order.status", L1, L2.replace("|status", "")),
    str_mut("M10 drop algoorder", L1, L2.replace("|\\balgoorder\\.", "")),
    str_mut("M11 drop account.position", L1, L2.replace("|account\\.position", "")),
    str_mut("M12 drop session.logon", L1, L2.replace("|\\bsession\\.logon", "")),
    str_mut("M13 drop (?i) flag", L1.replace("(?i)", ""), L2),
    str_mut("M14 drop \\b after /private", L1.replace("/private\\b", "/private"), L2),
    dict(name="M15 identifier regex drops listen_?key", targets=FAST, edits=[("sub", SCOPE, '_STREAM_IDENTIFIER = re.compile(r"(?i)listen_?key|user_?data_?stream")', '_STREAM_IDENTIFIER = re.compile(r"(?i)user_?data_?stream")')]),
    dict(name="M16 identifier regex drops user_?data_?stream", targets=FAST, edits=[("sub", SCOPE, '_STREAM_IDENTIFIER = re.compile(r"(?i)listen_?key|user_?data_?stream")', '_STREAM_IDENTIFIER = re.compile(r"(?i)listen_?key")')]),
    dict(name="M17 verbs drop PATCH", targets=FAST, edits=[("sub", SCOPE, '{"POST", "PUT", "DELETE", "PATCH"}', '{"POST", "PUT", "DELETE"}')]),
    dict(name="M18 verbs drop PUT", targets=FAST, edits=[("sub", SCOPE, '{"POST", "PUT", "DELETE", "PATCH"}', '{"POST", "DELETE", "PATCH"}')]),
    dict(name="M19 verbs drop DELETE", targets=FAST, edits=[("sub", SCOPE, '{"POST", "PUT", "DELETE", "PATCH"}', '{"POST", "PUT", "PATCH"}')]),
    dict(name="M20 verbs drop POST", targets=FAST, edits=[("sub", SCOPE, '{"POST", "PUT", "DELETE", "PATCH"}', '{"PUT", "DELETE", "PATCH"}')]),
    dict(name="M21 drop whitespace restriction", targets=FAST, edits=[("sub", SCOPE, "            and not _WHITESPACE.search(node.value)\n", "")]),
    dict(name="M22 scan docstrings", targets=FAST, edits=[("sub", SCOPE, "    skip = _docstring_ids(tree)\n    findings: list[Violation] = []\n    for node in ast.walk(tree):\n        line = getattr", "    skip: set[int] = set()\n    findings: list[Violation] = []\n    for node in ast.walk(tree):\n        line = getattr")]),
    dict(name="M23 no identifier scan", targets=FAST, edits=[("sub", SCOPE, "            for name in _identifiers(node)\n", "            for name in []\n")]),
    dict(name="M24 stream findings not called", targets=FAST, edits=[("sub", SCOPE, "    findings += _stream_findings(tree, label)\n", "")]),
    *[
        dict(name=f"M3{i:02d} drop identifier kind {kind}", targets=FAST, edits=[("sub", SCOPE, line, "")])
        for i, (kind, line) in enumerate(IDENT_KINDS)
    ],
    dict(name="M60 Global/Nonlocal names ignored", targets=FAST, edits=[("sub", SCOPE, "        found.extend(node.names)\n", "        pass\n")]),
    # contracts
    dict(name="C01 AR-D-08-MD drops trader.config", targets=CONTR, edits=[("sub", PYP, 'forbidden_modules = ["trader.adapters", "trader.admin", "trader.config"]', 'forbidden_modules = ["trader.adapters", "trader.admin"]')]),
    dict(name="C02 AR-D-08-MD drops trader.admin", targets=CONTR, edits=[("sub", PYP, 'forbidden_modules = ["trader.adapters", "trader.admin", "trader.config"]', 'forbidden_modules = ["trader.adapters", "trader.config"]')]),
    dict(name="C03 AR-D-08-MD drops trader.adapters", targets=CONTR, edits=[("sub", PYP, 'forbidden_modules = ["trader.adapters", "trader.admin", "trader.config"]', 'forbidden_modules = ["trader.admin", "trader.config"]')]),
    dict(name="C04 AR-D-08-MD allow_indirect_imports = true", targets=CONTR, edits=[("sub", PYP, "allow_indirect_imports = false\n", "allow_indirect_imports = true\n")]),
    dict(name="C05 AR-D-06-WS allow_indirect_imports = false", targets=CONTR, edits=[("sub", PYP, 'ws_transport"]\n# Direct imports only, like AR-D-06-SEAM: the codec and the hub may import the L0 stream seam and the\n# package trader.adapters.base.transport (models, settings); only ws_transport itself imports websockets.\nallow_indirect_imports = true', 'ws_transport"]\nallow_indirect_imports = false')]),
    dict(name="C06 AR-D-06-WS drops ssl", targets=CONTR, edits=[("sub", PYP, 'forbidden_modules = ["websockets", "socket", "ssl", ' + FWS + "]", 'forbidden_modules = ["websockets", "socket", ' + FWS + "]")]),
    dict(name="C07 AR-D-06-WS drops ws_transport", targets=CONTR, edits=[("sub", PYP, 'forbidden_modules = ["websockets", "socket", "ssl", ' + FWS + "]", 'forbidden_modules = ["websockets", "socket", "ssl"]')]),
    dict(name="C08 AR-D-06-WS drops websockets", targets=CONTR, edits=[("sub", PYP, 'forbidden_modules = ["websockets", "socket", "ssl", ' + FWS + "]", 'forbidden_modules = ["socket", "ssl", ' + FWS + "]")]),
    dict(name="C09 AR-D-06-WS drops marketdata source", targets=CONTR, edits=[("sub", PYP, 'source_modules = ["trader.adapters.binance", "trader.marketdata"]', 'source_modules = ["trader.adapters.binance"]')]),
    dict(name="C10 AR-D-06-WS drops binance source", targets=CONTR, edits=[("sub", PYP, 'source_modules = ["trader.adapters.binance", "trader.marketdata"]', 'source_modules = ["trader.marketdata"]')]),
    dict(name="C11 AR-D-08-MD gets ignore_imports", targets=CONTR, edits=[("sub", PYP, 'id = "AR-D-08-MD"\n', 'id = "AR-D-08-MD"\nignore_imports = ["trader.marketdata.leak -> trader.adapters"]\n')]),
    dict(name="C12 AR-D-08-MD source narrowed to trader.marketdata.hub", targets=CONTR, edits=[("sub", PYP, 'source_modules = ["trader.marketdata"]\nforbidden_modules = ["trader.adapters", "trader.admin", "trader.config"]', 'source_modules = ["trader.marketdata.hub"]\nforbidden_modules = ["trader.adapters", "trader.admin", "trader.config"]')]),
    # grants / packages / plumbing
    dict(name="G01 Grant.matches ignores detail", targets=FAST, edits=[("sub", SCOPE, "return (finding.path, finding.rule, finding.detail) == (self.path, self.rule, self.detail)", "return (finding.path, finding.rule) == (self.path, self.rule)")]),
    dict(name="G02 new_restricted_grants uses equality", targets=FAST, edits=[("sub", SCOPE, "not any(grant is old for old in earlier)", "grant not in earlier")]),
    dict(name="G03 PHASE_3_PACKAGES opens trader.risk", targets=FAST, edits=[("sub", SCOPE, 'PHASE_3_PACKAGES = frozenset({"trader.marketdata", "trader.sys.marketcheck"})', 'PHASE_3_PACKAGES = frozenset({"trader.marketdata", "trader.sys.marketcheck", "trader.risk"})')]),
    dict(name="G04 test_tripwires CODE_PACKAGES drops PHASE_3_PACKAGES", targets=FAST, edits=[("sub", "tests/architecture/test_tripwires.py", "CODE_PACKAGES = STEP_1B_PACKAGES | PHASE_2_PACKAGES | PHASE_3_PACKAGES", "CODE_PACKAGES = STEP_1B_PACKAGES | PHASE_2_PACKAGES")]),
    dict(name="G05 test_tripwires ALL_GRANTS drops PHASE_3_GRANTS", targets=FAST, edits=[("sub", "tests/architecture/test_tripwires.py", "ALL_GRANTS = PHASE_2_GRANTS + PHASE_3_GRANTS", "ALL_GRANTS = PHASE_2_GRANTS")]),
    dict(name="G06 code in empty package trader.risk", targets=FAST, edits=[("new", "src/trader/risk/leak.py", "X = 1\n")]),
    dict(name="G07 code directly in trader.sys", targets=FAST, edits=[("new", "src/trader/sys/leak.py", "X = 1\n")]),
    dict(name="G08 stale PHASE_3 grant (imports socket in ws_transport)", targets=FAST, edits=[("sub", SCOPE, "        \"the only module that speaks WebSocket; read-only public streams\",\n    ),\n)", "        \"the only module that speaks WebSocket; read-only public streams\",\n    ),\n    Grant(\"src/trader/adapters/base/transport/ws_transport.py\", \"SCOPE-NET\", \"imports socket\", f\"{_PHASE_3}\", \"x\"),\n)")]),
    dict(name="G09 PHASE_3 grant row removed (table empty)", targets=FAST, edits=[("sub", SCOPE, "PHASE_3_GRANTS: tuple[Grant, ...] = (", "PHASE_3_GRANTS: tuple[Grant, ...] = ()\n_UNUSED: tuple[Grant, ...] = (")]),
]
