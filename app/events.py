"""Live events for the interface.

Dost's threads publish; every open page has its own queue. The state event always carries
the whole state (it is about 2 KB), so a page that missed something is right again with the
next event and there is nothing to patch together.
"""

from __future__ import annotations

import asyncio
import itertools
import threading

QUEUE_MAX = 100


class Subscriber:
    def __init__(self, loop: asyncio.AbstractEventLoop):
        self.loop = loop
        self.queue: asyncio.Queue = asyncio.Queue()
        self.overflowed = False

    def _put(self, item):
        if item is not None and self.queue.qsize() >= QUEUE_MAX:
            # a page that stopped reading: drop its backlog, it gets a fresh state
            while not self.queue.empty():
                self.queue.get_nowait()
            self.overflowed = True
        self.queue.put_nowait(item)

    def push(self, item):
        try:
            self.loop.call_soon_threadsafe(self._put, item)
        except RuntimeError:        # its loop has ended
            pass


class Hub:
    def __init__(self):
        self._lock = threading.Lock()
        self._subs: set[Subscriber] = set()
        self._seq = itertools.count(1)
        self.closed = False

    def publish(self, event: str, data) -> None:
        with self._lock:
            item = (next(self._seq), event, data)
            subs = list(self._subs)
        for s in subs:
            s.push(item)

    def subscribe(self) -> Subscriber:
        """Call from inside the event loop that will read the queue."""
        sub = Subscriber(asyncio.get_running_loop())
        with self._lock:
            self._subs.add(sub)
            if self.closed:
                sub.push(None)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        with self._lock:
            self._subs.discard(sub)

    def count(self) -> int:
        with self._lock:
            return len(self._subs)

    def close(self) -> None:
        """Ends every open stream; without this the API server would wait for them."""
        with self._lock:
            self.closed = True
            subs = list(self._subs)
        for s in subs:
            s.push(None)
