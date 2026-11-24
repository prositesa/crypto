from trader.config.settings import Settings
from trader.risk.paper_config import _HistoricalSettings

def actual_settings_fulfils_read_port(value: Settings) -> _HistoricalSettings:
    return value
