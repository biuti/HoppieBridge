import json

import pytest

from expected import DREF_PREFIX, NUMBER_DREFS, STRING_DREFS
from fakes import xp as fake_xp
from PI_HoppieBridge.scripts import dref

AVIONICS = "sim/cockpit/electrical/avionics_on"


@pytest.fixture
def sim(monkeypatch):
    """The Dref class on top of the fake dataref API."""
    fake_xp.sim.__init__()
    monkeypatch.setattr(dref, "create_dataref", fake_xp.create_dataref)
    monkeypatch.setattr(dref, "find_dataref", fake_xp.find_dataref)
    monkeypatch.setattr(dref, "DataRef", fake_xp.DataRef)
    return fake_xp.sim


@pytest.fixture
def d(sim):
    return dref.Dref()


def set_(sim, name, value):
    sim.datarefs[DREF_PREFIX + name] = value


# ---------------- creation ----------------

def test_every_dataref_is_created(sim, d):
    assert {k for k in sim.datarefs if k.startswith(DREF_PREFIX)} == {
        DREF_PREFIX + n for n in (*STRING_DREFS, *NUMBER_DREFS)}


def test_defaults_are_written_but_send_queue_is_only_read(sim, d):
    written = {name: value for name, value in sim.writes}
    assert DREF_PREFIX + "send_queue" not in written
    assert all(written[DREF_PREFIX + n] == "" for n in STRING_DREFS if n != "send_queue")
    assert all(written[DREF_PREFIX + n] == 0 for n in NUMBER_DREFS)


@pytest.mark.parametrize("broken", ["callsign", "avionics"])
def test_unusable_datarefs_are_refused(sim, monkeypatch, broken):
    if broken == "callsign":
        monkeypatch.setattr(dref, "create_dataref", lambda name, dtype: object())
    else:
        monkeypatch.setattr(dref, "find_dataref", lambda name: None)
    with pytest.raises(TypeError):
        dref.Dref()


# ---------------- simple values ----------------

def test_avionics_are_on_only_for_exactly_1(sim, d):
    for value, expected in ((1, True), (0, False), (2, False), (0.0, False)):
        sim.datarefs[AVIONICS] = value
        assert d.avionics_powered is expected


def test_callsign_and_send_callsign(sim, d):
    d.send_callsign = "  ABC123 "
    assert d.send_callsign == "ABC123"
    d.callsign = "ABC123"
    assert sim.datarefs[DREF_PREFIX + "callsign"] == "ABC123" and d.callsign == "ABC123"
    d.send_callsign = ""
    assert d.send_callsign == ""


@pytest.mark.parametrize("name", ["fast_poll", "comm_ready", "clear_requested"])
def test_flags_are_true_for_any_non_zero_value(sim, d, name):
    dataref = {"fast_poll": "poll_frequency_fast", "comm_ready": "comm_ready", "clear_requested": "poll_queue_clear"}[name]
    for value, expected in ((1, True), (5, True), (0, False)):
        set_(sim, dataref, value)
        assert getattr(d, name) is expected


def test_comm_ready_is_written_as_1_or_0(sim, d):
    d.comm_ready = True
    assert sim.datarefs[DREF_PREFIX + "comm_ready"] == 1
    d.comm_ready = False
    assert sim.datarefs[DREF_PREFIX + "comm_ready"] == 0


# ---------------- outbox ----------------

def test_outbox_structured(sim, d):
    set_(sim, "send_message_to", " SERVER ")
    set_(sim, "send_message_type", "inforeq")
    set_(sim, "send_message_packet", "METAR LIPE ")
    assert d.outbox == {"to": "SERVER", "type": "inforeq", "packet": "METAR LIPE"}


def test_outbox_legacy_queue(sim, d):
    set_(sim, "send_queue", '{"to": "SERVER", "type": "telex", "packet": "hi"}')
    assert d.outbox == {"to": "SERVER", "type": "telex", "packet": "hi"}


def test_outbox_structured_wins_over_the_queue(sim, d):
    for name, value in (("send_message_to", "A"), ("send_message_type", "telex"), ("send_message_packet", "fields")):
        set_(sim, name, value)
    set_(sim, "send_queue", '{"to": "B", "type": "telex", "packet": "queue"}')
    assert d.outbox["packet"] == "fields"


@pytest.mark.parametrize("missing", ["send_message_to", "send_message_type", "send_message_packet"])
def test_outbox_incomplete_structured_message_is_skipped(sim, d, missing):
    for name, value in (("send_message_to", "A"), ("send_message_type", "telex"), ("send_message_packet", "x")):
        set_(sim, name, "  " if name == missing else value)
    assert d.outbox == {}
    set_(sim, "send_queue", '{"to": "B", "type": "telex", "packet": "queue"}')
    assert d.outbox["packet"] == "queue"


def test_outbox_empty(sim, d):
    assert d.outbox == {}


def test_clear_outbox_empties_structured_fields_and_queue(sim, d):
    for name in ("send_message_to", "send_message_type", "send_message_packet", "send_queue"):
        set_(sim, name, "something")
    d.clear_outbox()
    assert all(sim.datarefs[DREF_PREFIX + n] == "" for n in
               ("send_message_to", "send_message_type", "send_message_packet", "send_queue"))


def test_clear_outbox_leaves_the_rest_alone(sim, d):
    set_(sim, "callsign", "ABC123")
    set_(sim, "poll_queue", '{"poll": "ok"}')
    d.clear_outbox()
    assert sim.datarefs[DREF_PREFIX + "callsign"] == "ABC123" and sim.datarefs[DREF_PREFIX + "poll_queue"]


# ---------------- inbox ----------------

def test_publish_fills_the_queue_and_the_four_fields_in_this_order(sim, d):
    sim.writes.clear()
    d.publish({"poll": "{LIMC telex {hello}}"})
    assert sim.writes == [
        (DREF_PREFIX + "poll_queue", '{"poll": "{LIMC telex {hello}}"}'),
        (DREF_PREFIX + "poll_message_origin", "poll"),
        (DREF_PREFIX + "poll_message_from", "LIMC"),
        (DREF_PREFIX + "poll_message_type", "telex"),
        (DREF_PREFIX + "poll_message_packet", "hello"),
    ]
    assert d.inbox == {"poll": "{LIMC telex {hello}}"}


def test_publish_of_a_message_without_structure_leaves_the_fields_empty(sim, d):
    d.publish({"response": "ok"})
    assert [sim.datarefs[DREF_PREFIX + n] for n in
            ("poll_message_origin", "poll_message_from", "poll_message_type", "poll_message_packet")] == [
        "response", "", "", "ok"]


def test_publish_replaces_the_previous_message_completely(sim, d):
    d.publish({"poll": "{LIMC telex {hello}}"})
    d.publish({"response": "ok"})
    assert sim.datarefs[DREF_PREFIX + "poll_message_from"] == ""
    assert json.loads(sim.datarefs[DREF_PREFIX + "poll_queue"]) == {"response": "ok"}


def test_clear_inbox_empties_everything_and_acknowledges_the_request(sim, d):
    d.publish({"poll": "{LIMC telex {hello}}"})
    set_(sim, "poll_queue_clear", 1)
    assert d.clear_requested
    d.clear_inbox()
    assert d.inbox == {} and not d.clear_requested
    assert all(sim.datarefs[DREF_PREFIX + n] == "" for n in
               ("poll_queue", "poll_message_origin", "poll_message_from", "poll_message_type", "poll_message_packet"))


def test_a_client_can_empty_the_inbox_by_writing_to_it(sim, d):
    d.publish({"poll": "ok"})
    set_(sim, "poll_queue", "")
    assert d.inbox == {}


# ---------------- a failing read never stops the loop ----------------

class Exploding:
    @property
    def value(self):
        raise RuntimeError("dataref gone")


@pytest.mark.parametrize("prop, default", [
    ("callsign", ""), ("send_callsign", ""), ("inbox", {}), ("outbox", {}), ("clear_requested", False),
    ("comm_ready", False), ("fast_poll", False), ("avionics_powered", False),
])
def test_failing_read_gives_the_default(sim, d, prop, default):
    for name in list(d._refs):
        d._refs[name] = Exploding()
    d._avionics = Exploding()
    assert getattr(d, prop) == default
