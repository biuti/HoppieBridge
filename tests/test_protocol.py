import unittest
from collections import deque
import importlib.util
import sys
import types
from unittest import mock

# XPPython3 bundles requests, but the pure protocol tests should also run in a
# stock Python environment without installing simulator dependencies.
if importlib.util.find_spec("requests") is None:
    requests_stub = types.ModuleType("requests")
    requests_stub.Session = object
    requests_stub.Timeout = TimeoutError
    requests_stub.RequestException = OSError
    sys.modules["requests"] = requests_stub

import PI_HoppieBridge as hoppie


class ProtocolParserTests(unittest.TestCase):
    def test_plain_ack_is_case_insensitive_and_exact(self):
        self.assertTrue(hoppie.is_plain_ack("  OK\r\n"))
        self.assertFalse(hoppie.is_plain_ack("ok {EDDF telex {HELLO}}"))

    def test_http_200_error_body_is_detected(self):
        self.assertTrue(hoppie.is_hoppie_error_body(" error {illegal logon code} "))
        self.assertFalse(hoppie.is_hoppie_error_body("ERRORS ARE REPORTED"))

    def test_nested_and_chained_frames_are_preserved(self):
        raw = (
            "ok {EDDF cpdlc {/data2/1//WU/CLIMB TO {FL350}}} "
            "{EDDF telex {HELLO}}"
        )
        blocks = hoppie.split_hoppie_poll(raw)
        self.assertEqual([
            "{EDDF cpdlc {/data2/1//WU/CLIMB TO {FL350}}}",
            "{EDDF telex {HELLO}}",
        ], blocks)
        self.assertEqual(
            ("poll", "EDDF", "cpdlc", "/data2/1//WU/CLIMB TO {FL350}"),
            hoppie.parse_hoppie_message({"poll": blocks[0]}),
        )

    def test_single_frame_may_have_ack_prefix(self):
        self.assertEqual(
            ("response", "acars", "info", "METAR EHAM"),
            hoppie.parse_hoppie_message({"response": "ok {acars info {METAR EHAM}}"}),
        )


class ResultHandlingTests(unittest.TestCase):
    class FakeDref:
        def __init__(self, comm_ready=False):
            self.comm_ready = comm_ready
            self.inbox = {}

    @staticmethod
    def make_interface(result, comm_ready=False):
        interface = hoppie.PythonInterface.__new__(hoppie.PythonInterface)
        interface.dref = ResultHandlingTests.FakeDref(comm_ready)
        interface.async_task = hoppie.Async(lambda: None)
        interface.async_task.result = result
        interface.async_task.elapsed = 0.01
        interface.pending_inbox = deque()
        interface.status_text = ""
        interface.message_content = []
        interface.monitor = None
        interface.publish_to_inbox = mock.Mock()
        return interface

    def test_send_ack_never_reaches_inbox(self):
        interface = self.make_interface({"response": " OK "}, comm_ready=True)
        interface.check_async_task()
        interface.publish_to_inbox.assert_not_called()
        self.assertFalse(interface.pending_inbox)

    def test_message_bearing_first_poll_sets_ready_and_is_published(self):
        interface = self.make_interface(
            {"poll": "ok {EDDF telex {HELLO}}"},
            comm_ready=False,
        )
        with mock.patch.object(hoppie, "log"):
            interface.check_async_task()
        self.assertTrue(interface.comm_ready)
        interface.publish_to_inbox.assert_called_once_with(
            {"poll": "{EDDF telex {HELLO}}"}
        )


class HttpResponseTests(unittest.TestCase):
    class FakeResponse:
        status_code = 200
        reason = "OK"

        def __init__(self, text):
            self.text = text

    class FakeSession:
        def __init__(self, text):
            self.text = text

        def post(self, *args, **kwargs):
            return HttpResponseTests.FakeResponse(self.text)

    def test_poll_error_body_is_not_returned_as_message(self):
        bridge = hoppie.Bridge("https://example.invalid", {}, {"type": "poll"})
        with mock.patch.object(hoppie.Bridge, "session", return_value=self.FakeSession("error {illegal logon code}")):
            self.assertEqual(
                {"error": "Poll Error: error {illegal logon code}"},
                bridge.poll(),
            )


if __name__ == "__main__":
    unittest.main()
