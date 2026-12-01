from __future__ import annotations

import pytest

from pysos_coordinate.endpoint import Endpoint


def test_json_roundtrip() -> None:
    endpoint = Endpoint("10.0.0.5", 6001)
    assert Endpoint.from_json(endpoint.to_json()) == endpoint
    assert endpoint.to_json() == {"host": "10.0.0.5", "port": 6001}


def test_udp_defaults_to_loopback() -> None:
    assert Endpoint.udp(5501) == Endpoint("127.0.0.1", 5501)
    assert Endpoint.udp(5501, host="0.0.0.0") == Endpoint("0.0.0.0", 5501)


def test_endpoints_dedupe_as_set() -> None:
    assert len({Endpoint.udp(5501), Endpoint.udp(5501)}) == 1
    assert len({Endpoint.udp(5501), Endpoint.udp(5503)}) == 2


def test_rejects_bad_port() -> None:
    for port in (0, -1, 65536):
        with pytest.raises(ValueError, match="port out of range"):
            Endpoint("127.0.0.1", port)


def test_rejects_blank_host() -> None:
    for host in ("", "   "):
        with pytest.raises(ValueError, match="host"):
            Endpoint(host, 5501)


def test_unix_construction_and_address() -> None:
    assert Endpoint.unix("/tmp/alpha.sock").address == "/tmp/alpha.sock"
    assert Endpoint.unix("@alpha").address == "@alpha"
    assert Endpoint.unix("/tmp/alpha.sock") == Endpoint(
        transport="unix", path="/tmp/alpha.sock"
    )
    assert str(Endpoint.unix("@alpha")) == "@alpha"
    assert len({Endpoint.unix("@alpha"), Endpoint.unix("@alpha")}) == 1


def test_unix_json_roundtrip() -> None:
    endpoint = Endpoint.unix("@alpha")
    assert endpoint.to_json() == {"transport": "unix", "path": "@alpha"}
    assert Endpoint.from_json(endpoint.to_json()) == endpoint
    assert Endpoint.from_json({"path": "/tmp/a.sock", "transport": "unix"}) == Endpoint.unix(
        "/tmp/a.sock"
    )


def test_udp_json_has_no_new_keys_and_missing_transport_is_udp() -> None:
    endpoint = Endpoint.udp(5501)
    assert endpoint.to_json() == {"host": "127.0.0.1", "port": 5501}
    assert Endpoint.from_json({"host": "127.0.0.1", "port": 5501}) == endpoint
    assert Endpoint.from_json({"host": "127.0.0.1", "port": 5501}) == Endpoint("127.0.0.1", 5501)


def test_rejects_invalid_endpoint_combinations() -> None:
    with pytest.raises(ValueError, match="must not declare a port"):
        Endpoint(transport="unix", port=5501, path="@alpha")
    with pytest.raises(ValueError, match="must not declare a unix path"):
        Endpoint("127.0.0.1", 5501, path="/tmp/a.sock")
    with pytest.raises(ValueError, match="requires a path"):
        Endpoint(transport="unix")
    with pytest.raises(ValueError, match="non-empty"):
        Endpoint.unix("")
    with pytest.raises(ValueError, match="absolute or '@name'"):
        Endpoint.unix("relative.sock")
    with pytest.raises(ValueError, match="after '@'"):
        Endpoint.unix("@")
    with pytest.raises(ValueError, match="transport"):
        Endpoint("127.0.0.1", 5501, transport="sctp")


def test_tcp_construction_address_and_json() -> None:
    endpoint = Endpoint.tcp(5559)
    assert endpoint == Endpoint(host="*", port=5559, transport="tcp")
    assert endpoint.address == "tcp://*:5559"
    assert str(endpoint) == "tcp://*:5559"
    assert Endpoint.tcp(5560, host="127.0.0.1").address == "tcp://127.0.0.1:5560"
    assert endpoint.to_json() == {"transport": "tcp", "host": "*", "port": 5559}
    assert Endpoint.from_json(endpoint.to_json()) == endpoint
    assert len({Endpoint.tcp(5559), Endpoint.tcp(5559)}) == 1


def test_tcp_from_address() -> None:
    assert Endpoint.from_address("tcp://127.0.0.1:5560") == Endpoint.tcp(5560, "127.0.0.1")
    assert Endpoint.from_address("tcp://*:5559") == Endpoint.tcp(5559)
    for text in (
        "127.0.0.1:5559",
        "udp://host:1",
        "tcp://noport",
        "tcp://:5559",
        "tcp://host:notint",
    ):
        with pytest.raises(ValueError):
            Endpoint.from_address(text)


def test_tcp_rejects_path_and_bad_port() -> None:
    with pytest.raises(ValueError, match="must not declare a unix path"):
        Endpoint(transport="tcp", port=5559, path="/tmp/a.sock")
    with pytest.raises(ValueError, match="port out of range"):
        Endpoint.tcp(0)


def test_ipc_construction_address_and_json() -> None:
    endpoint = Endpoint.ipc("/tmp/alpha.sock")
    assert endpoint == Endpoint(transport="ipc", path="/tmp/alpha.sock")
    assert endpoint.address == "ipc:///tmp/alpha.sock"
    assert str(endpoint) == "ipc:///tmp/alpha.sock"
    assert Endpoint.ipc("@alpha").address == "ipc://@alpha"
    assert endpoint.to_json() == {"transport": "ipc", "path": "/tmp/alpha.sock"}
    assert Endpoint.from_json(endpoint.to_json()) == endpoint
    assert Endpoint.from_json({"transport": "ipc", "path": "@alpha"}) == Endpoint.ipc("@alpha")
    assert len({Endpoint.ipc("@alpha"), Endpoint.ipc("@alpha")}) == 1


def test_ipc_from_address() -> None:
    assert Endpoint.from_address("ipc:///tmp/alpha.sock") == Endpoint.ipc("/tmp/alpha.sock")
    assert Endpoint.from_address("ipc://@alpha") == Endpoint.ipc("@alpha")


def test_ipc_rejects_missing_or_relative_path() -> None:
    with pytest.raises(ValueError, match="requires a path"):
        Endpoint(transport="ipc")
    with pytest.raises(ValueError, match="absolute or '@name'"):
        Endpoint.ipc("relative.sock")
    with pytest.raises(ValueError, match="non-empty"):
        Endpoint.from_address("ipc://")


def test_ipc_rejects_port_and_host() -> None:
    with pytest.raises(ValueError, match="must not declare a port"):
        Endpoint(transport="ipc", port=5501, path="@alpha")
    with pytest.raises(ValueError, match="must not declare a host"):
        Endpoint(host="0.0.0.0", transport="ipc", path="@alpha")
