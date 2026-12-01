# Layers

The package is a shallow stack. Data types do not import behaviour, behaviour
does not import the CLI, and nothing below the CLI prints.

```
cli.py            argparse, file IO, JSON output, exit codes
   |      \
   |    bus.py      optional opaque XPUB/XSUB relay (lazy pyzmq)
   |      |
supervisor.py     Popen lifecycle, signals, status, logs
   |
ports.py          deterministic allocation, reservations, conflicts
   |
spec.py           FederationSpec / InstanceSpec, JSON, validate()
   |        \
timing.py   endpoint.py / entity.py     value types, no package imports
```

## Rules

| Layer | May import | Must not import |
| --- | --- | --- |
| `endpoint`, `entity`, `timing` | stdlib | anything else in the package |
| `spec` | value types | `ports`, `supervisor`, `cli` |
| `ports` | `endpoint`, `spec` | `supervisor`, `cli` |
| `supervisor` | `spec` | `ports`, `cli` |
| `bus` | `endpoint` | `spec`, `ports`, `supervisor`, `cli`; `pyzmq` at import time |
| `cli` | everything public | private helpers of other modules |

## Consequences

- Value types are usable on their own: a manifest can be built, serialised, and
  validated without ever spawning a process.
- The supervisor is not a port allocator. It consumes whatever endpoints the
  manifest declares, UDP or Unix, and never binds them; callers that want
  allocation run `PortAllocator` or `UnixAllocator` first and feed the result
  into the manifest.
- There is no engine adapter layer, by design. A future integration with
  `pysos_interop` goes in its own module above the value types and below the
  CLI, and must stay optional.
- `bus` is that kind of optional module: it imports `pyzmq` only inside
  `Bus.serve`, so importing the package or the CLI never loads it. Installing
  `pysos-coordinate[bus]` is what makes `pysos-coordinate bus` runnable.

## Module map

| Module | Owns |
| --- | --- |
| `endpoint` | UDP host/port and Unix path identity, JSON, `udp`/`unix` constructors |
| `entity` | site/application/entity/marking identity |
| `timing` | the `TimingPolicy` enum and string coercion |
| `spec` | manifest shape, defaults, validation, JSON roundtrip |
| `ports` | UDP base/stride band and Unix abstract names, reservations, conflict report |
| `supervisor` | spawn, wait, stop, status, logs, `run` |
| `bus` | the optional opaque XPUB/XSUB relay and its `BusError` |
| `cli` | `run`, `validate`, `ports`, `bus`, exit codes |
