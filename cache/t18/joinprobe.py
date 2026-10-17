import sys
sys.path.insert(0, ".")
from tests.integration.marketdata.test_replay_spot_rule import played, book_health
r = played("lgelectronicsusdt_prev_id")
print(book_health(r).join)
