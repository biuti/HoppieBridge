import pytest
import requests

from PI_HoppieBridge.scripts import __version__
from PI_HoppieBridge.scripts.bridge import TIMEOUT, AcarsResult, Bridge, Job

URL = "https://example.invalid/connect"
PAYLOAD = {"logon": "L", "from": "ABC", "to": "SERVER", "type": "inforeq", "packet": "METAR LIPE"}


class Response:
    def __init__(self, status_code=200, text="ok", reason="OK"):
        self.status_code, self.text, self.reason = status_code, text, reason


class Session:
    """Records the posts, answers with `outcome` (a Response, or an exception to raise)."""

    def __init__(self, outcome):
        self.outcome, self.posts = outcome, []

    def post(self, url, data=None, timeout=None):
        self.posts.append((url, data, timeout))
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@pytest.fixture
def session(monkeypatch):
    def install(outcome):
        s = Session(outcome)
        monkeypatch.setattr(Bridge, "_session", s)
        return s
    return install


# ---------------- what is posted ----------------

def test_payload_is_posted_as_form_data_with_timeouts(session):
    s = session(Response())
    Bridge.run(URL, PAYLOAD, "response")
    assert s.posts == [(URL, PAYLOAD, TIMEOUT)] and TIMEOUT == (15, 15)


def test_session_is_created_once_and_identifies_the_plugin(monkeypatch):
    monkeypatch.setattr(Bridge, "_session", None)
    first = Bridge.session()
    assert isinstance(first, requests.Session) and Bridge.session() is first
    assert first.headers["User-Agent"] == f"HoppieBridge/{__version__}"


# ---------------- what is answered: polls ----------------

@pytest.mark.parametrize("text", ["ok", "ok {LIMC telex {hello}}", "error {illegal logon code}", "", "anything"])
def test_poll_gives_back_whatever_the_server_says(session, text):
    session(Response(text=text))
    assert Bridge.run(URL, PAYLOAD, "poll") == AcarsResult("poll", text=text)


# ---------------- what is answered: sent messages ----------------

@pytest.mark.parametrize("text", ["ok", "OK", "ok {acars info {LIPE 031350Z}}", " ok"])
def test_sent_message_accepted_when_the_reply_says_ok(session, text):
    session(Response(text=text))
    assert Bridge.run(URL, PAYLOAD, "response") == AcarsResult("response", text=text)


def test_sent_message_refused_when_ok_is_missing(session):
    session(Response(text="error {illegal logon code}"))
    assert Bridge.run(URL, PAYLOAD, "response") == AcarsResult(
        "response", error="Message Error: error {illegal logon code}")


def test_any_ok_in_the_reply_counts_for_a_sent_message(session):
    # kept from v2.2: the check is 'ok' anywhere in the text, so this refusal passes
    session(Response(text="error {Lookup failed}"))
    assert Bridge.run(URL, PAYLOAD, "response").error == ""


# ---------------- failures ----------------

@pytest.mark.parametrize("kind, action", [("response", "send message"), ("poll", "poll data")])
def test_http_errors(session, kind, action):
    session(Response(status_code=503, text="ok", reason="Service Unavailable"))
    assert Bridge.run(URL, PAYLOAD, kind) == AcarsResult(kind, error=f"Failed to {action}: 503 Service Unavailable")


@pytest.mark.parametrize("kind, doing", [("response", "sending message"), ("poll", "polling data")])
@pytest.mark.parametrize("exc", [requests.Timeout("t"), requests.ConnectTimeout("c"), requests.ReadTimeout("r")])
def test_timeouts(session, kind, doing, exc):
    session(exc)
    assert Bridge.run(URL, PAYLOAD, kind) == AcarsResult(kind, error=f"Timeout occurred while {doing}")


@pytest.mark.parametrize("exc", [requests.ConnectionError("refused"), requests.RequestException("x"),
                                 requests.exceptions.SSLError("bad cert")])
def test_other_request_errors(session, exc):
    session(exc)
    assert Bridge.run(URL, PAYLOAD, "poll") == AcarsResult("poll", error=f"Request Error: {exc}")


def test_an_error_that_is_not_a_request_error_is_not_hidden(session):
    session(ValueError("not from requests"))
    with pytest.raises(ValueError):
        Bridge.run(URL, PAYLOAD, "poll")


# ---------------- Job: the same, in a thread ----------------

def test_job_returns_the_result(session):
    s = session(Response(text="ok {A telex {hi}}"))
    job = Job(URL, PAYLOAD, "response")
    assert job.result is None
    job.start(); job.join(5)
    assert job.result == AcarsResult("response", text="ok {A telex {hi}}") and s.posts[0][0] == URL


def test_job_keeps_an_unexpected_exception_as_result(session):
    session(ValueError("boom"))
    job = Job(URL, PAYLOAD, "poll")
    job.start(); job.join(5)
    assert isinstance(job.result, ValueError) and not job.is_alive()


def test_job_never_holds_x_plane_back_on_exit():
    assert Job(URL, PAYLOAD, "poll").daemon is True
