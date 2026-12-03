import pytest

from expected import REPLIES
from PI_HoppieBridge.scripts import acars


# ---------------- parse_message: what clients write in the datarefs ----------------

@pytest.mark.parametrize("raw, expected", [
    ('{"to": "SERVER", "type": "inforeq", "packet": "METAR LIPE"}',
     {"to": "SERVER", "type": "inforeq", "packet": "METAR LIPE"}),
    ("{'to': 'SERVER', 'type': 'inforeq', 'packet': 'METAR LIPE'}",            # python literal, old clients
     {"to": "SERVER", "type": "inforeq", "packet": "METAR LIPE"}),
    ("  {\"a\": 1}  ", {"a": 1}),                                              # surrounding spaces
    ('{"packet": "say \\"hi\\""}', {"packet": 'say "hi"'}),
    ("{'packet': 'say \"hi\"'}", {"packet": 'say "hi"'}),                     # looks like JSON, is not
    ('{"a": true, "b": null}', {"a": True, "b": None}),
    ('{"packet": "caf\\u00e9"}', {"packet": "café"}),
    ("{}", {}),
])
def test_parse_message_reads_json_and_python_literals(raw, expected):
    assert acars.parse_message(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "   ", "\n"])
def test_parse_message_empty_is_nothing(raw):
    assert acars.parse_message(raw) == {}


@pytest.mark.parametrize("raw", ["garbage", '{"to": "A", "type":', "[1, 2]", "42", "'text'", "{'a': 1", "None"])
def test_parse_message_unusable_is_nothing(raw):
    assert acars.parse_message(raw) == {}


def test_parse_message_logs_what_it_could_not_read(capsys):
    acars.parse_message("garbage with a distinctive 4f1b marker")
    assert "cannot parse message: 'garbage with a distinctive 4f1b marker'" in capsys.readouterr().err


def test_parse_message_does_not_evaluate_code():
    assert acars.parse_message("{'a': __import__('os').getcwd()}") == {}


@pytest.mark.parametrize("raw, expected", [
    ('{"a": 1}', True), ("  {'a': \"b\"}", True), ("{'a': 1}", False), ("{}", False), ("[\"a\": 1]", False),
])
def test_looks_like_json(raw, expected):
    assert acars.looks_like_json(raw) is expected


# ---------------- format_message ----------------

def test_format_message_is_json_with_escaped_non_ascii():
    assert acars.format_message({"poll": "{A telex {caf\u00e9}}"}) == '{"poll": "{A telex {caf\\u00e9}}"}'


def test_format_message_round_trips():
    message = {"response": "{acars info {line one\nline two}}"}
    assert acars.parse_message(acars.format_message(message)) == message


def test_format_message_falls_back_to_str_when_not_json():
    assert acars.format_message({"a": {1, 2}}) == str({"a": {1, 2}})


# ---------------- parse_hoppie_message ----------------

@pytest.mark.parametrize("data, expected", [
    ({"poll": "{LIMC telex {hello}}"}, ("poll", "LIMC", "telex", "hello")),
    ({"response": "{acars info {LIPE 031350Z}}"}, ("response", "acars", "info", "LIPE 031350Z")),
    ({"poll": "ok"}, ("poll", None, None, "ok")),
    ({"response": "  ok  "}, ("response", None, None, "ok")),
    ({"poll": "{LIMC telex {  padded  }}"}, ("poll", "LIMC", "telex", "padded")),
    ({"poll": ""}, ("poll", None, None, None)),
    ({"poll": None}, ("poll", None, None, None)),
    ({"poll": "   "}, ("poll", None, None, "")),
    ({"poll": "error {illegal logon code}"}, ("poll", None, None, "error {illegal logon code}")),
    ({"poll": "weird content"}, ("poll", None, None, "weird content")),
    ({"poll": "{A telex {multi\nline}}"}, ("poll", "A", "telex", "multi\nline")),
    ({"other": "x"}, (None, None, None, None)),
    ({}, (None, None, None, None)),
])
def test_parse_hoppie_message(data, expected):
    assert acars.parse_hoppie_message(data) == expected


def test_poll_wins_over_response_when_both_are_present():
    assert acars.parse_hoppie_message({"response": "{B telex {2}}", "poll": "{A telex {1}}"})[0] == "poll"


# ---------------- split_hoppie_poll ----------------

@pytest.mark.parametrize("raw, expected", [
    ("ok", []),
    ("", []),
    (None, []),
    ("ok {LIMC telex {hello}}", ["{LIMC telex {hello}}"]),
    ("ok {A telex {one}} {B cpdlc {two}}", ["{A telex {one}}", "{B cpdlc {two}}"]),
    ("ok {A telex {line\nbreak}}", ["{A telex {line\nbreak}}"]),
    ("ok {broken", []),
])
def test_split_hoppie_poll(raw, expected):
    assert acars.split_hoppie_poll(raw) == expected


# ---------------- the sample replies, end to end through the parsers ----------------

@pytest.mark.parametrize("name", sorted(REPLIES))
def test_sample_replies(reply, name):
    raw, case = reply(name).strip(), REPLIES[name]
    blocks = acars.split_hoppie_poll(raw)
    assert blocks == case["blocks"]
    parsed = [acars.parse_hoppie_message({case["kind"]: block}) for block in blocks or [raw]]
    assert parsed == case["parsed"]
