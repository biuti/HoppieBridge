"""The reason the plugin exists: what goes to the server, what comes back, and what happens to the datarefs.

Several tests describe behavior inherited from v2.2 on purpose ("kept from v2.2"): no message may be
suppressed in either direction, so these rules change only deliberately.
"""
import pytest

from expected import HOPPIE_URL, REPLIES, SAYINTENTIONS_URL
from fakes.acars import Fail

pytestmark = pytest.mark.integration

POLL_PAYLOAD = {"logon": "HOPLOGON", "from": "ABC123", "to": "ABC123", "type": "poll"}


def send_structured(h, to="SERVER", msg_type="inforeq", packet="METAR LIPE"):
    h.set("send_message_to", to)
    h.set("send_message_type", msg_type)
    h.set("send_message_packet", packet)


# ---------------- what blocks the bridge ----------------

def test_nothing_happens_with_avionics_off(make_plugin):
    h = make_plugin(avionics=0)
    h.set("comm_ready", 1)
    h.tick(3)
    assert h.p.status == "System off" and h.get("comm_ready") == 0
    assert h.server.requests == []

    h.sim.datarefs[h.avionics] = 1
    h.tick()
    assert h.server.polls


def test_logon_is_asked_for_the_selected_server(make_plugin):
    h = make_plugin(hoppie_logon="")
    h.tick()
    assert h.p.status == "Set Hoppie Logon" and h.server.requests == []

    h.p.server = "sayintentions"
    h.p.logons["sayintentions"] = ""
    h.tick()
    assert h.p.status == "Set SayIntentions Logon"


def test_callsign_is_needed_and_trimmed(make_plugin):
    h = make_plugin(callsign=None)
    h.tick()
    assert h.p.status == "waiting for callsign ..." and h.server.requests == []

    h.set("send_callsign", "  DEF456 ")
    h.tick()
    assert h.get("callsign") == "DEF456" and h.get("send_callsign") == ""
    assert h.server.polls[0].payload["from"] == "DEF456"


def test_changing_callsign_applies_to_the_next_request(hoppie):
    hoppie.get_ready()
    hoppie.set("send_callsign", "NEW789")
    hoppie.clock.advance(100)
    hoppie.tick()
    assert hoppie.server.polls[-1].payload["from"] == "NEW789"
    assert hoppie.server.polls[-1].payload["to"] == "NEW789"


def test_comm_ready_drops_when_a_condition_is_lost(hoppie):
    hoppie.get_ready()
    hoppie.sim.datarefs[hoppie.avionics] = 0
    hoppie.tick()
    assert hoppie.get("comm_ready") == 0


# ---------------- polling ----------------

def test_first_poll_payload_and_ready(hoppie):
    hoppie.tick()                                        # starts the poll
    request = hoppie.server.polls[0]
    assert request.url == HOPPIE_URL and request.payload == POLL_PAYLOAD
    assert hoppie.get("comm_ready") == 0                 # not before the server answered

    hoppie.tick()                                        # collects the answer
    assert hoppie.get("comm_ready") == 1 and hoppie.p.status == "ACARS ready"
    assert hoppie.get("poll_queue") == ""                # this 'ok' is not a message


def test_poll_goes_to_the_selected_server_with_its_logon(make_plugin):
    h = make_plugin(selected_server="sayintentions")
    h.tick()
    assert h.server.polls[0].url == SAYINTENTIONS_URL
    assert h.server.polls[0].payload["logon"] == "SAYLOGON"


def test_until_the_first_success_every_loop_polls_again(hoppie):
    # kept from v2.2: while comm_ready is 0 the poll schedule does not apply
    hoppie.server.reply(Fail("Connection timeout"), Fail("Connection timeout"))
    hoppie.tick(6)
    assert len(hoppie.server.polls) == 3
    assert hoppie.get("comm_ready") == 1


def test_polls_follow_the_normal_schedule(hoppie):
    hoppie.get_ready()
    n = len(hoppie.server.polls)

    hoppie.clock.advance(44)                             # the shortest interval is 45 s
    hoppie.tick()
    assert len(hoppie.server.polls) == n and hoppie.p.status == "ACARS idle"

    hoppie.clock.advance(1)
    hoppie.tick()
    assert len(hoppie.server.polls) == n + 1


def test_fast_poll_dataref_shortens_the_interval(hoppie):
    hoppie.get_ready()
    hoppie.set("poll_frequency_fast", 1)
    hoppie.clock.advance(100)
    hoppie.tick(2)                                       # a poll, then its answer: next one is due in 12 s
    n = len(hoppie.server.polls)

    hoppie.clock.advance(11)
    hoppie.tick()
    assert len(hoppie.server.polls) == n
    hoppie.clock.advance(1)
    hoppie.tick()
    assert len(hoppie.server.polls) == n + 1


def test_the_ok_of_an_empty_poll_is_published_as_a_message(hoppie):
    # kept from v2.2: clients see {'poll': 'ok'} after every empty poll
    hoppie.get_ready()
    hoppie.clock.advance(100)
    hoppie.tick(2)
    assert hoppie.inbox == {"poll": "ok"}
    assert hoppie.message("poll", None, None, "ok")
    assert hoppie.p.status == "New Message received ..."


@pytest.mark.parametrize("name", [n for n, r in REPLIES.items() if r["kind"] == "poll"])
def test_every_sample_poll_reply_reaches_the_datarefs(hoppie, reply, name):
    hoppie.get_ready()
    hoppie.server.reply(reply(name))
    hoppie.clock.advance(100)
    hoppie.tick(2)
    expected = REPLIES[name]["parsed"][0]
    assert hoppie.message(*expected)
    assert hoppie.inbox == {"poll": (REPLIES[name]["blocks"] or [reply(name)])[0]}


def test_polled_error_is_a_message_and_does_not_make_the_bridge_ready(hoppie, reply):
    hoppie.server.reply(reply("poll_error.txt"))
    hoppie.tick(2)
    assert hoppie.get("comm_ready") == 0
    assert hoppie.message("poll", None, None, "error {illegal logon code}")


# ---------------- received messages, one at a time ----------------

def test_chained_messages_are_delivered_in_order_none_lost(hoppie, reply):
    hoppie.get_ready()
    hoppie.server.reply(reply("poll_chained.txt"))
    hoppie.clock.advance(100)
    hoppie.tick(2)
    assert hoppie.message("poll", "LIMC", "telex", "hello")
    assert hoppie.p.status == "a New Message has been queued ..."
    assert len(hoppie.p.pending_inbox) == 1

    hoppie.tick(2)                                       # the client has not cleared: the first stays
    assert hoppie.message("poll", "LIMC", "telex", "hello")

    hoppie.client_clears_inbox()
    hoppie.tick()
    assert hoppie.get("poll_queue_clear") == 0           # acknowledged
    assert hoppie.message("poll", "LIRF", "cpdlc", "/data2/1//NE/WILCO")
    assert not hoppie.p.pending_inbox


def test_new_messages_wait_behind_an_uncleared_one(hoppie):
    hoppie.get_ready()
    hoppie.server.reply("ok {A telex {one}}", "ok {B telex {two}}", "ok {C telex {three}}")
    for _ in range(3):
        hoppie.clock.advance(100)
        hoppie.tick(2)
    assert hoppie.message("poll", "A", "telex", "one")
    assert [m["poll"] for m in hoppie.p.pending_inbox] == ["{B telex {two}}", "{C telex {three}}"]

    seen = []
    for _ in range(2):
        hoppie.client_clears_inbox()
        hoppie.tick()
        seen.append(hoppie.get("poll_message_packet"))
    assert seen == ["two", "three"]


def test_clear_request_empties_all_inbox_datarefs(hoppie, reply):
    hoppie.server.reply(reply("poll_one_message.txt"))
    hoppie.tick(3)                                       # the first poll is answered by a message
    assert hoppie.message("poll", "LIMC", "telex", "hello")
    hoppie.client_clears_inbox()
    hoppie.tick()
    assert hoppie.inbox == {}
    assert all(hoppie.get(n) == "" for n in ("poll_queue", "poll_message_origin", "poll_message_from",
                                             "poll_message_type", "poll_message_packet"))


def test_inbox_is_not_overwritten_while_a_client_may_still_read_it(hoppie, reply):
    hoppie.get_ready()
    hoppie.server.reply(reply("poll_one_message.txt"), "ok {X telex {later}}")
    for _ in range(2):
        hoppie.clock.advance(100)
        hoppie.tick(2)
    assert hoppie.message("poll", "LIMC", "telex", "hello")
    assert hoppie.p.pending_inbox[0] == {"poll": "{X telex {later}}"}


# ---------------- sending ----------------

def test_structured_message_is_sent_and_cleared(hoppie):
    hoppie.get_ready()
    send_structured(hoppie)
    hoppie.tick()
    request = hoppie.server.sent[0]
    assert request.url == HOPPIE_URL
    assert request.payload == {"to": "SERVER", "type": "inforeq", "packet": "METAR LIPE",
                               "from": "ABC123", "logon": "HOPLOGON"}
    assert all(hoppie.get(n) == "" for n in ("send_message_to", "send_message_type", "send_message_packet"))


def test_structured_fields_are_trimmed(hoppie):
    hoppie.get_ready()
    send_structured(hoppie, to=" SERVER ", msg_type=" inforeq", packet="METAR LIPE  ")
    hoppie.tick()
    assert hoppie.server.sent[0].payload["to"] == "SERVER"
    assert hoppie.server.sent[0].payload["packet"] == "METAR LIPE"


@pytest.mark.parametrize("queue", [
    '{"to": "SERVER", "type": "inforeq", "packet": "METAR LIPE"}',
    "{'to': 'SERVER', 'type': 'inforeq', 'packet': 'METAR LIPE'}",
])
def test_legacy_send_queue_is_sent_and_cleared(hoppie, queue):
    hoppie.get_ready()
    hoppie.set("send_queue", queue)
    hoppie.tick()
    assert hoppie.server.sent[0].payload == {"to": "SERVER", "type": "inforeq", "packet": "METAR LIPE",
                                             "from": "ABC123", "logon": "HOPLOGON"}
    assert hoppie.get("send_queue") == ""


def test_the_plugin_decides_from_and_logon(hoppie):
    hoppie.get_ready()
    hoppie.set("send_queue", '{"to": "A", "type": "telex", "packet": "x", "from": "FAKE", "logon": "FAKE"}')
    hoppie.tick()
    payload = hoppie.server.sent[0].payload
    assert payload["from"] == "ABC123" and payload["logon"] == "HOPLOGON"


def test_structured_message_wins_and_everything_is_cleared(hoppie):
    hoppie.get_ready()
    send_structured(hoppie, packet="FROM FIELDS")
    hoppie.set("send_queue", '{"to": "B", "type": "telex", "packet": "FROM QUEUE"}')
    hoppie.tick()
    assert hoppie.server.sent[0].payload["packet"] == "FROM FIELDS"
    assert hoppie.get("send_queue") == ""                # kept from v2.2: the legacy message is dropped too


def test_incomplete_structured_message_is_ignored_not_cleared(hoppie):
    hoppie.get_ready()
    hoppie.set("send_message_to", "SERVER")
    hoppie.set("send_message_type", "inforeq")           # no packet
    hoppie.clock.advance(100)
    hoppie.tick()
    assert hoppie.server.sent == []
    assert hoppie.get("send_message_to") == "SERVER"

    hoppie.set("send_queue", '{"to": "B", "type": "telex", "packet": "legacy"}')
    hoppie.tick(2)
    assert hoppie.server.sent[0].payload["packet"] == "legacy"
    assert hoppie.get("send_message_to") == ""           # cleared together with the legacy message


@pytest.mark.parametrize("garbage", ["garbage", "[1, 2]", '{"to": "A", "type":', "{[]: 1}", "   "])
def test_unreadable_send_queue_sends_nothing(hoppie, garbage):
    hoppie.get_ready()
    hoppie.set("send_queue", garbage)
    hoppie.tick(2)
    assert hoppie.server.sent == []


def test_a_message_waits_until_the_bridge_is_ready(hoppie):
    send_structured(hoppie)
    hoppie.tick()                                        # first poll started: not ready yet
    assert hoppie.server.sent == []
    assert hoppie.get("send_message_packet") == "METAR LIPE"

    hoppie.tick()                                        # ready
    hoppie.tick()
    assert len(hoppie.server.sent) == 1


def test_a_message_written_while_a_job_runs_is_not_lost(hoppie):
    hoppie.get_ready()
    hoppie.clock.advance(100)
    hoppie.tick()                                        # poll started, answer not collected yet
    send_structured(hoppie)
    hoppie.tick()                                        # collects the poll
    assert hoppie.server.sent == []
    hoppie.client_clears_inbox()
    hoppie.tick()                                        # the message goes out
    assert hoppie.server.sent[0].payload["packet"] == "METAR LIPE"


def test_sending_pushes_the_next_poll_away(hoppie):
    hoppie.get_ready()
    n = len(hoppie.server.polls)
    send_structured(hoppie)
    hoppie.tick(2)
    hoppie.clock.advance(44)
    hoppie.tick()
    assert len(hoppie.server.polls) == n


def test_server_answer_to_a_message_is_published_as_response(hoppie, reply):
    hoppie.get_ready()
    send_structured(hoppie, packet="IVAOATIS LFBP")
    hoppie.server.reply(reply("response_atis.txt"))
    hoppie.tick(2)
    expected = REPLIES["response_atis.txt"]["parsed"][0]
    assert hoppie.message(*expected)
    assert hoppie.inbox == {"response": REPLIES["response_atis.txt"]["blocks"][0]}


def test_multiline_packet_arrives_whole(hoppie, reply):
    hoppie.get_ready()
    send_structured(hoppie)
    hoppie.server.reply(reply("response_multiline.txt"))
    hoppie.tick(2)
    assert hoppie.get("poll_message_packet") == "LFBP_GND ATIS IS NOT\nAVAILABLE"


def test_plain_ok_answer_is_published_as_response(hoppie):
    hoppie.get_ready()
    send_structured(hoppie, to="LIMC", msg_type="telex", packet="hi")
    hoppie.tick(2)
    assert hoppie.inbox == {"response": "ok"} and hoppie.message("response", None, None, "ok")


def test_answer_to_a_message_waits_behind_an_uncleared_inbox(hoppie):
    hoppie.get_ready()
    hoppie.server.reply("ok {A telex {incoming}}")
    hoppie.clock.advance(100)
    hoppie.tick(2)
    send_structured(hoppie)
    hoppie.server.reply("ok {acars info {answer}}")
    hoppie.tick(2)
    assert hoppie.message("poll", "A", "telex", "incoming")
    hoppie.client_clears_inbox()
    hoppie.tick()
    assert hoppie.message("response", "acars", "info", "answer")


def test_refused_message_is_reported_and_not_sent_again(hoppie):
    # kept from v2.2: the outbox is emptied when the message leaves; an error is only reported
    hoppie.get_ready()
    send_structured(hoppie)
    hoppie.server.reply(Fail("Message Error: error {illegal logon code}"))
    hoppie.tick(2)
    assert hoppie.p.status == "ACARS Error"
    assert any("ACARS response error: Message Error" in line for line in hoppie.log)
    assert hoppie.inbox == {}
    hoppie.tick(3)
    assert len(hoppie.server.sent) == 1


# ---------------- a slow server ----------------

def test_a_slow_server_never_gets_a_second_request_and_nothing_is_lost(hoppie):
    import threading
    release, started = threading.Event(), threading.Event()
    fast = hoppie.server.run

    def slow(url, payload, kind):
        started.set()
        release.wait(5)
        return fast(url, payload, kind)

    hoppie.env.bridge.Bridge.run = staticmethod(slow)
    hoppie.sim.run_flight_loops(1)                       # the first poll starts and hangs
    started.wait(5)
    send_structured(hoppie)
    hoppie.sim.run_flight_loops(3)                       # loops keep running meanwhile
    assert hoppie.server.requests == [] and hoppie.get("send_message_packet") == "METAR LIPE"

    release.set()
    hoppie.p.task.join(5)
    hoppie.tick(3)                                       # answer collected, then the waiting message goes out
    assert len(hoppie.server.polls) == 1 and len(hoppie.server.sent) == 1
    assert hoppie.get("comm_ready") == 1


# ---------------- errors on the way ----------------

def test_connection_error_is_reported_and_the_bridge_goes_on(hoppie):
    hoppie.get_ready()
    hoppie.server.reply(Fail("Timeout occurred while polling data"))
    hoppie.clock.advance(100)
    hoppie.tick(2)
    assert hoppie.p.status == "ACARS Error" and hoppie.inbox == {}
    assert hoppie.get("comm_ready") == 1                 # one lost poll does not take the bridge down
    assert any("ACARS poll error: Timeout occurred while polling data" in line for line in hoppie.log)

    hoppie.clock.advance(100)
    hoppie.tick(2)
    assert hoppie.inbox == {"poll": "ok"}                # the next poll works


def test_unexpected_exception_in_the_job_is_reported(hoppie):
    hoppie.get_ready()
    hoppie.server.reply(RuntimeError("boom"))
    hoppie.clock.advance(100)
    hoppie.tick(2)
    assert hoppie.p.status == "Connection task failed"
    assert any("ACARS task failed: boom" in line for line in hoppie.log)


def test_empty_answer_changes_nothing(hoppie):
    hoppie.get_ready()
    hoppie.server.reply("", "   ")
    for _ in range(2):
        hoppie.clock.advance(100)
        hoppie.tick(2)
    assert hoppie.inbox == {}


# ---------------- logs ----------------

def test_debug_log_shows_what_goes_to_and_comes_from_the_server(hoppie, debug_log, reply):
    hoppie.get_ready()
    send_structured(hoppie, packet="IVAOATIS LFBP")
    hoppie.server.reply(reply("response_multiline.txt"))
    hoppie.tick(2)
    to_server = [line for line in hoppie.log if "to server (response)" in line]
    from_server = [line for line in hoppie.log if "from server (response)" in line]
    assert len(to_server) == 1 and "'packet': 'IVAOATIS LFBP'" in to_server[0] and HOPPIE_URL in to_server[0]
    assert from_server == [f"[PI_HoppieBridge] * from server (response): {reply('response_multiline.txt')!r}"]
    assert any("to server (poll)" in line and "'type': 'poll'" in line for line in hoppie.log)
    assert any("from server (poll): 'ok'" in line for line in hoppie.log)


def test_logon_never_reaches_the_log(hoppie, debug_log, reply):
    hoppie.get_ready()
    send_structured(hoppie)
    hoppie.server.reply(reply("response_atis.txt"))
    hoppie.tick(2)
    assert hoppie.log
    assert not any("HOPLOGON" in line for line in hoppie.log)
    assert any("'logon': '***'" in line for line in hoppie.log)


def test_sent_message_is_in_the_normal_log_without_logon(hoppie):
    hoppie.get_ready()
    send_structured(hoppie)
    hoppie.tick()
    line = next(l for l in hoppie.log if "ACARS message sent (logon omitted)" in l)
    assert "'packet': 'METAR LIPE'" in line and "'from': 'ABC123'" in line


def test_received_message_is_in_the_normal_log(hoppie, reply):
    hoppie.get_ready()
    hoppie.server.reply(reply("poll_one_message.txt"))
    hoppie.clock.advance(100)
    hoppie.tick(2)
    assert any("ACARS poll message received: ok {LIMC telex {hello}}" in line for line in hoppie.log)
