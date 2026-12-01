# Bus

`pysos_coordinate.bus` is an **optional** opaque relay: a ZeroMQ `XPUB`/`XSUB`
proxy that fans one stream out to many subscribers without decoding it. It
exists so a federation can have several consumers of the same frames — several
viewers, a recorder, a monitor — without changing any participant and without
giving each participant a separate connection per consumer.

It is not a message bus with a schema. It has no topics, no payload knowledge,
no discovery, and no durability. If a consumer is slow it misses frames, exactly
as raw ZeroMQ publication does.

## Topology

```
publishers  PUB connect ──► frontend (XSUB bind)
                                 |
                            zmq.proxy  ──► capture (PUSH connect, optional)
                                 |
subscribers SUB connect ◄── backend (XPUB bind)
```

- `frontend` is where publishers connect. It is an `XSUB` bind.
- `backend` is where subscribers connect. It is an `XPUB` bind.
- `capture` is optional. It is a `PUSH` connect to whatever sink binds that
  address; the sink receives a raw copy of every message the proxy relays.

All three are TCP endpoints (`tcp://host:port`, see
[`manifest.md`](manifest.md#endpoint)). The relay binds frontend and backend;
it never binds capture.

## Why stock ZeroMQ

`Bus.serve` is libzmq's `zmq.proxy`, not a hand-written loop. Subscription
forwarding, flow control, and termination are libzmq's. This package adds only:

- the socket type choice (`XSUB` / `XPUB`, optional `PUSH` capture),
- `LINGER 0` so a stopped relay never blocks,
- `ONLY_FIRST_SUBSCRIBE` so a publisher sees one subscription per prefix, not
  one per subscriber,
- a `BusError` when the `bus` extra is not installed or an endpoint cannot bind.

There is deliberately no routing code, no subscriber registry, and no reconnect
logic: those are either libzmq's job or outside this package.

## Capture is raw

The capture tap sees both data messages and subscription control messages.
Subscription control messages are **single-part** (first byte `0` or `1`,
followed by the topic prefix); data messages are **multi-part**. A consumer of
the capture tap must ignore single-part messages and treat the multi-part form
as the frame contract carried by the federation.

Capture is therefore a diagnostic/monitor tap, not a filtered recording feed.

## Gating

A relay can refuse to relay until subscribers are attached. `min_subscribers`
counts connections accepted on the `XPUB` backend, read through libzmq's socket
monitor (`EVENT_ACCEPTED` / `EVENT_DISCONNECTED`). The monitor is attached
*before* the endpoint is bound, so a subscriber that connects immediately is not
missed. When the count is reached, `ready_file` (if set) is written atomically
and `zmq.proxy` starts.

`subscriber_timeout` bounds the wait; a relay that never reaches the count exits
with `BusError`, so an orchestrator fails loudly instead of hanging. This is what
lets a publisher wait on a file rather than sleep: the bus says when the
subscriber set exists, not when the socket happened to open.

Gating counts TCP peers, not subscription prefixes. A `SUB` that connected but
has not yet subscribed still counts; that is deliberate, because the bus cannot
see the subscription without consuming the `XPUB` frames that `zmq.proxy` must
forward.

## Lifecycle and dependency

The relay is an ordinary federation participant: a manifest names it as an
`InstanceSpec` whose command is `pysos-coordinate bus --frontend ... --backend
...`, so it gets the supervisor's process-group teardown, log capture, and status
for free. It binds at process start, so a federation manifest places it before
the participants that connect to it.

`pyzmq` is the `bus` extra (`pip install "pysos-coordinate[bus]"`). Importing
`pysos_coordinate` or `pysos_coordinate.cli` never imports it; only
`Bus.serve()` does, and a missing module becomes a `BusError` naming the extra.

## Non-goals

- Decoding, validating, or rewriting frames.
- Topics, routing keys, or per-subscriber filtering beyond ZMQ prefix
  subscription.
- Discovery, broker election, persistence, or replay.
- Guaranteeing delivery to every subscriber.
