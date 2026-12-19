import json
import logging

import pytest

from expected import DREF_PREFIX, NUMBER_DREFS, STRING_DREFS

pytestmark = pytest.mark.integration


def test_plugin_identity_and_start(plugin_env):
    p = plugin_env.plugin.PythonInterface()
    name, sig, desc = p.XPluginStart()
    assert name == f"HoppieBridge - v{plugin_env.scripts.__version__}"
    assert sig == "xppython3.hoppiebridge"          # a changed signature would orphan every client plugin


def test_enable_creates_every_dataref_with_its_default(make_plugin):
    h = make_plugin(callsign=None)
    for name in STRING_DREFS:
        assert (DREF_PREFIX + name) in h.sim.datarefs, name
    for name in NUMBER_DREFS:
        assert h.sim.datarefs[DREF_PREFIX + name] == 0, name
    assert all(h.get(n) == "" for n in STRING_DREFS)


def test_enable_creates_one_flight_loop_and_returns_1(plugin_env):
    p = plugin_env.plugin.PythonInterface()
    p.XPluginStart()
    assert p.XPluginEnable() == 1
    assert len(plugin_env.sim.flight_loops) == 1


def test_enable_turns_on_native_widget_windows(plugin_env):
    p = plugin_env.plugin.PythonInterface()
    p.XPluginEnable()
    assert plugin_env.sim.features["XPLM_USE_NATIVE_WIDGET_WINDOWS"] == 1


def test_disable_does_nothing_and_enable_again_creates_nothing_new(make_plugin):
    h = make_plugin()
    dref, loop = h.p.dref, h.p.loop_id
    h.set("callsign", "KEEP")
    h.set("comm_ready", 1)

    h.p.XPluginDisable()
    assert h.sim.flight_loops and h.get("callsign") == "KEEP" and h.get("comm_ready") == 1   # as in v2.2

    h.p.XPluginEnable()
    assert h.p.dref is dref and h.p.loop_id == loop
    assert len(h.sim.flight_loops) == 1


def test_stop_destroys_loop_and_menu(make_plugin):
    h = make_plugin()
    h.p.XPluginStop()
    assert h.sim.flight_loops == {} and h.sim.menus == {}


def test_menu_and_command_are_registered(make_plugin):
    h = make_plugin()
    assert [i[0] for i in h.sim.menus[h.p.main_menu]["items"]] == ["Monitor"]
    assert "hoppiebridge/monitor_window_toggle" in h.sim.commands


def test_loop_survives_an_unexpected_error(make_plugin, monkeypatch):
    h = make_plugin()
    h.get_ready()
    real_step = h.p.step
    monkeypatch.setattr(h.p, "step", lambda: 1 / 0)
    assert h.p.loop_callback(5, 5, 0, None) == h.env.plugin.DEFAULT_SCHEDULE
    assert any("unmanaged error in flight loop" in line for line in h.log)

    monkeypatch.setattr(h.p, "step", real_step)
    h.clock.advance(100)
    n = len(h.server.requests)
    h.tick()
    assert len(h.server.requests) == n + 1            # business as usual afterwards


def test_datarefs_not_available_is_reported_not_raised(plugin_env, monkeypatch):
    monkeypatch.setattr(plugin_env.dref, "find_dataref", lambda name: object())   # not a DataRef
    p = plugin_env.plugin.PythonInterface()
    assert p.XPluginEnable() == 1
    assert p.dref is None
    plugin_env.sim.run_flight_loops(1)
    assert p.status == "System Error"
    assert any("datarefs not created" in line for line in plugin_env.sim.log)


# ---- settings ----

def test_first_run_opens_the_monitor_and_stop_saves_settings(make_plugin):
    h = make_plugin(settings=False, callsign=None)
    assert h.p.first_run and h.p.monitor is not None
    assert not h.env.settings_file.exists()

    h.p.XPluginStop()
    saved = json.loads(h.env.settings_file.read_text())["settings"]
    assert saved == {"hoppie_logon": "", "sayintentions_logon": "", "selected_server": "hoppie"}


def test_saved_settings_are_loaded_and_no_window_opens(make_plugin):
    h = make_plugin(hoppie_logon="H1", sayintentions_logon="S1", selected_server="sayintentions")
    assert not h.p.first_run and h.p.monitor is None
    assert h.p.logons == {"hoppie": "H1", "sayintentions": "S1"} and h.p.server == "sayintentions"
    assert h.p.logon == "S1"


def test_old_single_logon_setting_is_the_hoppie_logon(plugin_env):
    plugin_env.settings_file.write_text(json.dumps({"settings": {"logon": "OLDLOGON"}}))
    p = plugin_env.plugin.PythonInterface()
    assert p.logons["hoppie"] == "OLDLOGON" and p.server == "hoppie" and not p.first_run


def test_unknown_selected_server_means_sayintentions(plugin_env):
    # kept from v2.2: only the exact word 'hoppie' selects Hoppie
    plugin_env.settings_file.write_text(json.dumps({"settings": {"hoppie_logon": "H", "selected_server": "typo"}}))
    assert plugin_env.plugin.PythonInterface().server == "sayintentions"


@pytest.mark.parametrize("content", ["{not json", "[]", "null", json.dumps({"settings": {}}), json.dumps({})])
def test_unusable_settings_file_is_a_first_run(plugin_env, content):
    plugin_env.settings_file.write_text(content)
    p = plugin_env.plugin.PythonInterface()
    assert p.first_run and p.logons == {"hoppie": "", "sayintentions": ""} and p.server == "hoppie"


def test_corrupted_settings_file_is_logged_as_warning(plugin_env):
    plugin_env.settings_file.write_text("{not json")
    plugin_env.plugin.PythonInterface()
    assert any("settings not loaded" in line for line in plugin_env.sim.log)


def test_settings_that_cannot_be_saved_are_reported(make_plugin):
    h = make_plugin()
    h.p.config_file = h.env.root / "missing folder" / "hoppiebridge.prf"
    h.p.save_settings()
    assert h.p.status == "Error saving settings"
    assert any("settings not saved" in line for line in h.log)


# ---- logging ----

def test_beta_builds_log_at_debug_level(plugin_env):
    assert "beta" in plugin_env.scripts.__version__          # this test follows the version: delete it for releases
    assert logging.getLogger("HoppieBridge").level == logging.DEBUG
