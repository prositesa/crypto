import traceback

from trader.config.keys import default_registry

reg = default_registry()
key = reg.resolve("trigger.session_filter.windows_utc")
for depth in (1000, 1100, 5000, 30000):
    try:
        reg.parse_value(key, "[" * depth + "]" * depth)
    except BaseException as e:  # noqa
        tb = traceback.extract_tb(e.__traceback__)
        print(depth, type(e).__name__, [f"{f.name}:{f.lineno}" for f in tb[-4:]])
