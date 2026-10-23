"""The pinned help page of each venue's API-key management (L0 data): the only external link the
venue card and the connect wizard ever show.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV3,
    ``VENUE_LINKS``, and section 10 item U-15 "the exact API-management URLs per venue": "MV3 reads
    each official help page"; task MV28: "the three external links are pinned"), and the Kraken
    plan's rule KC31 (.cache/kr-design/PLAN.md: an MV task that meets a total table keyed by
    ``VenueId`` before its Kraken twin has run adds a fail-closed Kraken row).
Filled in: multi-venue task MV3. A recorded departure from the plan text, which places
    ``VENUE_LINKS`` in ``venue_status``: the addresses name the venues' hosts in lower case, which
    the static rule VEN-4 (tests/architecture/test_venue_static.py) keeps out of every
    ``venue*.py`` module, so the table lives here and ``venue_status`` re-exports and renders it
    (the departure task MV2 recorded for ``binance_keys``, for the same reason).

Each row is the venue's own official help page that explains how to make and manage an API key,
read on 2026-10-23 (official pages only, no login, no key, no account):

* Binance: "How to Create API Keys on Binance?" (Binance Support FAQ, last updated 2025-03-20). It
  gives the way to the page (the profile icon, Account, API Management, Create API) and no address
  of the management page itself, which is why the rows are the help pages and not the management
  pages (U-15).
* Bybit: "How to Create Your API Key?" (Bybit Help Center, API Guide, last updated 2025-11-25). It
  names the management page, https://www.bybit.com/app/user/api-management, and says a key can be
  made on the website only.
* OKX: "OKX API FAQ" (OKX Support center, published 2024-09-20, updated 2026-09-28), section "How
  do I create an API key?" (the profile, API and connections, Create API key).
* Kraken: no row yet (None, the KC31 placeholder): the venue card says "being built" and offers no
  connect while a venue has no pinned link. Task KR3 fills the row (its plan settled the Kraken
  page https://support.kraken.com/hc/en-us/articles/360022839451 on 2026-10-16, shown together
  with the key-creation text of LA-KR8, because that page leaves out the IP step).

A link never comes from data, a venue's answer or an e-mail: the table is the only source, and the
renderer (``venue_status.anchor_html``) takes a venue, never an address.

No I/O, no clock, no configuration value.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from trader_domain.venues import VenueId

__all__ = ["LINKS_READ_ON", "VENUE_LINKS", "VenueLink"]

LINKS_READ_ON: Final = "2026-10-23"
"""The day every pinned page was read (ISO 8601)."""
_SCHEME: Final = "https://"
_UNSAFE: Final = frozenset("\"'<>`\\")


@dataclass(frozen=True, slots=True)
class VenueLink:
    """The official help page of one venue's API-key management, as read: its address, its title
    and the date the page itself gives (``updated``, ISO 8601).

    Raises (on construction):
        TypeError: a field is not of its type.
        ValueError: the address is not https, holds white space or a character that could leave an
            HTML attribute; or the title or date is empty or not printable.
    """

    venue: VenueId
    url: str
    title: str
    updated: str

    def __post_init__(self) -> None:
        """Refuse a row that could not be shown safely."""
        if not isinstance(self.venue, VenueId):
            raise TypeError("not a venue")
        if not all(isinstance(value, str) for value in (self.url, self.title, self.updated)):
            raise TypeError("the address, the title and the date are text")
        url = self.url
        if (
            not url.startswith(_SCHEME)
            or len(url) == len(_SCHEME)
            or not url.isascii()
            or not url.isprintable()
            or any(character.isspace() or character in _UNSAFE for character in url)
        ):
            raise ValueError("a pinned link is a plain https address")
        if not self.title.strip() or not self.title.isprintable():
            raise ValueError("a pinned link has a printable title")
        if not self.updated.strip() or not self.updated.isprintable():
            raise ValueError("a pinned link has the date its page gives")


VENUE_LINKS: Final[Mapping[VenueId, VenueLink | None]] = MappingProxyType(
    {
        VenueId.BINANCE: VenueLink(
            venue=VenueId.BINANCE,
            url="https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072",
            title="How to Create API Keys on Binance?",
            updated="2025-03-20",
        ),
        VenueId.BYBIT: VenueLink(
            venue=VenueId.BYBIT,
            url="https://www.bybit.com/en/help-center/article/How-to-create-your-API-key",
            title="How to Create Your API Key?",
            updated="2025-11-25",
        ),
        VenueId.OKX: VenueLink(
            venue=VenueId.OKX,
            url="https://www.okx.com/help/api-faq",
            title="OKX API FAQ",
            updated="2026-09-28",
        ),
        VenueId.KRAKEN: None,
    }
)
"""The pinned help page of each venue (a total table, in ``VenueId`` order; None: no page pinned
yet, so the card offers no connect)."""
