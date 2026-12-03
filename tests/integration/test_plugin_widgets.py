import json

import pytest

pytestmark = pytest.mark.integration


@pytest.fixture
def window(make_plugin):
    """Plugin with the monitor window open (first run: no settings saved)."""
    h = make_plugin(settings=False, callsign=None)
    return h, h.p.monitor


def press(h, widget):
    return h.sim.send_widget_message(widget, h.env.xp.Msg_PushButtonPressed, widget)


def radio(h, widget, state):
    return h.sim.send_widget_message(widget, h.env.xp.Msg_ButtonStateChanged, widget, state)


def button_of(w, server):
    return next(b for b, name in w.server_buttons.items() if name == server)


def shown(h, widget):
    return h.sim.widgets[widget]["visible"]


def message_lines(h, w):
    return [h.sim.widgets[line]["desc"] for line in w.content_lines]


# ---------------- opening and closing ----------------

def test_first_run_opens_the_window_asking_for_the_logon(window):
    h, w = window
    assert h.sim.windows[w.widget]["title"] == f"HoppieBridge v{h.env.scripts.__version__}"
    assert shown(h, w.logon_input) and shown(h, w.save_button)
    assert not shown(h, w.logon_caption) and not shown(h, w.edit_button)
    assert h.sim.keyboard_focus == w.logon_input


def test_window_is_not_opened_when_settings_exist(hoppie):
    assert hoppie.p.monitor is None


def test_menu_opens_the_window_and_the_command_toggles_it(hoppie):
    hoppie.p.menu_callback(hoppie.p.main_menu, 1)
    w = hoppie.p.monitor
    assert hoppie.sim.windows[w.widget]["visible"]

    toggle = hoppie.sim.commands["hoppiebridge/monitor_window_toggle"]
    toggle(2, 0.0)                                       # only the begin phase counts
    assert hoppie.sim.windows[w.widget]["visible"]
    toggle(0, 0.0)
    assert not hoppie.sim.windows[w.widget]["visible"]
    toggle(0, 0.0)
    assert hoppie.sim.windows[w.widget]["visible"]


def test_command_opens_the_window_the_first_time(hoppie):
    hoppie.sim.commands["hoppiebridge/monitor_window_toggle"](0, 0.0)
    assert hoppie.p.monitor is not None


def test_close_button_hides_the_window_and_the_menu_shows_it_again(window):
    h, w = window
    assert h.sim.send_widget_message(w.widget, h.env.xp.Message_CloseButtonPushed) == 1
    assert not h.sim.windows[w.widget]["visible"]
    h.p.menu_callback(h.p.main_menu, 1)
    assert h.p.monitor is w and h.sim.windows[w.widget]["visible"]


def test_popout_button_switches_the_window_position(window):
    h, w = window
    press(h, w.popout_button)
    assert h.sim.windows[w.widget]["popped_out"]
    press(h, w.popout_button)
    assert not h.sim.windows[w.widget]["popped_out"]


def test_stop_destroys_the_window(window):
    h, w = window
    h.p.XPluginStop()
    assert h.sim.widgets == {}


def test_widget_messages_after_the_window_is_gone_are_ignored(window):
    h, w = window
    h.p.monitor = None
    assert h.sim.send_widget_message(w.widget, h.env.xp.Msg_Paint) == 1


# ---------------- logon ----------------

def test_save_stores_the_logon_for_the_selected_server_and_masks_it(window):
    h, w = window
    h.sim.widgets[w.logon_input]["desc"] = "  NEWLOGON "
    assert press(h, w.save_button) == 1

    assert h.p.logons == {"hoppie": "NEWLOGON", "sayintentions": ""}
    assert json.loads(h.env.settings_file.read_text())["settings"]["hoppie_logon"] == "NEWLOGON"
    assert h.p.status == "settings saved"
    assert h.sim.widgets[w.logon_caption]["desc"] == "***OGON"
    assert shown(h, w.logon_caption) and shown(h, w.edit_button)
    assert not shown(h, w.logon_input) and not shown(h, w.save_button)


def test_change_shows_the_input_again_with_the_current_logon(window):
    h, w = window
    h.sim.widgets[w.logon_input]["desc"] = "NEWLOGON"
    press(h, w.save_button)
    h.sim.widgets[w.logon_input]["desc"] = ""            # the field was emptied meanwhile

    assert press(h, w.edit_button) == 1
    assert h.sim.widgets[w.logon_input]["desc"] == "NEWLOGON"
    assert shown(h, w.logon_input) and shown(h, w.save_button) and not shown(h, w.edit_button)


def test_saved_logon_makes_the_bridge_start(window):
    h, w = window
    h.set("send_callsign", "ABC123")
    h.sim.datarefs[h.avionics] = 1
    h.tick()
    assert h.p.status == "Set Hoppie Logon"

    h.sim.widgets[w.logon_input]["desc"] = "NEWLOGON"
    press(h, w.save_button)
    h.tick()
    assert h.server.polls[0].payload["logon"] == "NEWLOGON"


# ---------------- server selection ----------------

def test_server_buttons_are_exclusive_and_the_choice_is_saved(window):
    h, w = window
    hoppie, say = button_of(w, "hoppie"), button_of(w, "sayintentions")
    props = lambda b: h.sim.widgets[b]["props"][h.env.xp.Property_ButtonState]
    assert (props(hoppie), props(say)) == (1, 0)

    assert radio(h, say, 1) == 1
    assert h.p.server == "sayintentions" and (props(hoppie), props(say)) == (0, 1)
    assert json.loads(h.env.settings_file.read_text())["settings"]["selected_server"] == "sayintentions"


def test_clicking_the_selected_server_again_keeps_it_selected(window):
    h, w = window
    say = button_of(w, "sayintentions")
    radio(h, say, 1)
    radio(h, say, 0)
    assert h.p.server == "sayintentions"
    assert h.sim.widgets[say]["props"][h.env.xp.Property_ButtonState] == 1


def test_each_server_has_its_own_logon(make_plugin):
    h = make_plugin(hoppie_logon="HOPLOGON", sayintentions_logon="", settings=True)
    h.p.show_monitor()
    w = h.p.monitor
    assert shown(h, w.logon_caption) and h.sim.widgets[w.logon_caption]["desc"] == "***OGON"

    radio(h, button_of(w, "sayintentions"), 1)           # no logon for this one yet: the input comes back
    assert shown(h, w.logon_input) and not shown(h, w.logon_caption)
    h.sim.widgets[w.logon_input]["desc"] = "SAYLOGON"
    press(h, w.save_button)
    assert h.p.logons == {"hoppie": "HOPLOGON", "sayintentions": "SAYLOGON"}

    h.tick()
    assert h.server.polls[0].payload["logon"] == "SAYLOGON"


# ---------------- what the window shows ----------------

def test_info_line_follows_the_status(window):
    h, w = window
    h.tick()
    h.sim.send_widget_message(w.widget, h.env.xp.Msg_Paint)
    assert h.sim.widgets[w.info_line]["desc"] == "Set Hoppie Logon"


def test_received_message_is_listed(make_plugin):
    h = make_plugin()
    h.p.show_monitor()
    w = h.p.monitor
    h.server.reply("ok {LIMC telex {hello}}")
    h.tick(3)
    h.sim.send_widget_message(w.widget, h.env.xp.Msg_Paint)
    assert message_lines(h, w)[0] == "- poll: {LIMC telex {hello}}"
    assert set(message_lines(h, w)[1:]) == {"--"}


def test_long_message_wraps_to_the_window_and_is_cut_at_its_last_line(make_plugin, reply):
    h = make_plugin()
    h.p.show_monitor()
    w = h.p.monitor
    h.get_ready()
    h.server.reply(reply("response_atis.txt"))
    h.set("send_message_to", "SERVER"); h.set("send_message_type", "inforeq"); h.set("send_message_packet", "x")
    h.tick(2)
    h.sim.send_widget_message(w.widget, h.env.xp.Msg_Paint)

    lines = message_lines(h, w)
    assert lines[0].startswith("- response: {acars info {PAU")
    assert "--" not in lines                             # the whole window is used...
    assert all(h.env.xp.measureString(None, l) < w.content_width for l in lines)
    assert h.get("poll_message_packet").endswith("CONFIRM ATIS INFO GOLF ON INITIAL CONTACT")   # ...the dataref has it all


def test_a_shorter_message_leaves_nothing_of_the_previous_one(make_plugin, reply):
    h = make_plugin()
    h.p.show_monitor()
    w = h.p.monitor
    h.get_ready()
    for text in (reply("response_atis.txt"), "ok {A telex {short}}"):
        h.server.reply(text)
        h.set("send_message_to", "SERVER"); h.set("send_message_type", "inforeq"); h.set("send_message_packet", "x")
        h.tick(2)
        h.sim.send_widget_message(w.widget, h.env.xp.Msg_Paint)
        h.client_clears_inbox()
        h.tick()
    assert message_lines(h, w)[0] == "- response: {A telex {short}}"
    assert set(message_lines(h, w)[1:]) == {"--"}


def test_message_received_while_the_window_was_closed_is_shown_when_it_opens(hoppie):
    hoppie.server.reply("ok {LIMC telex {hello}}")
    hoppie.tick(3)
    assert hoppie.p.monitor is None

    hoppie.p.show_monitor()
    w = hoppie.p.monitor
    hoppie.sim.send_widget_message(w.widget, hoppie.env.xp.Msg_Paint)
    assert message_lines(hoppie, w)[0] == "- poll: {LIMC telex {hello}}"
