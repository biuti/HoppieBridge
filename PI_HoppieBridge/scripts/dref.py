"""The datarefs other plugins use to talk through the bridge.

Strings:
    send_queue            legacy: JSON string of the message to send
    send_message_to       structured message: destination callsign
    send_message_type     structured message: type
    send_message_packet   structured message: packet
    send_callsign         write here to set / change the callsign
    callsign              current callsign
    poll_queue            latest message received, as a JSON string (legacy)
    poll_message_origin   latest message received: "poll" or "response"
    poll_message_from     latest message received: source callsign
    poll_message_type     latest message received: type
    poll_message_packet   latest message received: packet
Numbers:
    poll_frequency_fast   1 (any non-zero value) for fast polling, 0 for normal polling
    poll_queue_clear      1 (any non-zero value) to clear the inbox datarefs
    comm_ready            1 when avionics are on, callsign is set and the first poll succeeded
"""

from functools import wraps

from . import DataRef, create_dataref, find_dataref, log
from .acars import Message, format_message, parse_hoppie_message, parse_message

STRINGS = (
    'send_queue', 'send_message_to', 'send_message_type', 'send_message_packet', 'send_callsign',
    'callsign', 'poll_queue', 'poll_message_origin', 'poll_message_from', 'poll_message_type',
    'poll_message_packet',
)
OUTBOX_FIELDS = ('send_message_to', 'send_message_type', 'send_message_packet')
NUMBERS = ('poll_frequency_fast', 'poll_queue_clear', 'comm_ready')


def guarded(default):
    """A dataref read that fails is logged and gives `default` (a type or factory): the loop keeps running"""
    def decorator(getter):
        @wraps(getter)
        def wrapper(self):
            try:
                return getter(self)
            except Exception as e:
                log.error("%s error: %s", getter.__name__, e)
                return default()
        return wrapper
    return decorator


class Dref:

    def __init__(self) -> None:
        self._refs = {name: create_dataref(f'hoppiebridge/{name}', 'string') for name in STRINGS}
        self._refs |= {name: create_dataref(f'hoppiebridge/{name}', 'number') for name in NUMBERS}
        self._avionics = find_dataref('sim/cockpit/electrical/avionics_on')

        if not all(isinstance(ref, DataRef) for ref in (self._refs['callsign'], self._avionics)):
            raise TypeError("datarefs not created or not available")

        # default values: send_queue is only read, as it was created
        self._refs['send_queue'].value
        for name in STRINGS:
            if name != 'send_queue':
                self._refs[name].value = ""
        for name in NUMBERS:
            self._refs[name].value = 0

    def _text(self, name: str) -> str:
        return str(self._refs[name].value or "").strip()

    def _flag(self, name: str) -> bool:
        return bool(self._refs[name].value)

    @property
    @guarded(bool)
    def avionics_powered(self) -> bool:
        return self._avionics.value == 1

    @property
    @guarded(str)
    def callsign(self) -> str:
        return self._text('callsign')

    @callsign.setter
    def callsign(self, value: str) -> None:
        self._refs['callsign'].value = value

    @property
    @guarded(str)
    def send_callsign(self) -> str:
        return self._text('send_callsign')

    @send_callsign.setter
    def send_callsign(self, value: str) -> None:
        self._refs['send_callsign'].value = value

    @property
    @guarded(bool)
    def fast_poll(self) -> bool:
        return self._flag('poll_frequency_fast')

    @property
    @guarded(bool)
    def comm_ready(self) -> bool:
        return self._flag('comm_ready')

    @comm_ready.setter
    def comm_ready(self, value: bool) -> None:
        self._refs['comm_ready'].value = int(bool(value))

    # ---- inbox: what the bridge received ---------------------------------------------

    @property
    @guarded(dict)
    def inbox(self) -> Message:
        return parse_message(self._text('poll_queue'))

    @property
    @guarded(bool)
    def clear_requested(self) -> bool:
        return self._flag('poll_queue_clear')

    def _write_inbox(self, raw: str, origin: str | None, source: str | None, msg_type: str | None,
                     packet: str | None) -> None:
        self._refs['poll_queue'].value = raw
        self._refs['poll_message_origin'].value = origin or ""
        self._refs['poll_message_from'].value = source or ""
        self._refs['poll_message_type'].value = msg_type or ""
        self._refs['poll_message_packet'].value = packet or ""

    def publish(self, message: Message) -> None:
        """Put a received message ({'poll': ...} or {'response': ...}) in the inbox datarefs"""
        self._write_inbox(format_message(message), *parse_hoppie_message(message))

    def clear_inbox(self) -> None:
        """Empty the inbox datarefs and acknowledge the client request"""
        self._write_inbox("", None, None, None, None)
        self._refs['poll_queue_clear'].value = 0

    # ---- outbox: what clients want to send -------------------------------------------

    @property
    @guarded(dict)
    def outbox(self) -> Message:
        """The message to send: structured datarefs first, then the legacy queue. {} if nothing"""
        to, msg_type, packet = (self._refs[name].value.strip() for name in OUTBOX_FIELDS)
        if to and msg_type and packet:
            return {'to': to, 'type': msg_type, 'packet': packet}
        # an incomplete structured message is ignored (and cleared, with the rest, when something is sent)
        return parse_message(self._refs['send_queue'].value.strip())

    def clear_outbox(self) -> None:
        """Structured fields and legacy queue, all of them"""
        for name in (*OUTBOX_FIELDS, 'send_queue'):
            self._refs[name].value = ""
