from pathlib import Path

path = Path("tests/unit/boundary/test_scope_rule.py")
text = path.read_text(encoding="utf-8")

fetch_old = '    ("urlopen with a verb", "urlopen(url, method=\'delete\')\\n"),\n'
fetch_new = '    ("fetch with a verb", "fetch(url, method=\'delete\')\\n"),\n'
assert fetch_old in text
text = text.replace(fetch_old, fetch_new)

anchor = (
    '    ("user data and a stream apart", "user_data = 1\\ndata_stream = 2\\nuser_stream = 3\\n"),\n'
    "]\n"
)
assert anchor in text

addition = r'''    ("user data and a stream apart", "user_data = 1\ndata_stream = 2\nuser_stream = 3\n"),
    # reads and field names that the Phase 2 code uses and that a write rule must leave alone
    (
        "read paths next to write paths",
        (
            "A = '/fapi/v1/leverageBracket'\nB = '/fapi/v1/openOrders'\n"
            "C = '/fapi/v1/orderAmendment'\nD = '/fapi/v1/positionMargin/history'\n"
            "E = '/fapi/v1/openAlgoOrders'\nF = '/fapi/v1/positionSide/dual'\n"
            "G = '/dapi/v1/openOrders'\nH = '/fapi/v1/depth'\nI = '/fapi/v1/klines'\n"
        ),
    ),
    (
        "field names of the read models",
        (
            "A = 'leverage'\nB = 'marginType'\nC = 'positionSide'\nD = 'orderId'\n"
            "E = 'newClientOrderId'\nF = 'clientOrderId'\nG = 'openOrderInitialMargin'\n"
        ),
    ),
    ("an order path without a version is not a REST write path", "A = '/order'\nB = 'order'\n"),
    ("bytes that name nothing", "A = b'GET'\nB = b'hello'\nC = b'POSTED'\nD = b'post'\n"),
    ("folded strings that name nothing", "A = 'a' + 'b'\nB = 'POS' + 'T '\nC = 'PO' + 'ST_X'\n"),
    ("upper case names that only contain a verb", "POSTED = 2\nDELETED = 3\nPUTS = 4\n"),
    ("lower case verbs as names", "post = 1\nput = 2\ndelete = 3\npatch = 4\n"),
    # a method named like a write verb, on a receiver that is not an HTTP client
    (
        "calls with a write verb on another receiver",
        (
            "queue.put(item)\nself._events.put(item)\nasyncio.Queue().put(item)\n"
            "self._vault.delete(name)\nctx.keys.delete(label)\nself._backend.delete(target)\n"
            "store.delete(key)\nself._sessions.put(item)\nrequests_total.put(1)\n"
        ),
    ),
    (
        "HTTP calls that read",
        (
            "client.get(url)\nsession.head(url)\nconn.request('GET', url)\n"
            "client.request('get', url)\nconn.send('options', url)\nsession.close()\n"
        ),
    ),
    ("a verb that is not an argument of a request call", "queue.put('post')\nnames = ['delete']\n"),
    ("a method named like a verb is only defined", "class A:\n    def delete(self, name): ...\n"),
]
'''
text = text.replace(anchor, addition)
path.write_text(text, encoding="utf-8")
print("ok")
