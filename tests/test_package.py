from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pysos_coordinate
from pysos_coordinate import (
    Bus,
    BusError,
    Endpoint,
    EntityRef,
    Federation,
    FederationResult,
    FederationSpec,
    InstanceSpec,
    InstanceStatus,
    LaunchError,
    PortAllocator,
    SpecError,
    SupervisorError,
    TimingPolicy,
    UnixAllocator,
)


def test_version_and_public_surface() -> None:
    assert pysos_coordinate.__version__ == "0.4.0"
    values = (
        Bus,
        BusError,
        Endpoint,
        EntityRef,
        Federation,
        FederationResult,
        FederationSpec,
        InstanceSpec,
        InstanceStatus,
        LaunchError,
        PortAllocator,
        SpecError,
        SupervisorError,
        TimingPolicy,
        UnixAllocator,
    )
    for value in values:
        assert value is not None
    assert TimingPolicy.WALL_CLOCK.value == "wall_clock"
    assert set(pysos_coordinate.__all__) == {value.__name__ for value in values} | {
        "__version__"
    }


def test_core_imports_nothing_third_party() -> None:
    import pysos_coordinate.cli
    import pysos_coordinate.supervisor

    assert pysos_coordinate.cli and pysos_coordinate.supervisor
    third_party = {"numpy", "pandas", "pydantic", "requests", "yaml"} & set(sys.modules)
    assert not third_party, f"core imported {sorted(third_party)}"


def test_core_import_does_not_load_pyzmq() -> None:
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import pysos_coordinate, pysos_coordinate.cli; import sys; "
            "print('zmq' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
    )
    assert result.stdout.strip() == "False"
