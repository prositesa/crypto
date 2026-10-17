from pathlib import Path

p = Path("src/trader/admin/ctl/market_real_wiring.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub(
    '''# --- the small parts the hub is handed''',
    '''def production_market_config(config: ConfigValues | None = None) -> MarketConfig:
    """The numbers of the market group with ``config`` (default: the registry defaults).

    Until ``core.db`` rows exist (Phase 5) nothing can store another value, so the default IS the
    value in force; a stored value reaches the hub through this same call.

    Raises:
        ConfigError: a key has no value.
        ValueError: a value is out of range for the hub.
    """
    values = RegistryDefaults() if config is None else config
    return market_config(values, production_read_settings(values))


# --- the small parts the hub is handed''',
)
sub(
    '''        values = RegistryDefaults() if config is None else config
        read = production_read_settings(values)
        return cls(market_config(values, read), read)''',
    '''        values = RegistryDefaults() if config is None else config
        read = production_read_settings(values)
        return cls(market_config(values, read), read)''',
)
p.write_text(s, encoding="utf-8", newline="\n")
