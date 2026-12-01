"""Optional opaque fan-out relay: a ZeroMQ ``XPUB``/``XSUB`` proxy.

The relay carries complete frames and never inspects them. Publishers connect a
``PUB`` socket to ``frontend`` (an ``XSUB`` bind); subscribers connect a ``SUB``
socket to ``backend`` (an ``XPUB`` bind). All subscription forwarding is done by
libzmq's built-in proxy; this module adds no routing, no discovery, and no
decoding.

An optional ``capture`` endpoint receives a raw copy of everything the proxy
relays. That copy includes subscription control frames (single-part messages
whose first byte is ``0`` or ``1``), so a consumer must ignore single-part
messages and keep only the multi-part data messages.

A relay can be gated with ``min_subscribers``: it binds immediately, counts
subscriber connections through the ``XPUB`` monitor, and only starts relaying
once that many are attached. When ``ready_file`` is set it is written (atomically)
just before relaying starts, so a publisher launcher can wait for it instead of
sleeping.

The relay needs the optional ``bus`` extra (``pyzmq``). Importing this module is
safe without it; only :meth:`Bus.serve` fails, with :class:`BusError`.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .endpoint import Endpoint


class BusError(RuntimeError):
    """The optional ZeroMQ relay is unavailable or cannot bind its endpoints."""


def _zmq() -> Any:
    try:
        import zmq
    except ImportError:
        raise BusError(
            "the ZeroMQ relay requires the optional 'bus' extra: "
            "pip install 'pysos-coordinate[bus]'"
        ) from None
    return zmq


@dataclass(frozen=True, slots=True)
class Bus:
    """One ``XPUB``/``XSUB`` proxy bound to two TCP endpoints.

    ``frontend`` is where publishers connect; ``backend`` is where subscribers
    connect; ``capture``, if set, is a ``PUSH`` sink that receives a raw copy of
    every relayed message. ``min_subscribers`` gates relaying until that many
    subscribers have connected; ``ready_file`` is written just before relaying
    starts.
    """

    frontend: Endpoint
    backend: Endpoint
    capture: Endpoint | None = None
    min_subscribers: int = 0
    subscriber_timeout: float = 30.0
    ready_file: Path | None = None

    def __post_init__(self) -> None:
        for name in ("frontend", "backend", "capture"):
            endpoint = getattr(self, name)
            if endpoint is None:
                continue
            if not isinstance(endpoint, Endpoint):
                raise TypeError(f"{name} must be an Endpoint, got {type(endpoint).__name__}")
            if endpoint.transport != "tcp":
                raise ValueError(f"{name} must be a tcp endpoint, got {endpoint.transport!r}")
        if self.frontend == self.backend:
            raise ValueError("frontend and backend must be different endpoints")
        if isinstance(self.min_subscribers, bool) or not isinstance(self.min_subscribers, int):
            raise TypeError("min_subscribers must be an int")
        if self.min_subscribers < 0:
            raise ValueError("min_subscribers must not be negative")
        if self.subscriber_timeout <= 0:
            raise ValueError("subscriber_timeout must be positive")
        if self.ready_file is not None and not isinstance(self.ready_file, Path):
            raise TypeError("ready_file must be a Path or None")

    def _await_subscribers(self, zmq: Any, monitor: Any) -> None:
        from zmq.utils.monitor import recv_monitor_message

        accepted = 0
        deadline = time.monotonic() + self.subscriber_timeout
        while accepted < self.min_subscribers:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise BusError(
                    f"relay did not reach {self.min_subscribers} subscriber(s) within "
                    f"{self.subscriber_timeout:g}s"
                )
            if not monitor.poll(max(1, int(remaining * 1000))):
                continue
            event = recv_monitor_message(monitor)
            if event["event"] == zmq.EVENT_ACCEPTED:
                accepted += 1
            elif event["event"] == zmq.EVENT_DISCONNECTED:
                accepted -= 1

    def _publish_ready(self) -> None:
        if self.ready_file is None:
            return
        temporary = self.ready_file.with_name(self.ready_file.name + ".tmp")
        temporary.write_text("ready\n", encoding="utf-8")
        temporary.replace(self.ready_file)

    def serve(self, context: Any = None) -> None:
        """Bind the proxy and relay until the process is stopped."""
        zmq = _zmq()
        ctx = context if context is not None else zmq.Context.instance()
        sockets: list[Any] = []
        monitor = None
        try:
            xsub = ctx.socket(zmq.XSUB)
            sockets.append(xsub)
            xpub = ctx.socket(zmq.XPUB)
            sockets.append(xpub)
            capture = None
            if self.capture is not None:
                capture = ctx.socket(zmq.PUSH)
                sockets.append(capture)
            for socket in sockets:
                socket.setsockopt(zmq.LINGER, 0)
            if hasattr(zmq, "ONLY_FIRST_SUBSCRIBE"):
                xsub.setsockopt(zmq.ONLY_FIRST_SUBSCRIBE, 1)
            # Attach the monitor before binding so an accepted subscriber that
            # connects immediately cannot be missed.
            if self.min_subscribers:
                monitor = xpub.get_monitor_socket(
                    zmq.EVENT_ACCEPTED | zmq.EVENT_DISCONNECTED
                )
            try:
                xsub.bind(self.frontend.address)
                xpub.bind(self.backend.address)
                if capture is not None and self.capture is not None:
                    capture.connect(self.capture.address)
            except zmq.ZMQError as exc:
                raise BusError(f"cannot bind the relay endpoints: {exc}") from exc
            try:
                if self.min_subscribers:
                    self._await_subscribers(zmq, monitor)
                self._publish_ready()
                zmq.proxy(xsub, xpub, capture)
            finally:
                if monitor is not None:
                    monitor.close(0)
        finally:
            for socket in sockets:
                socket.close(0)


__all__ = ["Bus", "BusError"]
