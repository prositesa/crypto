F = "src/trader_domain/stream_seam.py"
TESTS = ["tests/unit/domain/test_stream_seam.py", "tests/contract/stream/test_fake_transport.py"]
def q(mid, old, new, what):
    return {"id": mid, "area": "T2-plant", "file": F, "old": old, "new": new, "what": what, "tests": TESTS, "nth": None}
MUTANTS = [
    q("V23b", '    MARKET = "MARKET"\n', '    MARKET = "MARKET"\n    PRIVATE = "PRIVATE"\n', "StreamRoute gets a PRIVATE member"),
    q("V24b", '    PUBLIC = "PUBLIC"\n\n\nclass StreamRoute', '    PUBLIC = "PUBLIC"\n    PRIVATE = "PRIVATE"\n\n\nclass StreamRoute', "StreamAccess gets a PRIVATE member"),
    q("V25b", '    LIST_SUBSCRIPTIONS = "LIST_SUBSCRIPTIONS"\n', '    LIST_SUBSCRIPTIONS = "LIST_SUBSCRIPTIONS"\n    LIST_PROPERTIES = "LIST_PROPERTIES"\n', "ControlMethod gets a fourth method"),
    q("V26b", '    PUBLIC = "PUBLIC"\n    MARKET = "MARKET"\n', '    PUBLIC = "PUBLIC"\n    MARKET = "MARKET"\n    LEGACY = "LEGACY"\n', "StreamRoute gets a LEGACY member without a path"),
    q("V27b", '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream"}', '{StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream/"}', "route path gets a trailing slash"),
]
