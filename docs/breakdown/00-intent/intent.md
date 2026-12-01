---
id: INFO-001
type: info
title: Intent
summary: "Why pysos_coordinate exists: supervise a federation of independently launched simulation instances; processes, ports, timing, and status, nothing else"
date: 2026-11-19
status: current
---

# Intent

## Purpose

`pysos_coordinate` sets up and supervises a **federation** of independently
launched simulation instances, each of which may be a different engine. It owns
**process, ports, timing policy, and status**. It does not run models itself and
knows nothing about SSP, FMU, FMI, DIS, or SysML. It can also run an **optional,
opaque relay** that fans frames out from a few publishers to many subscribers
without decoding them.

## Scope

| Belongs here | Belongs elsewhere |
| --- | --- |
| federation manifest (`FederationSpec`, `InstanceSpec`) | package/archive formats (`pysos_standard`) |
| process launch, lifetime, signals | engine execution inside a model (`pyssp_simulate` and engines) |
| deterministic endpoint allocation (UDP ports, Unix paths, `ipc://` paths) and collision checks | wire protocols and payloads (`pysos_interop`, future) |
| optional opaque frame relay (`Bus`, `pysos-coordinate bus`) | payload decoding, wire formats, discovery |
| timing policy declaration | time synchronisation and master algorithms |
| status, exit codes, captured logs | measurement, judgment, acceptance |

## Commitments

- **Processes, not threads.** Every instance is an OS process launched with
  `subprocess.Popen`, without a shell.
- **No engine knowledge, no protocol knowledge.** A participant is an argv, a
  working directory, an environment, some `EntityRef`s, and some endpoints.
- **Explicit timing policy.** `TimingPolicy.WALL_CLOCK` is the only policy at
  0.4.0. Anything else is rejected with a clear error, never ignored.
- **Deterministic endpoints.** UDP allocation depends only on base, stride, and
  call order; Unix allocation depends only on the instance name; reserving a
  manifest's declared endpoints prevents collisions.
- **The relay is opaque.** The optional bus forwards complete frames between
  declared endpoints on a fan-out topology; it never parses, rewrites, or
  interprets them, and it discovers nothing.
- **Explicit failure.** Invalid specs raise `SpecError`, launch failures raise
  `LaunchError`, non-zero child exits are reported and drive the CLI exit code.
- **Standard library only in the base install.** It has no runtime dependencies;
  the optional `bus` extra adds `pyzmq`, which the core import never touches.

## Non-goals

- Deterministic lock-step co-simulation or any master time-advance algorithm.
- Model execution, SSP XML, FMU import, DIS, SysML, or engine adapters.
- Payload or wire-format knowledge, and endpoint discovery. The bus relays
  opaque frames between declared addresses and decodes nothing.
- Retries, campaign scheduling, measurement, or acceptance decisions.
- Depending on `pyssp_*`; `pysos_interop` integration is deferred.

## Success

A caller can describe a heterogeneous federation in one JSON manifest, validate
it before launch, see the exact endpoints each instance will use, start the
processes, bound their lifetime, stop them without orphans on the normal path,
and read back exit codes, timing, and captured logs. Optionally, they can put an
opaque relay in front of the participants so many subscribers see the same
frames without changing any participant.
