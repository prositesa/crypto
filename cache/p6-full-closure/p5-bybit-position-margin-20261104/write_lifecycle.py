from pathlib import Path
import hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104/lifecycle-delivery-v1';assert not out.exists();out.mkdir()
names=['src/trader/adapters/base/sbox_verbs.py','src/trader/adapters/base/user_stream.py','tests/unit/adapters/stream_support.py','src/trader/adapters/bybit/user_stream.py','pyproject.toml'];pins={}
for name in names:
    raw=(root/name).read_bytes();p=out/'originals'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);pins[name]=hashlib.sha256(raw).hexdigest()
(out/'PREFLIGHT.json').write_bytes((json.dumps({'claim':'ROOT88046af local commit before edits, lifecycle-only capability; independent of future Bybit consumer and GateTimeouts','goal':'Enqueue-time hub boundary revision carried through buffered event delivery; detect old delivery after asynchronous enrichment without altering public HubItem/UserEvent/order/stamps/gap/dedupe/overflow-release semantics','pins':pins},indent=2)+'\n').encode('utf-8'))
def write(name,t):
    p=out/'files'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(t.encode('utf-8'))
p=out/'originals/src/trader/adapters/base/sbox_verbs.py';t=p.read_text(encoding='utf-8')
a='        self._queue: asyncio.Queue[HubItem] = asyncio.Queue()\n';assert t.count(a)==1;t=t.replace(a,'''        self._queue: asyncio.Queue[tuple[int, HubItem]] = asyncio.Queue()
        self._lifetime = object()
        self._revision = self._dequeued_revision = 0
''')
a='''        if self._queue.qsize() >= SUBSCRIBER_QUEUE_CAP:
''';assert t.count(a)==1;t=t.replace(a,'''        if isinstance(item, HubSignal) or (
            isinstance(item, StreamItem) and item.kind is StreamItemKind.GAP
        ):
            self._revision += 1
        if self._queue.qsize() >= SUBSCRIBER_QUEUE_CAP:
            self._revision += 1  # Overflow's implicit GAP invalidates pending observations too.
''')
t=t.replace('                dropped = self._queue.get_nowait()\n','                _, dropped = self._queue.get_nowait()\n').replace('            self._queue.put_nowait(StreamItem(StreamItemKind.GAP))\n','            self._queue.put_nowait((self._revision, StreamItem(StreamItemKind.GAP)))\n').replace('                self._queue.put_nowait(last)\n','                self._queue.put_nowait((self._revision, last))\n').replace('        self._queue.put_nowait(item)\n','        self._queue.put_nowait((self._revision, item))\n').replace('        self._queue.put_nowait(None)\n','        self._queue.put_nowait((self._revision, None))\n')
a='''    async def get(self) -> HubItem:
        return await self._queue.get()
''';assert t.count(a)==1;t=t.replace(a,'''    @property
    def lifetime(self) -> object:
        return self._lifetime

    @property
    def revision(self) -> int:
        return self._revision

    @property
    def dequeued_revision(self) -> int:
        return self._dequeued_revision

    async def get(self) -> HubItem:
        self._dequeued_revision, item = await self._queue.get()
        return item
''');write('src/trader/adapters/base/sbox_verbs.py',t)
t=(out/'originals/src/trader/adapters/base/user_stream.py').read_text(encoding='utf-8')
a='type _Accepted = tuple[UserEvent, bytes | None]\n';assert t.count(a)==1;t=t.replace(a,'''type _Lifetime = tuple[object | None, int, int]  # subscription identity, enqueue revision, epoch
 type _Delivery = tuple[UserEvent, _Lifetime]
 type _Accepted = tuple[UserEvent, bytes | None, _Lifetime]
'''.replace('\n type','\ntype'))
a='        self._subscription: HubSubscription | None = None\n';assert t.count(a)==1;t=t.replace(a,a+'        self._delivery: _Lifetime | None = None\n')
anchor='    def _state(self, *, connected: bool, cause: StreamStateCause) -> StreamState:\n';assert t.count(anchor)==1
methods='''    @property
    def delivery_token(self) -> object | None:
        """Opaque delivery lifetime metadata, never permission or exchange authority."""
        return self._delivery

    def delivery_current(self, token: object | None) -> bool:
        sub, held = self._subscription, self._delivery
        return (
            token is not None and token is held and held is not None and sub is not None
            and not self._closed and not self._hub.closed and not sub.closed
            and held == (sub.lifetime, sub.revision, self._epoch)
        )

    def _tag(self, event: UserEvent) -> _Delivery:
        sub = self._subscription
        token = (None, 0, self._epoch) if sub is None else (
            sub.lifetime, sub.dequeued_revision, self._epoch
        )
        return event, token

    def _deliver(self, tagged: _Delivery) -> UserEvent:
        event, self._delivery = tagged
        return event

'''
t=t.replace(anchor,methods+anchor)
t=t.replace('identity for _, identity in self._buffer','identity for _, identity, _ in self._buffer').replace('        for _, identity in accepted:\n','        for _, identity, _ in accepted:\n')
t=t.replace('    def _drain(self) -> list[UserEvent]:','    def _drain(self) -> list[_Delivery]:').replace('        items = [event for event, _ in self._buffer]','        items = [(event, token) for event, _, token in self._buffer]')
t=t.replace('                for event in self._drain():\n                    yield event','                for tagged in self._drain():\n                    yield self._deliver(tagged)').replace('                for event in self._on_item(got):\n                    yield event','                for tagged in self._on_item(got):\n                    yield self._deliver(tagged)')
t=t.replace('def _on_signal(self, signal: HubSignal) -> tuple[UserEvent, ...]:','def _on_signal(self, signal: HubSignal) -> tuple[_Delivery, ...]:').replace('def _on_item(self, item: StreamItem | HubSignal) -> tuple[UserEvent, ...]:','def _on_item(self, item: StreamItem | HubSignal) -> tuple[_Delivery, ...]:').replace('def _inline_gap(self) -> tuple[UserEvent, ...]:','def _inline_gap(self) -> tuple[_Delivery, ...]:')
t=t.replace('return (*released, self._state(connected=True, cause=StreamStateCause.OPENED))','return (*released, self._tag(self._state(connected=True, cause=StreamStateCause.OPENED)))').replace('return (*released, self._state(connected=False, cause=cause))','return (*released, self._tag(self._state(connected=False, cause=cause)))')
t=t.replace('return (*self._drain(), *(event for event, _ in accepted))','return (*self._drain(), *((event, token) for event, _, token in accepted))')
t=t.replace('return (*released, lost, self._state(connected=True, cause=StreamStateCause.OPENED))','return (*released, self._tag(lost), self._tag(self._state(connected=True, cause=StreamStateCause.OPENED)))')
t=t.replace('            fresh.append((event, identity))','            _, token = self._tag(event)\n            fresh.append((event, identity, token))')
write('src/trader/adapters/base/user_stream.py',t)
print('Lifecycle-token source written cache-only; original public event content/order unchanged')
