"""The pinned API-key pages of each venue (L0 data): the only external links the venue card and the
connect wizard ever show.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV3,
    ``VENUE_LINKS``, and section 10 item U-15 "the exact API-management URLs per venue": "MV3 reads
    each official help page"; task MV28: "the three external links are pinned"), the user's row
    "Per-exchange trading switches and easy key connect and renewal in the portal" of
    docs/spec/readme-answers.md ("a direct link to that exchange's API-management page"), and the
    Kraken plan's rule KC31 (.cache/kr-design/PLAN.md: an MV task that meets a total table keyed by
    ``VenueId`` before its Kraken twin has run adds a fail-closed Kraken row).
Filled in: multi-venue task MV3. A recorded departure from the plan text, which places
    ``VENUE_LINKS`` in ``venue_status``: the addresses name the venues' hosts in lower case, which
    the static rule VEN-4 (tests/architecture/test_venue_static.py) keeps out of every
    ``venue*.py`` module, so the table lives here and ``venue_status`` re-exports and renders it
    (the departure task MV2 recorded for ``binance_keys``, for the same reason).

Each row carries two pages, both read on 2026-10-23 from official pages only (no login, no key, no
account; evidence: .cache/claude-85437152/mv3/pages and pages-r2/EVIDENCE.md in the worktree):

* ``manage_url``: his API-management page on the venue's site (a page that asks him to log in),
  the direct link of the user's row, at the address an official page states (U-15);
* ``help_url``: the venue's own help page on making and managing a key, with its ``title`` and the
  date the page gives (``updated``).

* Binance: management page https://www.binance.com/en/my/settings/api-management, the link of
  "API Management" in the FAQ "How to Generate an Ed25519 Key Pair to Send API Requests on
  Binance" (published 2023-07-11; the program's Binance key is Ed25519). Help page: "How to Create
  API Keys on Binance?" (Binance Support FAQ, last updated 2025-03-20), which gives the way to the
  page (Account, API Management, Create API) but not its address. binance.com serves no page to a
  plain download, so both readings are the fetch tool's quoted answers (pages-r2/EVIDENCE.md); the
  lane D file MV-13 (.cache/verify-20261023/mv-kr/) cites the same help page and date.
* Bybit: management page https://www.bybit.com/app/user/api-management, the "Mainnet account
  settings URL" of the help page "How to Create Your API Key?" (Bybit Help Center, API Guide, last
  updated 2025-11-25), which also says a key can be made on the website only.
* OKX: management page https://www.okx.com/account/my-api, the "my api page" that the OKX API v5
  documentation names in its section "API key Creation". Help page: "OKX API FAQ" (OKX Support
  center, published 2024-09-20, updated 2026-09-28), section "How do I create an API key?" (the
  profile, API and connections, Create API key).
* Kraken: no row yet (None, the KC31 placeholder): the venue card says "being built" and offers no
  connect while a venue has no pinned row. Task KR3 fills the row here, with both pages (its plan
  settled the help page https://support.kraken.com/hc/en-us/articles/360022839451 on 2026-10-16,
  shown together with the key-creation text of LA-KR8, because that page leaves out the IP step),
  and its own SCOPE-URL grant rows beside MV3's in tests/architecture/rules/scope_mv.py.

A link never comes from data, a venue's answer or an e-mail: the table is the only source, and the
renderer (``venue_status.anchor_html``) takes a venue and a ``LinkPage``, never an address.

No I/O, no clock, no configuration value.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.venues import VenueId

__all__ = ["LINKS_READ_ON", "VENUE_LINKS", "LinkPage", "VenueLink"]

LINKS_READ_ON: Final = "2026-10-23"
"""The day every pinned page was read (ISO 8601)."""
_SCHEME: Final = "https://"
_UNSAFE: Final = frozenset("\"'<>`\\")


class LinkPage(StrEnum):
    """Which page of a venue's row: MANAGE, his API-management page (the card's and the wizard's
    direct link); HELP, the venue's help page on making a key."""

    MANAGE = "MANAGE"
    HELP = "HELP"


def _plain_https(url: str) -> bool:
    return (
        url.startswith(_SCHEME)
        and len(url) > len(_SCHEME)
        and url.isascii()
        and url.isprintable()
        and not any(character.isspace() or character in _UNSAFE for character in url)
    )


@dataclass(frozen=True, slots=True)
class VenueLink:
    """The pinned API-key pages of one venue, as read: his API-management page (``manage_url``),
    and the venue's help page on making a key (``help_url``) with its title and the date the page
    itself gives (``updated``, ISO 8601).

    Raises (on construction):
        TypeError: a field is not of its type.
        ValueError: an address is not https, holds white space or a character that could leave an
            HTML attribute; or the title or date is empty or not printable.
    """

    venue: VenueId
    manage_url: str
    help_url: str
    title: str
    updated: str

    def __post_init__(self) -> None:
        """Refuse a row that could not be shown safely."""
        if not isinstance(self.venue, VenueId):
            raise TypeError("not a venue")
        texts: tuple[object, ...] = (self.manage_url, self.help_url, self.title, self.updated)
        if not all(isinstance(value, str) for value in texts):
            raise TypeError("the addresses, the title and the date are text")
        if not (_plain_https(self.manage_url) and _plain_https(self.help_url)):
            raise ValueError("a pinned link is a plain https address")
        if not self.title.strip() or not self.title.isprintable():
            raise ValueError("a pinned link has a printable title")
        if not self.updated.strip() or not self.updated.isprintable():
            raise ValueError("a pinned link has the date its page gives")

    def address(self, page: LinkPage) -> str:
        """The address of ``page``.

        Raises:
            TypeError: ``page`` is not a ``LinkPage``.
        """
        if not isinstance(page, LinkPage):
            raise TypeError("not a link page")
        return self.manage_url if page is LinkPage.MANAGE else self.help_url


VENUE_LINKS: Final[Mapping[VenueId, VenueLink | None]] = MappingProxyType(
    {
        VenueId.BINANCE: VenueLink(
            venue=VenueId.BINANCE,
            manage_url="https://www.binance.com/en/my/settings/api-management",
            help_url="https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072",
            title="How to Create API Keys on Binance?",
            updated="2025-03-20",
        ),
        VenueId.BYBIT: VenueLink(
            venue=VenueId.BYBIT,
            manage_url="https://www.bybit.com/app/user/api-management",
            help_url="https://www.bybit.com/en/help-center/article/How-to-create-your-API-key",
            title="How to Create Your API Key?",
            updated="2025-11-25",
        ),
        VenueId.OKX: VenueLink(
            venue=VenueId.OKX,
            manage_url="https://www.okx.com/account/my-api",
            help_url="https://www.okx.com/help/api-faq",
            title="OKX API FAQ",
            updated="2026-09-28",
        ),
        VenueId.KRAKEN: None,
    }
)
"""The pinned pages of each venue (a total table, in ``VenueId`` order; None: nothing pinned yet,
so the card offers no connect)."""
