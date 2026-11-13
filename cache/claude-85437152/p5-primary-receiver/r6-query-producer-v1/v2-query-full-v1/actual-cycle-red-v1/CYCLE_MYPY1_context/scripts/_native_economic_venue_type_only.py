from trader.adapters.paper.venue import PaperVenue
from trader.store.repos.paper import PaperRepository, _NativeEconomicVenue
from trader_domain.paper_ports import PaperSaved

def original_venue_satisfies_private_protocol(value: PaperVenue) -> _NativeEconomicVenue:
    return value

async def original_call_is_compatible(paper: PaperRepository, venue: PaperVenue) -> PaperSaved | None:
    return await paper.native_economic_operation(venue, "type-only", object())
