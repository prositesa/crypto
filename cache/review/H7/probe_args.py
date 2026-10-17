"""Scratch (H7): can a symbol shown with backslash escapes be typed back into a command?"""

from trader.admin.ctl.market_args import MarketUsageError, parse_book_arguments

shown = "\\u9f99\\u867eUSDT"  # what the universe prints for the Chinese-named symbol
print("text typed:", shown)
try:
    parse_book_arguments([shown])
    print("accepted")
except MarketUsageError:
    print("usage error: the escaped text shown by the program is not accepted as a symbol")
