    @_hold_owner_core
    def _guard_current(
        self,
        core: Callable[[_CoreGuards], bool],
        root: _Root,
        active: _GuardActive,
        cutset: _GuardCommitCutset,
        header: _GuardCommitSlots,
    ) -> bool:
        """Check only held original native fields at positive publication."""
        source_current, read_cell = _GUARD_COMMIT_SOURCE_CURRENT, _GUARD_COMMIT_READ_CELL
        state, guard_kind, prepared_kind = _state, _GuardActive, _Prepared
        descriptor = vars(type(self)).get("__dict__")
        if type(descriptor) is not GetSetDescriptorType:
            return False
        raw: object = descriptor.__get__(self, type(self))
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            return False
        if not core(self._core_guards):
            return False
        repository, binding, prepared = self._repository, self._binding, self._prepared
        if (
            type(root) is not self._shells.root
            or repository._root is not root  # noqa: SLF001 - final same-root operation
            or repository._paper_guards.get(self._book) is not self  # noqa: SLF001
            or self._dispatch is not self._shells.dispatch
            or type(active) is not guard_kind
            or type(prepared) is not prepared_kind
            or type(binding) is not _NativeBinding
            or binding.load is not self._load
            or active.registration is not self._load
            or active.prepared_association is not prepared.association
            or prepared.association.binding is not binding
            or prepared.association.registration is not self._load
            or prepared.association.commit_cutset is not cutset
            or prepared.private_payload is not active.activation.payload
            or prepared.token is not self._attempt_token
        ):
            return False
        try:
            if not source_current(cutset):
                return False
        except (AttributeError, KeyError, TypeError, ValueError):
            return False
        # The once-bound original owner cell is independent of both mutable
        # dataclass references. Its original getter is held off-lock below;
        # final checks never call a donated getter or setter.
        try:
            cell = read_cell(self, binding)
            if cell[1]() is not cutset:
                return False
        except (AttributeError, KeyError, TypeError, ValueError):
            return False
        book = root.books.get(self._book)
        if book is None or type(book.virtual) is not self._shells.virtual:
            return False
        virtual = book.virtual
        association = active.prepared_association
        if (
            state(virtual) is not active
            or virtual.receipt is not association.virtual.receipt
            or virtual.receipt is not binding.load.genesis
            or virtual.config is not association.configuration
            or type(virtual.config) is not _ConfigActive
            or virtual.config.activation is not binding.load.configuration_activation
        ):
            return False
        for value, kind, name, descriptor, expected in header:
            if (
                type(value) is not kind
                or vars(kind).get(name) is not descriptor
                or descriptor.__get__(value, kind) is not expected
            ):
                return False
        anchor, financial = association.anchor, cutset[7]
        if (
            anchor.head is not financial[0]
            or anchor.revision is not financial[1]
            or anchor.states is not financial[2]
            or anchor.ledger is not financial[3]
            or anchor.cash_holds is not financial[4]
            or type(root.head) is not str
            or type(book.revision) is not int
            or root.head != financial[0]
            or book.revision != financial[1]
            or book.states is not financial[2]
            or book.ledger is not financial[3]
            or book.cash_holds is not financial[4]
        ):
            return False
        return True

    @_hold_owner_core
    def _check_guard_model(
        self,
        core: Callable[[_CoreGuards], bool],
        root: _Root,
        ceiling: CeilingView | None,
        facts: GuardFacts | None,
        origin: GuardOrigin | None,
    ) -> tuple[_GuardActive, _GuardCommitCutset, _GuardCommitSlots]:
        """Bind an existing complete guard context; no policy is manufactured."""
        slots, encode, state, current = (
            _GUARD_COMMIT_SLOTS, _GUARD_COMMIT_ENCODE, _state,
            PaperGuardOwner._guard_current,
        )
        current_reason, read_cell = _current_reason, _GUARD_COMMIT_READ_CELL
        descriptor = vars(type(self)).get("__dict__")
        if type(descriptor) is not GetSetDescriptorType:
            raise PaperGuardUnavailable("guard commit owner storage changed")
        raw: object = descriptor.__get__(self, type(self))
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise PaperGuardUnavailable("guard commit owner native keys changed")
        if not core(self._core_guards):
            raise PaperGuardUnavailable("guard commit original source functions changed")
        if type(ceiling) is not CeilingView or type(facts) is not GuardFacts or type(origin) is not GuardOrigin:
            raise PaperGuardUnavailable("guard commit requires complete exact source types")
        book = root.books.get(self._book)
        if book is None or type(book.virtual) is not self._shells.virtual:
            raise PaperGuardUnavailable("guard commit has no owned virtual source")
        active = state(book.virtual)
        if type(active) is not _GuardActive:
            raise PaperGuardUnavailable("guard commit source is unavailable or closed")
        association = active.prepared_association
        if type(association) is not _PreparedAssociation:
            raise PaperGuardUnavailable("guard commit has no original prepared association")
        binding = self._binding
        if type(binding) is not _NativeBinding:
            raise PaperGuardUnavailable("guard commit has no original native binding")
        cell = read_cell(self, binding)
        cutset = cell[1]()
        if cutset is None or association.commit_cutset is not cutset:
            raise PaperGuardUnavailable("guard commit source was not retained by original preparation")
        header = (
            *slots(active, _GuardActive, ("registration", "activation", "prepared_association")),
            *slots(active.activation, PaperGuardActivation, ("payload", "coordinate")),
            *slots(association, _PreparedAssociation, ("base", "book", "virtual", "configuration", "registration", "binding", "anchor", "commit_cutset")),
            *slots(association.anchor, _FinancialAnchor, ("head", "revision", "states", "ledger", "cash_holds")),
        )
        if not current(self, root, active, cutset, header) or current_reason(root, self._book, active) is not None:
            raise PaperGuardUnavailable("guard commit original source or predecessor changed")
        payload = active.activation.payload
        owned_origin = payload.origin
        # Full existing canonical wire includes hashes, timestamps, sequence and
        # every unused field as well as exact financial Decimal values.
        if (
            encode(ceiling) != encode(payload.profile.ceilings)
            or encode(facts) != encode(payload.facts)
            or origin.book is not owned_origin.book
            or origin.source is not owned_origin.source
            or origin.virtual_account_hash != owned_origin.virtual_account_hash
            or origin.canary_source is not owned_origin.canary_source
            or origin.canary_other_venues is not owned_origin.canary_other_venues
        ):
            raise PaperGuardUnavailable("declared guard differs from this actual initial source")
        if not current(self, root, active, cutset, header):
            raise PaperGuardUnavailable("guard commit source changed during context matching")
        return active, cutset, header

