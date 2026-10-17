from pathlib import Path

path = Path("tests/unit/boundary/test_scope_rule.py")
text = path.read_text(encoding="utf-8")

anchor = '    ("class with a verb", "class PlaceOrder: ...\\n", "SCOPE-TRADE"),\n'
assert anchor in text

addition = anchor + r'''    # a verb and a noun with other words between them (review of 2026-10-10)
    ("verb, adjective, noun", "def place_limit_order(): ...\n", "SCOPE-TRADE"),
    ("verb, adjective, noun in camel case", "def placeLimitOrder(): ...\n", "SCOPE-TRADE"),
    ("async verb, adjective, noun", "async def new_market_order(): ...\n", "SCOPE-TRADE"),
    ("new limit order", "def new_limit_order(): ...\n", "SCOPE-TRADE"),
    ("three words between", "def create_stop_limit_order(): ...\n", "SCOPE-TRADE"),
    ("four words between", "def send_reduce_only_market_order(): ...\n", "SCOPE-TRADE"),
    ("a position noun after words", "def close_the_whole_position(): ...\n", "SCOPE-TRADE"),
    ("a trade noun after words", "def execute_market_trade(): ...\n", "SCOPE-TRADE"),
    ("post an order", "def post_order(): ...\n", "SCOPE-TRADE"),
    ("put an order", "def put_order(): ...\n", "SCOPE-TRADE"),
    ("execute a trade", "def execute_trade(): ...\n", "SCOPE-TRADE"),
    ("method call with words between", "client.place_limit_order()\n", "SCOPE-TRADE"),
    # the noun first
    ("noun, then verb", "def order_place(): ...\n", "SCOPE-TRADE"),
    ("plural noun, then verb", "def orders_cancel(): ...\n", "SCOPE-TRADE"),
    ("noun, word, verb", "def order_limit_place(): ...\n", "SCOPE-TRADE"),
    ("noun first as a method call", "client.order_place()\n", "SCOPE-TRADE"),
    ("position, then modify", "def position_modify(): ...\n", "SCOPE-TRADE"),
    ("trade, then submit", "def tradeSubmit(): ...\n", "SCOPE-TRADE"),
    # a bulk write has no noun at all
    ("cancel all", "def cancel_all(): ...\n", "SCOPE-TRADE"),
    ("cancel all orders", "def cancel_all_orders(): ...\n", "SCOPE-TRADE"),
    ("cancel everything", "def cancel_everything(): ...\n", "SCOPE-TRADE"),
    ("close all positions", "def close_all_positions(): ...\n", "SCOPE-TRADE"),
    ("close all", "def close_all(): ...\n", "SCOPE-TRADE"),
    ("flatten all", "def flatten_all(): ...\n", "SCOPE-TRADE"),
    ("liquidate all", "def liquidate_all(): ...\n", "SCOPE-TRADE"),
    ("amend all", "def amend_all(): ...\n", "SCOPE-TRADE"),
    ("cancel all in camel case", "def cancelAll(): ...\n", "SCOPE-TRADE"),
    ("close all positions in camel case", "def closeAllPositions(): ...\n", "SCOPE-TRADE"),
    ("a class that cancels all", "class CancelAll: ...\n", "SCOPE-TRADE"),
    ("bulk write as a method call", "client.cancel_all()\n", "SCOPE-TRADE"),
    ("bulk write with an object as a method call", "client.cancel_all_orders()\n", "SCOPE-TRADE"),
    # a change of leverage, margin type or position mode
    ("set leverage", "def set_leverage(): ...\n", "SCOPE-TRADE"),
    ("change leverage", "def change_leverage(): ...\n", "SCOPE-TRADE"),
    ("change margin type", "def change_margin_type(): ...\n", "SCOPE-TRADE"),
    ("set margin mode", "def set_margin_mode(): ...\n", "SCOPE-TRADE"),
    ("switch position mode", "def switch_position_mode(): ...\n", "SCOPE-TRADE"),
    ("adjust leverage in camel case", "def adjustLeverage(): ...\n", "SCOPE-TRADE"),
    ("set the leverage", "def set_the_leverage(): ...\n", "SCOPE-TRADE"),
    ("setting as a method call", "client.set_leverage(5)\n", "SCOPE-TRADE"),
    ("setting a position side", "def enable_position_side(): ...\n", "SCOPE-TRADE"),
    # a name that is not defined here: a call by a plain name, an import, a name given as text
    ("call by a plain name", "submit_order()\n", "SCOPE-TRADE"),
    ("call of a bulk write by a plain name", "cancel_all()\n", "SCOPE-TRADE"),
    ("imported name", "from venue import cancel_order\n", "SCOPE-TRADE"),
    ("imported name of a bulk write", "from venue import cancel_all\n", "SCOPE-TRADE"),
    ("import that hides the name behind an alias", "from v import place_order as go\ngo()\n", "SCOPE-TRADE"),
    ("module import of a trade name", "import venue.place_order\n", "SCOPE-TRADE"),
    ("getattr with a name", "getattr(client, 'cancel_order')()\n", "SCOPE-TRADE"),
    ("getattr with a default", "getattr(client, 'place_limit_order', None)\n", "SCOPE-TRADE"),
    ("hasattr with a name", "hasattr(client, 'cancel_all')\n", "SCOPE-TRADE"),
    ("setattr with a name", "setattr(client, 'set_leverage', f)\n", "SCOPE-TRADE"),
    ("delattr with a name", "delattr(client, 'order_place')\n", "SCOPE-TRADE"),
    (
        "methodcaller with a name",
        "from operator import methodcaller\nmethodcaller('cancel_all')\n",
        "SCOPE-TRADE",
    ),
    (
        "attrgetter with a name",
        "from operator import attrgetter\nattrgetter('close_all_positions')\n",
        "SCOPE-TRADE",
    ),
'''
text = text.replace(anchor, addition)

clean_anchor = '    ("literal import of the stdlib", "__import__(\'json\')\\n"),\n]\n'
assert clean_anchor in text
clean_addition = '    ("literal import of the stdlib", "__import__(\'json\')\\n"),\n' + r'''    # cancelling is how the hub ends its tasks: a plain cancel_* or close_* is clean
    (
        "tasks and watchdogs are cancelled",
        "def cancel_tasks(): ...\ndef cancel_watchdog(): ...\ndef cancel_task(): ...\n",
    ),
    (
        "sessions and sockets are closed",
        "def close_session(): ...\ndef close_sessions(): ...\ndef close_connection(): ...\n",
    ),
    ("cancelled and closed are not verbs", "cancelled_tasks = 1\nclosed_sessions = 2\n"),
    ("the order book is not an order", "class LocalOrderBook: ...\nclass OrderBook: ...\n"),
    (
        "order book functions without a trade verb",
        "def build_order_book(): ...\ndef load_order_book(): ...\ndef apply_order_book_delta(): ...\n",
    ),
    (
        "reads of settings",
        (
            "def fetch_leverage(): ...\ndef read_margin_type(): ...\ndef parse_position_mode(): ...\n"
            "def leverage_cap(): ...\ndef margin_type_of(): ...\n"
        ),
    ),
    (
        "a noun and a word that is not a write verb",
        (
            "def order_by(): ...\ndef order_type(): ...\ndef positions_from_json(): ...\n"
            "def trade_count(): ...\ndef position_open(): ...\ndef trade_closed_at(): ...\n"
            "def order_id_of(): ...\n"
        ),
    ),
    (
        "words that only contain a verb",
        "def compost_orders(): ...\ndef input_trades(): ...\ndef presend_check(): ...\n",
    ),
    ("a setting verb without a setting noun", "def set_timeout(): ...\ndef update_cache(): ...\n"),
    ("trade verbs far from any noun", "def create_one_two_three_four_five_order(): ...\n"),
    (
        "names given as text that are not trade names",
        "getattr(conn, 'set_authorizer', None)\nhasattr(conn, 'setconfig')\ngetattr(e, 'errno')\n",
    ),
    ("imports of constants that name a READ endpoint", "from venue import COIN_M_OPEN_ORDERS\n"),
    ("a trade name used as plain text", "name = 'place_order'\nnames = ('cancel_all', 'set_leverage')\n"),
]
'''
text = text.replace(clean_anchor, clean_addition)
path.write_text(text, encoding="utf-8")
print("ok")
