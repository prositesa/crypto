    @_hold_owner_core
    def _guard_current(
        self,
        core: Callable[[_CoreGuards], bool],
        root: _Root,
        active: _GuardActive,
        cutset: _GuardCommitCutset,
        header: _GuardCommitSlots,
    ) -> bool:
        """Check held original fields before dereferencing any changed source."""
        source_current, read_cell = _GUARD_COMMIT_SOURCE_CURRENT, _GUARD_COMMIT_READ_CELL
        state = _state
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
            or repository._root is not root  # noqa: SLF001 - final actual root
            or repository._paper_guards.get(self._book) is not self  # noqa: SLF001
            or self._dispatch is not self._shells.dispatch
            or type(active) is not _GuardActive
            or type(prepared) is not _Prepared
            or type(binding) is not _NativeBinding
            or type(self._load) is not _NativePaperGuardLoad
            or type(cutset) is not tuple
            or len(cutset) != _GUARD_COMMIT_CUTSET_PARTS
            or type(cutset[6]) is not tuple
            or len(cutset[6]) != _GUARD_COMMIT_OWNER_VALUES
            or cutset[6][0] is not raw
            or type(cutset[7]) is not tuple
            or len(cutset[7]) != _GUARD_COMMIT_FINANCIAL_PARTS
            or type(cutset[7][0]) is not str
            or type(cutset[7][1]) is not int
        ):
            return False
        # Original held C slots are checked before reading the replaced
        # association/activation/payload object, even if both references agree.
        for value, kind, name, original_descriptor, expected in header:
            if (
                type(value) is not kind
                or vars(kind).get(name) is not original_descriptor
                or original_descriptor.__get__(value, kind) is not expected
            ):
                return False
        association, activation = active.prepared_association, active.activation
        book = root.books.get(self._book)
        if (
            type(association) is not _PreparedAssociation
            or type(activation) is not PaperGuardActivation
            or type(activation.payload) is not PaperGuardActivationPayload
            or type(association.anchor) is not _FinancialAnchor
            or prepared.association is not association
            or prepared.private_payload is not activation.payload
            or prepared.token is not self._attempt_token
            or association.commit_cutset is not cutset
            or association.binding is not binding
            or association.registration is not self._load
            or binding.load is not self._load
            or active.registration is not self._load
            or book is None
            or type(book.virtual) is not self._shells.virtual
        ):
            return False
        virtual, anchor, financial = book.virtual, association.anchor, cutset[7]
        if (
            state(virtual) is not active
            or virtual.receipt is not association.virtual.receipt
            or virtual.receipt is not binding.load.genesis
            or virtual.config is not association.configuration
            or type(virtual.config) is not _ConfigActive
            or virtual.config.activation is not binding.load.configuration_activation
            or anchor.head is not financial[0]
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
        try:
            # This is the initial tuple from the actual owner cell. Its first
            # slot checks reject binding.links/container replacement before any
            # backup link or evidence mapping is traversed.
            cell = read_cell(self)
            return source_current(cutset) and cell[1]() is cutset
        except (AttributeError, KeyError, TypeError, ValueError):
            return False

