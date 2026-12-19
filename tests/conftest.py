import socket
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PLUGIN_DIR = REPO / "PI_HoppieBridge"
DATA = Path(__file__).resolve().parent / "data"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any test that tries to reach a real host fails loudly instead of hitting Hoppie / SayIntentions."""
    real = socket.getaddrinfo

    def guarded(host, *args, **kwargs):
        if host not in ("localhost", "127.0.0.1", "::1", None):
            raise AssertionError(f"test tried to reach the network: {host}")
        return real(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", guarded)


@pytest.fixture
def xplane_root(tmp_path) -> Path:
    """A throw-away 'X-Plane folder': the settings file goes under Output/preferences, never in a real install."""
    root = tmp_path / "X-Plane 12"
    (root / "Output" / "preferences").mkdir(parents=True)
    return root


@pytest.fixture
def reply():
    """Text of a sample server reply from tests/data/replies, exactly as the server sends it."""
    return lambda name: (DATA / "replies" / name).read_text(encoding="utf-8")
