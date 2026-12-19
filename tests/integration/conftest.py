"""Fixtures that load the plugin *inside* the fake X-Plane, with a scripted ACARS server."""
import importlib
import json
import logging
import sys
from types import SimpleNamespace

import pytest

from fakes import xp as fake_xp
from fakes.acars import Clock, ScriptedServer

PKG = "PI_HoppieBridge"


def _is_plugin_module(name: str) -> bool:
    return name == PKG or name.startswith(PKG + ".")


@pytest.fixture
def plugin_env(xplane_root, monkeypatch):
    """Import PI_HoppieBridge with a fake `xp` present, exactly as XPPython3 would.

    scripts/__init__.py decides at import time whether xp exists (xp = None otherwise),
    and widget.py calls xp.getFontDimensions in its module body. So the plugin modules
    must be imported *after* the fake is installed, and thrown away afterwards so the
    xp-less modules used by the unit tests are untouched.
    """
    saved = {k: v for k, v in sys.modules.items() if _is_plugin_module(k)}
    for k in saved:
        del sys.modules[k]

    fake_xp.sim.__init__()                       # fresh simulator state
    fake_xp.sim.prefs_path = str(xplane_root / "Output" / "preferences" / "X-Plane.prf")
    fake_xp.install()

    plugin = importlib.import_module(f"{PKG}.{PKG}")
    yield SimpleNamespace(
        plugin=plugin,
        scripts=importlib.import_module(f"{PKG}.scripts"),
        bridge=importlib.import_module(f"{PKG}.scripts.bridge"),
        dref=importlib.import_module(f"{PKG}.scripts.dref"),
        sim=fake_xp.sim,
        xp=fake_xp,
        root=xplane_root,
        settings_file=xplane_root / "Output" / "preferences" / "hoppiebridge.prf",
    )

    fake_xp.uninstall()
    for k in [k for k in sys.modules if _is_plugin_module(k)]:
        del sys.modules[k]
    sys.modules.update(saved)
    # the logging module is global: hand it back to the xp-less logger of the unit tests
    if f"{PKG}.scripts.logger" in saved:
        saved[f"{PKG}.scripts.logger"].setup()


class Harness:
    """A plugin instance running in the fake X-Plane, with a clock and a server under the test's control."""

    PREFIX = "hoppiebridge/"

    def __init__(self, env, server, clock):
        self.env, self.server, self.clock = env, server, clock
        self.sim = env.sim
        self.p = env.plugin.PythonInterface()
        self.p.XPluginStart()
        self.p.XPluginEnable()

    # ---- the simulator side ----
    def tick(self, n: int = 1) -> None:
        """n flight loops; the server job started by a loop is finished before the next one runs."""
        for _ in range(n):
            self.sim.run_flight_loops(1, dt=5.0)
            if self.p.task:
                self.p.task.join(timeout=5)

    def set(self, name: str, value) -> None:
        self.sim.datarefs[self.PREFIX + name] = value

    def get(self, name: str):
        return self.sim.datarefs[self.PREFIX + name]

    @property
    def avionics(self) -> str:
        return "sim/cockpit/electrical/avionics_on"

    @property
    def inbox(self) -> dict:
        raw = self.get("poll_queue")
        return json.loads(raw) if raw else {}

    def message(self, origin, source, msg_type, packet) -> bool:
        """True if the poll_message_* datarefs hold exactly this message"""
        return (self.get("poll_message_origin"), self.get("poll_message_from"),
                self.get("poll_message_type"), self.get("poll_message_packet")) == (
            origin or "", source or "", msg_type or "", packet or "")

    def client_clears_inbox(self) -> None:
        self.set("poll_queue_clear", 1)

    def get_ready(self) -> None:
        """Run the loop until the first poll succeeded; the 'ok' answer is published, then cleared like a client does"""
        self.tick(2)
        assert self.get("comm_ready") == 1
        self.client_clears_inbox()
        self.tick()
        assert self.inbox == {}

    @property
    def log(self) -> list[str]:
        return self.sim.log


@pytest.fixture
def make_plugin(plugin_env, monkeypatch):
    """Factory: plugin enabled in the fake X-Plane with a logon saved, avionics on and the callsign set,
    unless told otherwise. The server, the clock and the poll interval (lowest of the range) are under control."""
    env = plugin_env

    def factory(*, hoppie_logon="HOPLOGON", sayintentions_logon="SAYLOGON", selected_server="hoppie",
                avionics=1, callsign="ABC123", settings=True) -> Harness:
        server = ScriptedServer(env.bridge.AcarsResult)
        monkeypatch.setattr(env.bridge.Bridge, "run", staticmethod(server.run))
        clock = Clock()
        monkeypatch.setattr(env.plugin, "monotonic", clock)
        monkeypatch.setattr(env.plugin.random, "randint", lambda low, high: low)
        if settings:
            env.settings_file.write_text(json.dumps({"settings": {
                "hoppie_logon": hoppie_logon, "sayintentions_logon": sayintentions_logon,
                "selected_server": selected_server}}))
        env.sim.datarefs["sim/cockpit/electrical/avionics_on"] = avionics
        h = Harness(env, server, clock)
        if callsign:
            h.set("send_callsign", callsign)
        return h

    return factory


@pytest.fixture
def hoppie(make_plugin) -> Harness:
    return make_plugin()


@pytest.fixture
def debug_log():
    """The plugin logger at DEBUG whatever the version string says (beta builds do it by themselves)."""
    logger = logging.getLogger("HoppieBridge")
    old = logger.level
    logger.setLevel(logging.DEBUG)
    yield
    logger.setLevel(old)
