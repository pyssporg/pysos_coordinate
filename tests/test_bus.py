from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pysos_coordinate.bus import Bus, BusError
from pysos_coordinate.endpoint import Endpoint

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _endpoints(count: int) -> list[Endpoint]:
    return [Endpoint.tcp(_free_port(), "127.0.0.1") for _ in range(count)]


def _wait_open(endpoint: Endpoint, timeout: float = 5.0) -> None:
    assert endpoint.port is not None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((endpoint.host, endpoint.port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.02)
    raise AssertionError(f"relay did not bind {endpoint.address}")


class _Relay:
    def __init__(
        self,
        frontend: Endpoint,
        backend: Endpoint,
        *,
        capture: Endpoint | None = None,
        extra: tuple[str, ...] = (),
    ) -> None:
        command = [
            sys.executable,
            "-m",
            "pysos_coordinate",
            "bus",
            "--frontend",
            frontend.address,
            "--backend",
            backend.address,
        ]
        if capture is not None:
            command += ["--capture", capture.address]
        command += list(extra)
        self.process = subprocess.Popen(
            command,
            env={**os.environ, "PYTHONPATH": str(SRC)},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def __enter__(self) -> _Relay:
        return self

    def __exit__(self, *exc: object) -> None:
        if self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


def _fan_out(subs: list, publisher, message: list[bytes], timeout: float = 5.0) -> list:
    received: list = [None] * len(subs)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        publisher.send_multipart(message)
        for index, sub in enumerate(subs):
            if received[index] is None and sub.poll(50):
                received[index] = sub.recv_multipart()
        if all(item is not None for item in received):
            break
    return received


def test_bus_requires_tcp_endpoints() -> None:
    frontend = Endpoint.tcp(5559, "127.0.0.1")
    with pytest.raises(ValueError, match="must be a tcp endpoint"):
        Bus(frontend=Endpoint.udp(5559), backend=frontend)
    with pytest.raises(ValueError, match="different endpoints"):
        Bus(frontend=frontend, backend=frontend)
    with pytest.raises(TypeError, match="must be an Endpoint"):
        Bus(frontend=frontend, backend="tcp://127.0.0.1:5560")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="negative"):
        Bus(
            frontend=frontend,
            backend=Endpoint.tcp(5560, "127.0.0.1"),
            min_subscribers=-1,
        )


def test_gated_relay_does_not_forward_until_a_subscriber_attaches(tmp_path: Path) -> None:
    zmq = pytest.importorskip("zmq")
    frontend, backend = _endpoints(2)
    ready = tmp_path / "bus.ready"
    extra = (
        "--min-subscribers",
        "1",
        "--ready-file",
        str(ready),
        "--subscriber-timeout",
        "5",
    )
    with _Relay(frontend, backend, extra=extra):
        _wait_open(frontend)  # the frontend binds before the monitored backend
        time.sleep(0.3)
        assert not ready.exists()
        context = zmq.Context.instance()
        sub = context.socket(zmq.SUB)
        try:
            sub.setsockopt(zmq.SUBSCRIBE, b"")
            sub.connect(backend.address)
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline and not ready.exists():
                time.sleep(0.02)
            assert ready.exists()
        finally:
            sub.close(0)


def test_gated_relay_reports_a_missing_subscriber() -> None:
    frontend, backend = _endpoints(2)
    extra = ("--min-subscribers", "1", "--subscriber-timeout", "0.3")
    relay = _Relay(frontend, backend, extra=extra)
    with relay:
        _wait_open(frontend)
        assert relay.process.wait(timeout=10) != 0
        assert b"subscriber" in relay.process.stderr.read()


def test_missing_zmq_names_the_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "zmq", None)
    frontend, backend = _endpoints(2)
    with pytest.raises(BusError, match="pysos-coordinate\\[bus\\]"):
        Bus(frontend=frontend, backend=backend).serve()


def test_relay_fans_one_frame_out_to_two_subscribers() -> None:
    zmq = pytest.importorskip("zmq")
    frontend, backend = _endpoints(2)
    with _Relay(frontend, backend):
        _wait_open(backend)
        context = zmq.Context.instance()
        subs = [context.socket(zmq.SUB) for _ in range(2)]
        publisher = context.socket(zmq.PUB)
        try:
            for sub in subs:
                sub.setsockopt(zmq.SUBSCRIBE, b"")
                sub.connect(backend.address)
            publisher.connect(frontend.address)
            message = [b"model-id", b"frame-bytes"]
            received = _fan_out(subs, publisher, message)
            assert received == [message, message]
        finally:
            for sock in (*subs, publisher):
                sock.close(0)


def test_two_publishers_share_one_frontend_and_both_reach_all_subscribers() -> None:
    zmq = pytest.importorskip("zmq")
    frontend, backend = _endpoints(2)
    with _Relay(frontend, backend):
        _wait_open(backend)
        context = zmq.Context.instance()
        subs = [context.socket(zmq.SUB) for _ in range(2)]
        publishers = [(b"RED-1", context.socket(zmq.PUB)), (b"BLUE-2", context.socket(zmq.PUB))]
        try:
            for sub in subs:
                sub.setsockopt(zmq.SUBSCRIBE, b"")
                sub.connect(backend.address)
            for _, publisher in publishers:
                publisher.connect(frontend.address)
            expected = {b"RED-1", b"BLUE-2"}
            seen: list[set] = [set(), set()]
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline and not all(item == expected for item in seen):
                for topic, publisher in publishers:
                    publisher.send_multipart([topic, b"state"])
                for index, sub in enumerate(subs):
                    while sub.poll(5):
                        seen[index].add(sub.recv_multipart()[0])
            assert seen == [expected, expected]
        finally:
            for sock in (*subs, *(publisher for _, publisher in publishers)):
                sock.close(0)


def test_capture_is_a_raw_tap_of_data_and_control_frames() -> None:
    zmq = pytest.importorskip("zmq")
    frontend, backend, capture = _endpoints(3)
    context = zmq.Context.instance()
    tap = context.socket(zmq.PULL)
    tap.bind(capture.address)
    try:
        with _Relay(frontend, backend, capture=capture):
            _wait_open(backend)
            subscriber = context.socket(zmq.SUB)
            publisher = context.socket(zmq.PUB)
            try:
                subscriber.setsockopt(zmq.SUBSCRIBE, b"")
                subscriber.connect(backend.address)
                publisher.connect(frontend.address)
                message = [b"model-id", b"frame-bytes"]
                deadline = time.monotonic() + 5.0
                relayed: list = []
                while time.monotonic() < deadline:
                    publisher.send_multipart(message)
                    while tap.poll(50):
                        relayed.append(tap.recv_multipart())
                    if message in relayed:
                        break
                assert message in relayed
                # Subscription control frames are single-part; data is multi-part.
                assert all(len(frame) == 1 or len(frame) == 2 for frame in relayed)
            finally:
                for sock in (subscriber, publisher):
                    sock.close(0)
    finally:
        tap.close(0)
