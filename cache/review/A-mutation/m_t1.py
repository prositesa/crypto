"""T1 mutants: SCOPE-STREAM rule, Phase 3 grants, the two import contracts."""

SCOPE = "tests/architecture/rules/scope.py"
CONTR = "tests/architecture/rules/contracts.py"
PYPROJ = "pyproject.toml"
SCOPE_TESTS = ["tests/unit/boundary/test_scope_rule.py", "tests/architecture/test_tripwires.py"]
CONTRACT_TESTS = ["tests/architecture/test_import_contracts.py"]
UNIT_ONLY = ["tests/unit/boundary/test_scope_rule.py"]


def s(mid, old, new, what, nth=None, tests=None):
    return {"id": mid, "area": "T1", "file": SCOPE, "old": old, "new": new, "what": what,
            "tests": tests or SCOPE_TESTS, "nth": nth}


def c(mid, old, new, what, nth=None):
    return {"id": mid, "area": "T1", "file": CONTR, "old": old, "new": new, "what": what,
            "tests": CONTRACT_TESTS, "nth": nth}


def t(mid, old, new, what, nth=None):
    return {"id": mid, "area": "T1", "file": PYPROJ, "old": old, "new": new, "what": what,
            "tests": CONTRACT_TESTS, "nth": nth}


STREAM_RE_OLD = 'r"(?i)listen_?key|userdatastream|user_data_stream|/private\\b|ws-fapi"'

MUTANTS = [
    s("G01", 'r"(?i)listen_?key|userdatastream|', 'r"(?i)userdatastream|', "SCOPE-STREAM: listenKey literal no longer flagged"),
    s("G02", "|userdatastream|user_data_stream|", "|user_data_stream|", "SCOPE-STREAM: userDataStream literal no longer flagged"),
    s("G03", "|userdatastream|user_data_stream|", "|userdatastream|", "SCOPE-STREAM: user_data_stream literal no longer flagged"),
    s("G04", "|/private\\b|ws-fapi", "|ws-fapi", "SCOPE-STREAM: /private path no longer flagged"),
    s("G05", "|/private\\b|ws-fapi\"", "|/private\\b\"", "SCOPE-STREAM: ws-fapi host no longer flagged"),
    s("G06", "\\border\\.(place|modify|cancel|status)\\b", "\\border\\.(place|modify|status)\\b", "SCOPE-STREAM: order.cancel no longer flagged"),
    s("G07", "\\border\\.(place|modify|cancel|status)\\b", "\\border\\.(modify|cancel|status)\\b", "SCOPE-STREAM: order.place no longer flagged"),
    s("G08", "|\\balgoorder\\.", "", "SCOPE-STREAM: algoOrder. no longer flagged"),
    s("G09", "|account\\.position|", "|", "SCOPE-STREAM: account.position no longer flagged"),
    s("G10", "|\\bsession\\.logon\"", "\"", "SCOPE-STREAM: session.logon no longer flagged"),
    s("G11", '_STREAM_WRITE_VERBS = frozenset({"POST", "PUT", "DELETE", "PATCH"})', '_STREAM_WRITE_VERBS = frozenset({"PUT", "DELETE", "PATCH"})', "SCOPE-STREAM: POST no longer flagged"),
    s("G12", '_STREAM_WRITE_VERBS = frozenset({"POST", "PUT", "DELETE", "PATCH"})', '_STREAM_WRITE_VERBS = frozenset({"POST", "DELETE", "PATCH"})', "SCOPE-STREAM: PUT no longer flagged"),
    s("G13", '_STREAM_WRITE_VERBS = frozenset({"POST", "PUT", "DELETE", "PATCH"})', '_STREAM_WRITE_VERBS = frozenset({"POST", "PUT", "PATCH"})', "SCOPE-STREAM: DELETE no longer flagged"),
    s("G14", '_STREAM_WRITE_VERBS = frozenset({"POST", "PUT", "DELETE", "PATCH"})', '_STREAM_WRITE_VERBS = frozenset({"POST", "PUT", "DELETE"})', "SCOPE-STREAM: PATCH no longer flagged"),
    s("G15", '_STREAM_IDENTIFIER = re.compile(r"(?i)listen_?key|user_?data_?stream")', '_STREAM_IDENTIFIER = re.compile(r"(?i)listen_?key")', "SCOPE-STREAM: user-data-stream identifier no longer flagged"),
    s("G16", '_STREAM_IDENTIFIER = re.compile(r"(?i)listen_?key|user_?data_?stream")', '_STREAM_IDENTIFIER = re.compile(r"(?i)user_?data_?stream")', "SCOPE-STREAM: listenKey identifier no longer flagged"),
    s("G17", '_STREAM_IDENTIFIER = re.compile(r"(?i)listen_?key|user_?data_?stream")', '_STREAM_IDENTIFIER = re.compile(r"listen_?key|user_?data_?stream")', "SCOPE-STREAM: identifier match case-sensitive"),
    s("G18", '_STREAM_STRING = re.compile(\n    r"(?i)', '_STREAM_STRING = re.compile(\n    r"', "SCOPE-STREAM: string match case-sensitive"),
    s("G19", "            and id(node) not in skip\n            and not _WHITESPACE.search(node.value)", "            and not _WHITESPACE.search(node.value)", "SCOPE-STREAM: docstrings scanned", nth=None),
    s("G20", "            and not _WHITESPACE.search(node.value)\n            and (_STREAM_STRING", "            and (_STREAM_STRING", "SCOPE-STREAM: prose sentences scanned"),
    s("G21", "    (ast.Attribute, (\"attr\",)),\n", "", "identifiers: attributes not scanned"),
    s("G22", "    (ast.arg, (\"arg\",)),\n", "", "identifiers: parameters not scanned"),
    s("G23", "    (ast.keyword, (\"arg\",)),\n", "", "identifiers: keyword arguments not scanned"),
    s("G24", "    (ast.alias, (\"name\", \"asname\")),\n", "    (ast.alias, (\"name\",)),\n", "identifiers: import aliases (as) not scanned"),
    s("G25", "    (ast.FunctionDef, (\"name\",)),\n    (ast.AsyncFunctionDef, (\"name\",)),\n", "    (ast.FunctionDef, (\"name\",)),\n", "identifiers: async function names not scanned"),
    s("G26", "    (ast.ClassDef, (\"name\",)),\n", "", "identifiers: class names not scanned"),
    s("G27", "    (ast.Name, (\"id\",)),\n", "", "identifiers: plain names not scanned"),
    s("G28", "    (ast.ImportFrom, (\"module\",)),\n", "", "identifiers: from-import module not scanned"),
    s("G29", "    if isinstance(node, ast.Global | ast.Nonlocal):\n        found.extend(node.names)\n", "", "identifiers: global/nonlocal not scanned"),
    s("G30", "    findings += _stream_findings(tree, label)\n", "", "scan_scope_law does not run the stream rule"),
    s("G31", "    {\"SCOPE-TRADE\", \"SCOPE-CRED\", \"SCOPE-PROC\", \"SCOPE-LATER\", \"SCOPE-STREAM\"}", "    {\"SCOPE-TRADE\", \"SCOPE-CRED\", \"SCOPE-PROC\", \"SCOPE-LATER\"}", "SCOPE-STREAM can be granted"),
    s("G32", "if grant.rule in RESTRICTED_GRANT_RULES and not any(grant is old for old in earlier)", "if grant.rule in RESTRICTED_GRANT_RULES and grant not in earlier", "new grants compared by equality not identity"),
    s("G33", "PHASE_3_PACKAGES = frozenset({\"trader.marketdata\", \"trader.sys.marketcheck\"})", "PHASE_3_PACKAGES = frozenset({\"trader.marketdata\", \"trader.sys.marketcheck\", \"trader.risk\"})", "a later engine package is declared Phase 3"),
    s("G34", "    return [finding for finding in findings if not any(grant.matches(finding) for grant in grants)]", "    return [finding for finding in findings if any(grant.matches(finding) for grant in grants)]", "apply_grants inverted"),
    s("G35", "    return [grant for grant in grants if not any(grant.matches(finding) for finding in findings)]", "    return [grant for grant in grants if any(grant.matches(finding) for finding in findings)]", "unused_grants inverted"),
    s("G36", "phase = re.compile(rf\"Phases?\\s+{number}(?!\\d)\")", "phase = re.compile(rf\"Phases?\\s+{number}\")", "names_phase matches a prefix of the number"),
    s("G37", "findings.append(Violation(label, line, \"SCOPE-STREAM\", f\"literal {node.value[:60]!r}\"))", "findings.append(Violation(label, line, \"SCOPE-STREAM\", f\"literal {node.value!r}\"))", "stream literal not shortened"),
    s("G38", "        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-NET\", \"imports websockets\",", "        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-NET\", \"imports socket\",", "the websockets grant names another finding"),
    s("G39", "    Grant(\n        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-NET\", \"imports websockets\",\n        f\"{_PHASE_3}; AR-D-06; AR-T-05\",\n        \"the only module that speaks WebSocket; read-only public streams\",\n    ),\n)  # fmt: skip",
      "    Grant(\n        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-NET\", \"imports websockets\",\n        f\"{_PHASE_3}; AR-D-06; AR-T-05\",\n        \"the only module that speaks WebSocket; read-only public streams\",\n    ),\n    Grant(\n        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-STREAM\", \"literal 'x'\",\n        f\"{_PHASE_3}; AR-D-06\",\n        \"a stream grant\",\n    ),\n)  # fmt: skip", "a SCOPE-STREAM grant is added to Phase 3"),
    s("G40", "    Grant(\n        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-NET\", \"imports websockets\",\n        f\"{_PHASE_3}; AR-D-06; AR-T-05\",\n        \"the only module that speaks WebSocket; read-only public streams\",\n    ),\n)  # fmt: skip",
      "    Grant(\n        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-NET\", \"imports websockets\",\n        f\"{_PHASE_3}; AR-D-06; AR-T-05\",\n        \"the only module that speaks WebSocket; read-only public streams\",\n    ),\n    Grant(\n        f\"{_TRANSPORT}/parse_stream.py\", \"SCOPE-NET\", \"imports socket\",\n        f\"{_PHASE_3}; AR-D-06\",\n        \"a second network grant\",\n    ),\n)  # fmt: skip", "a stale extra network grant is added to Phase 3"),
    s("G41", "    Grant(\n        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-NET\", \"imports websockets\",\n        f\"{_PHASE_3}; AR-D-06; AR-T-05\",\n        \"the only module that speaks WebSocket; read-only public streams\",\n    ),\n)  # fmt: skip",
      "    Grant(\n        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-NET\", \"imports websockets\",\n        f\"{_PHASE_3}; AR-D-06; AR-T-05\",\n        \"the only module that speaks WebSocket; read-only public streams\",\n    ),\n    Grant(\n        f\"{_TRANSPORT}/ws_transport.py\", \"SCOPE-TRADE\", \"defines place_order\",\n        f\"{_PHASE_3}; AR-D-06\",\n        \"a trade grant\",\n    ),\n)  # fmt: skip", "a SCOPE-TRADE grant is added to Phase 3"),
    c("G42", "            \"forbidden_modules\": frozenset({\"trader.adapters\", \"trader.admin\", \"trader.config\"}),", "            \"forbidden_modules\": frozenset({\"trader.adapters\", \"trader.admin\"}),", "contracts.py pin of AR-D-08-MD drops trader.config"),
    c("G43", "        scalars={\"allow_indirect_imports\": False},", "        scalars={\"allow_indirect_imports\": True},", "contracts.py pin of AR-D-08-MD allows indirect imports"),
    c("G44", "WEBSOCKET_LIBRARIES = frozenset({\"websockets\", \"socket\", \"ssl\"})", "WEBSOCKET_LIBRARIES = frozenset({\"websockets\", \"socket\"})", "contracts.py pin of AR-D-06-WS drops ssl"),
    c("G45", "        fixture={\"trader/marketdata/leak.py\": \"import websockets\\n\"},", "        fixture={\"trader/marketdata/leak.py\": \"import json\\n\"},", "AR-D-06-WS fixture no longer violates"),
    c("G46", "        fixture={\"trader/marketdata/leak.py\": \"import trader.adapters.binance\\n\"},", "        fixture={\"trader/marketdata/leak.py\": \"import json\\n\"},", "AR-D-08-MD fixture no longer violates"),
    c("G47", "            \"source_modules\": frozenset({\"trader.adapters.binance\", \"trader.marketdata\"}),", "            \"source_modules\": frozenset({\"trader.adapters.binance\"}),", "contracts.py pin of AR-D-06-WS drops trader.marketdata"),
    c("G48", "WEBSOCKET_IMPLEMENTATION = \"trader.adapters.base.transport.ws_transport\"", "WEBSOCKET_IMPLEMENTATION = \"trader.adapters.base.transport.ws_transpor\"", "contracts.py names a module that does not exist"),
    t("G49", "forbidden_modules = [\"trader.adapters\", \"trader.admin\", \"trader.config\"]", "forbidden_modules = [\"trader.adapters\", \"trader.admin\"]", "pyproject AR-D-08-MD drops trader.config"),
    t("G50", "forbidden_modules = [\"trader.adapters\", \"trader.admin\", \"trader.config\"]", "forbidden_modules = [\"trader.admin\", \"trader.config\"]", "pyproject AR-D-08-MD drops trader.adapters"),
    t("G51", "forbidden_modules = [\"trader.adapters\", \"trader.admin\", \"trader.config\"]\n# Indirect imports are checked on purpose (false, and pinned to false by the test): a later engine\n# that imports trader.marketdata must not reach trader.adapters through it, or AR-R-01-ENG would be\n# broken by the back door.\nallow_indirect_imports = false", "forbidden_modules = [\"trader.adapters\", \"trader.admin\", \"trader.config\"]\nallow_indirect_imports = true", "pyproject AR-D-08-MD allows indirect imports"),
    t("G52", "forbidden_modules = [\"trader.adapters\", \"trader.admin\", \"trader.config\"]\n# Indirect imports are checked on purpose (false, and pinned to false by the test): a later engine\n# that imports trader.marketdata must not reach trader.adapters through it, or AR-R-01-ENG would be\n# broken by the back door.\nallow_indirect_imports = false", "forbidden_modules = [\"trader.adapters\", \"trader.admin\", \"trader.config\"]", "pyproject AR-D-08-MD leaves allow_indirect_imports to the default (true)"),
    t("G53", "forbidden_modules = [\"websockets\", \"socket\", \"ssl\", \"trader.adapters.base.transport.ws_transport\"]", "forbidden_modules = [\"socket\", \"ssl\", \"trader.adapters.base.transport.ws_transport\"]", "pyproject AR-D-06-WS drops websockets"),
    t("G54", "forbidden_modules = [\"websockets\", \"socket\", \"ssl\", \"trader.adapters.base.transport.ws_transport\"]", "forbidden_modules = [\"websockets\", \"socket\", \"ssl\"]", "pyproject AR-D-06-WS drops ws_transport"),
    t("G55", "source_modules = [\"trader.adapters.binance\", \"trader.marketdata\"]", "source_modules = [\"trader.adapters.binance\"]", "pyproject AR-D-06-WS drops trader.marketdata"),
    t("G56", "# Direct imports only, like AR-D-06-SEAM: the codec and the hub may import the L0 stream seam and the\n# package trader.adapters.base.transport (models, settings); only ws_transport itself imports websockets.\nallow_indirect_imports = true", "allow_indirect_imports = false", "pyproject AR-D-06-WS checks indirect imports"),
    t("G57", "# Direct imports only, like AR-D-06-SEAM: the codec and the hub may import the L0 stream seam and the\n# package trader.adapters.base.transport (models, settings); only ws_transport itself imports websockets.\nallow_indirect_imports = true", "", "pyproject AR-D-06-WS leaves allow_indirect_imports to the default"),
    t("G58", "source_modules = [\"trader.marketdata\"]\nforbidden_modules = [\"trader.adapters\"", "source_modules = [\"trader.marketdata\", \"trader.sys.marketcheck\"]\nforbidden_modules = [\"trader.adapters\"", "pyproject AR-D-08-MD adds an extra source"),
]
