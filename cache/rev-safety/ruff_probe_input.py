import datetime
import time
from decimal import Decimal


def f(path: str) -> float:
    handle = open(path)  # no encoding
    text = handle.read()
    now = datetime.datetime.now()
    later = time.time()
    value = 3.5 * 42
    price = float("1.5")
    return value + len(text) + later + now.second + price + 7
