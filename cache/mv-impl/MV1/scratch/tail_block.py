class MarketFacts(_Input):
    """Everything the engine reads about the market of one instrument.

    ``venue`` and ``symbol`` name the instrument (``key``). ``mark`` and the ``last_price`` (with
    its moment) are None when not known; ``quality`` is always given (the hub never returns no
    verdict) and is a verdict on this same instrument; ``series`` is the statistics series (1h);
    ``sessions`` are the schedule segments of the underlying's group around now, with the moment
    the schedule was read, both None when not supplied (a crypto underlying has no schedule);
    ``integrity`` is None while its producer does not exist.
    """

    symbol: Symbol
    venue: ContractVenue
    mark: MarkSample | None
    last_price: Positive | None
    last_price_as_of_utc_ns: TimeNs | None
    quality: SymbolQuality
    liquidity: LiquidityFacts
    series: SeriesCompleteness | None
    sessions: tuple[SessionSegment, ...] | None
    sessions_as_of_utc_ns: TimeNs | None
    integrity: IntegrityFact | None

    @model_validator(mode="after")
    def _one_instrument(self) -> Self:
        _paired(self.last_price, self.last_price_as_of_utc_ns, "last_price and its moment")
        _paired(self.sessions, self.sessions_as_of_utc_ns, "sessions and their moment")
        if self.quality.key != self.key:
            raise ValueError("the quality verdict belongs to another instrument")
        parts = [self.liquidity.symbol]
        parts += [part.symbol for part in (self.series, self.integrity) if part is not None]
        if any(symbol != self.symbol for symbol in parts):
            raise ValueError("a part of the market facts belongs to another symbol")
        if self.sessions is not None:
            starts = [(segment.start_ms, segment.end_ms) for segment in self.sessions]
            if starts != sorted(starts) or len({s.group for s in self.sessions}) > 1:
                raise ValueError("the segments are of one group, in time order")
        return self

    @property
    def key(self) -> InstrumentKey:
        """The instrument of these facts."""
        return InstrumentKey(self.venue, self.symbol)


# ---------------------------------------------------------------------------------------------
# Outcomes, the authorizations and the whole input
# ---------------------------------------------------------------------------------------------


class TradeOutcome(_Input):
    """A closed trade of a book: what it risked and what it gave, in R and in money.

    ``r_net`` is the net result in units of the planned risk (fees and funding included); a value
    below zero is a loss. ``risk_fraction`` is the planned loss at the stop as a share of equity at
    entry. The Kelly cap, the loss streak and the re-entry clip read these (plan tasks R6, R8);
    ``venue`` (the listing segment the trade was on, multi-venue task MV1) lets the loss trips of
    one venue count that venue's trades (multi-venue plan 4.4).
    """

    trade_ref: TradeId
    book: RiskBook
    strategy_version_id: StrategyVersionId
    symbol: Symbol
    venue: ContractVenue
    direction: Side
    quantity: Positive
    risk_fraction: Positive
    r_net: Number
    pnl_net: Number
    opened_utc_ns: TimeNs
    closed_utc_ns: TimeNs

    @model_validator(mode="after")
    def _closed_after_opened(self) -> Self:
        if self.closed_utc_ns < self.opened_utc_ns:
            raise ValueError("a trade closes after it opens")
        return self

    @property
    def is_loss(self) -> bool:
        """True when the trade lost (``r_net`` below zero; breakeven is not a loss)."""
        return self.r_net < 0

    @property
    def key(self) -> InstrumentKey:
        """The instrument the trade was on."""
        return InstrumentKey(self.venue, self.symbol)


class LiveAuthorization(_Input):
    """The user's M§77 LIVE TRADING CONFIRMATION as the engine reads it (decision D-15).

    It binds the hash of a LIVE_CONFIRMED limit set; a LIVE entry needs it, the software live lock
    and a current set that is tighter than or equal to the bound one on every key. Phase 5 records
    it; nothing in Phase 4 makes one. It is the ONE global consent (``lva_``) of every venue; each
    venue adds its own ``VenueAuthorization`` (multi-venue plan conflict C12).
    """

    confirmation_id: Reference
    limit_set_hash: Sha256Hex
    stage: LiveStage
    confirmed_utc_ns: TimeNs


class VenueAuthorization(_Input):
    """The authorization of ONE venue to trade live (``vau_``; multi-venue plan 4.6 and C12).

    SYSTEM mints it after the venue's gates pass (the key and a signed read, the permissions, the
    account, the modes, the private stream, a clean reconciliation, the shapes, the global
    ``lva_`` and the drill); its origin is the user's connect act on a paired device. A LIVE entry
    on a venue needs the ``lva_`` AND that venue's ``vau_`` (``bound_to``). ``lva_id`` is the
    ``confirmation_id`` of the ``LiveAuthorization`` it builds on; ``account_fingerprint`` and
    ``key_fingerprint`` are SHA-256 fingerprints of the account and of the key (a change of either
    voids the authorization); ``signing_algorithm`` is one of the credential kinds the program uses
    on that venue (``venues.VENUE_DESCRIPTORS``); ``permissions_hash`` and ``limit_set_hash`` are
    the hashes of the key-permission verdict and of the limit set it was minted under;
    ``recon_clean_utc_ns`` is the clean reconciliation it rests on (never after ``issued_utc_ns``);
    ``drill_evidence_hash`` is the hash of the drill evidence, None while no drill evidence is
    bound. No secret is ever part of it.
    """

    vau_id: VauId
    venue_id: VenueId
    lva_id: Reference
    account_fingerprint: Sha256Hex
    key_fingerprint: Sha256Hex
    signing_algorithm: CredentialKind
    permissions_hash: Sha256Hex
    limit_set_hash: Sha256Hex
    recon_clean_utc_ns: TimeNs
    drill_evidence_hash: Sha256Hex | None
    issued_utc_ns: TimeNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.signing_algorithm not in VENUE_DESCRIPTORS[self.venue_id].credential_kinds:
            raise ValueError("the signing algorithm is not one the program uses on the venue")
        if self.recon_clean_utc_ns > self.issued_utc_ns:
            raise ValueError("the clean reconciliation comes before the authorization")
        return self

    def bound_to(self, live: LiveAuthorization | None) -> bool:
        """True when this authorization builds on ``live``: the same ``lva_`` id and the same
        limit-set hash. None (no global consent) binds nothing."""
        return (
            live is not None
            and self.lva_id == live.confirmation_id
            and self.limit_set_hash == live.limit_set_hash
        )


class RiskInputs(_Input):
    """Everything one evaluation reads besides the intent, the limits and the bars (plan R3).

    ``now_utc_ns`` is the evaluation moment of the exchange-corrected clock (the only time the
    engine knows). ``accounts`` holds the account of each venue that could be read, at most one per
    ``VenueId``: a venue without one is not known (``account``). ``operating`` are the global facts
    and ``venue_operating`` the facts of each venue (at most one per venue);
    ``venue_authorizations`` the ``vau_`` of each venue that has one (at most one per venue).
    Instruments, brackets, fees and market facts cover the candidate instrument and every
    instrument of the book, keyed by ``InstrumentKey`` (one each per instrument, one bracket table
    per instrument and source); an instrument with no entry is not known (the engine rejects an
    entry that needs it). The closed bars go to the statistics stage separately (plan section 2).
    """

    book: RiskBook
    now_utc_ns: TimeNs
    accounts: tuple[AccountState, ...]
    operating: OperatingFacts
    venue_operating: tuple[VenueOperatingFacts, ...]
    venue_authorizations: tuple[VenueAuthorization, ...]
    global_quality: GlobalQuality
    instruments: tuple[InstrumentRiskSpec, ...]
    brackets: tuple[BracketTable, ...]
    fees: tuple[FeeRates, ...]
    markets: tuple[MarketFacts, ...]
    reservations: tuple[ReservationView, ...]
    outcomes: tuple[TradeOutcome, ...]
    live_authorization: LiveAuthorization | None

    @model_validator(mode="after")
    def _one_per_instrument_and_venue(self) -> Self:
        _distinct((account.venue_id for account in self.accounts), "an account venue")
        _distinct((facts.venue_id for facts in self.venue_operating), "a venue's operating facts")
        _distinct((item.venue_id for item in self.venue_authorizations), "a venue authorization")
        _distinct((spec.key for spec in self.instruments), "an instrument")
        _distinct((rates.key for rates in self.fees), "a fee instrument")
        _distinct((facts.key for facts in self.markets), "a market instrument")
        _distinct(((table.key, table.source) for table in self.brackets), "a bracket table source")
        _distinct((item.reservation_id for item in self.reservations), "a reservation id")
        _distinct((item.trade_ref for item in self.outcomes), "an outcome trade")
        if any(item.book is not self.book for item in self.reservations):
            raise ValueError("every reservation belongs to the book of the inputs")
        if any(item.book is not self.book for item in self.outcomes):
            raise ValueError("every outcome belongs to the book of the inputs")
        return self

    def account(self, venue: VenueId) -> AccountState | None:
        """The account of ``venue``, or None when it could not be read (or is not connected)."""
        return next((item for item in self.accounts if item.venue_id is venue), None)

    def operating_of(self, venue: VenueId) -> VenueOperatingFacts | None:
        """The operating facts of ``venue``, or None when none were supplied (not known)."""
        return next((item for item in self.venue_operating if item.venue_id is venue), None)

    def venue_authorization(self, venue: VenueId) -> VenueAuthorization | None:
        """The ``vau_`` of ``venue``, or None when the venue has none."""
        return next((item for item in self.venue_authorizations if item.venue_id is venue), None)

    def instrument(self, key: InstrumentKey) -> InstrumentRiskSpec | None:
        """The instrument filters of ``key``, or None."""
        return next((spec for spec in self.instruments if spec.key == key), None)

    def market(self, key: InstrumentKey) -> MarketFacts | None:
        """The market facts of ``key``, or None."""
        return next((facts for facts in self.markets if facts.key == key), None)

    def fee_rates(self, key: InstrumentKey) -> FeeRates | None:
        """The fees of ``key``, or None."""
        return next((rates for rates in self.fees if rates.key == key), None)

    def bracket_tables(self, key: InstrumentKey) -> tuple[BracketTable, ...]:
        """Every bracket table of ``key`` (one per source); ``best_bracket_table`` chooses."""
        return tuple(table for table in self.brackets if table.key == key)

    def trade_segments(self, trade_ref: str) -> frozenset[ContractVenue]:
        """The listing segments the trade ``trade_ref`` is found on: its reservations, and the
        positions and working entries of every account that carry it (one segment for a sound
        trade, none for a trade these inputs do not hold)."""
        found: set[ContractVenue] = {
            item.venue for item in self.reservations if item.trade_ref == trade_ref
        }
        for account in self.accounts:
            found.update(item.venue for item in account.positions if item.trade_ref == trade_ref)
            found.update(
                item.venue for item in account.working_entries if item.trade_ref == trade_ref
            )
        return frozenset(found)


def venue_binding_code(intent: TradeIntent, inputs: RiskInputs) -> RiskCode | None:
    """``RISK.VENUE_MISMATCH`` when ``intent`` acts on a trade bound to another listing segment.

    A trade binds to the segment of its first reservation (multi-venue task MV1): every later
    intent on that ``trade_ref`` (an ADD, a REDUCE, a CLOSE, a protection move, a cancel or a
    replacement) must name the same segment, so a trade never moves venue. An entry that opens a
    trade (``trade_ref`` NEW) binds nothing yet, and a trade these inputs do not hold is left to
    the other gates. A trade found on two segments is unsound: an entry-placing action on it is
    refused whatever its segment, while a reduction on one of its segments still passes (a
    reduction is never blocked by an unknown, INV-20). None when nothing is wrong.
    """
    if intent.trade_ref == NEW_TRADE:
        return None
    bound = inputs.trade_segments(intent.trade_ref)
    if not bound:
        return None
    if intent.venue not in bound or (len(bound) > 1 and intent.action in ENTRY_ACTIONS):
        return RiskCode.VENUE_MISMATCH
    return None
