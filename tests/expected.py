"""What the plugin must make of each sample reply in tests/data/replies.

`kind` is the key the reply travels under ('poll' for a poll, 'response' for the answer to a sent message),
`blocks` what split_hoppie_poll finds, `parsed` what ends in the poll_message_* datarefs
(origin, source callsign, type, packet) for every message the reply produces.
"""

ATIS_LFBP = (
    "PAU INFORMATION GOLF RECORDED AT 1408Z LFBP 011400Z AUTO VRB01KT CAVOK 13/06 Q1025 NOSIG ARR RWY 31 "
    "DEP RWY 31 TL FL060 RMK STAR 7R / INITIAL APPROACH BAGRO (TEPT1 IN NAVDATA - VIA LALTA, SUDAD BAGRO) / "
    "ILS 31 / LFBT DEP RWY 02 / ARR RWY 20 / ILS Z 20 / LFDH RWY 18 / RNP 18 / NO ATS ABOVE FL145 / "
    "CONFIRM ATIS INFO GOLF ON INITIAL CONTACT"
)

REPLIES = {
    "poll_empty.txt": dict(
        kind="poll", blocks=[],
        parsed=[("poll", None, None, "ok")],
    ),
    "poll_one_message.txt": dict(
        kind="poll", blocks=["{LIMC telex {hello}}"],
        parsed=[("poll", "LIMC", "telex", "hello")],
    ),
    "poll_chained.txt": dict(
        kind="poll", blocks=["{LIMC telex {hello}}", "{LIRF cpdlc {/data2/1//NE/WILCO}}"],
        parsed=[("poll", "LIMC", "telex", "hello"), ("poll", "LIRF", "cpdlc", "/data2/1//NE/WILCO")],
    ),
    "poll_error.txt": dict(
        kind="poll", blocks=[],
        parsed=[("poll", None, None, "error {illegal logon code}")],
    ),
    "response_atis.txt": dict(
        kind="response", blocks=["{acars info {" + ATIS_LFBP + "}}"],
        parsed=[("response", "acars", "info", ATIS_LFBP)],
    ),
    "response_multiline.txt": dict(
        kind="response", blocks=["{acars info {LFBP_GND ATIS IS NOT\nAVAILABLE}}"],
        parsed=[("response", "acars", "info", "LFBP_GND ATIS IS NOT\nAVAILABLE")],
    ),
}

HOPPIE_URL = "https://www.hoppie.nl/acars/system/connect.html"
SAYINTENTIONS_URL = "https://acars.sayintentions.ai/acars/system/connect.html"

DREF_PREFIX = "hoppiebridge/"
STRING_DREFS = (
    "send_queue", "send_message_to", "send_message_type", "send_message_packet", "send_callsign",
    "callsign", "poll_queue", "poll_message_origin", "poll_message_from", "poll_message_type",
    "poll_message_packet",
)
NUMBER_DREFS = ("poll_frequency_fast", "poll_queue_clear", "comm_ready")
